import importlib.machinery
import importlib.util
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/bin/quantum-desktop-profile"
loader = importlib.machinery.SourceFileLoader("desktop_profile", str(BIN))
spec = importlib.util.spec_from_loader(loader.name, loader)
profile = importlib.util.module_from_spec(spec)
loader.exec_module(profile)


class DesktopProfileTest(unittest.TestCase):
    def apply(self, name, reload_code=0, available=True):
        def which(tool):
            return "/usr/bin/" + tool if available or tool == "kwriteconfig6" else None

        def run(command, **kwargs):
            self.assertEqual(kwargs.get("timeout"), 10)
            if command[0] == "kwreadconfig6":
                value = "true" if profile.EFFECTS[command[-3]][name] else "false"
                return subprocess.CompletedProcess(command, 0, value, "")
            return subprocess.CompletedProcess(command, reload_code if command[-1] == "reconfigure" else 0, "", "")

        with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), name]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=which), patch.object(profile.subprocess, "run", side_effect=run) as calls:
            result = profile.main()
        return result, [call.args[0] for call in calls.call_args_list]

    def test_signal_termination_returns_conventional_shell_status(self):
        for name in ("high", "ultra", "extreme"):
            with self.subTest(name=name):
                result, calls = self.apply(name, reload_code=-15)
                self.assertEqual(result, 143)
                self.assertEqual(calls[-1][-1], "reconfigure")
        with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.subprocess, "run", return_value=subprocess.CompletedProcess([], -9, "", "")):
            self.assertEqual(profile.main(), 137)

    def test_presets_write_explicit_values_and_reload(self):
        expected = {
            "high": ["true", "true", "false", "false"],
            "ultra": ["true", "true", "true", "false"],
            "extreme": ["true", "true", "true", "true"],
        }
        for name, values in expected.items():
            with self.subTest(name=name):
                result, calls = self.apply(name)
                self.assertEqual(result, 0)
                self.assertEqual(calls[0][-1], "org.freedesktop.DBus.Peer.Ping")
                self.assertEqual(calls[1:5], [
                    ["kwriteconfig6", "--file", "kwinrc", "--group", "Plugins", "--key", key, value]
                    for key, value in zip(("blurEnabled", "contrastEnabled", "translucencyEnabled", "wobblyWindowsEnabled"), values)
                ])
                self.assertEqual(calls[-1], ["/usr/bin/qdbus6", "org.kde.KWin", "/KWin", "reconfigure"])

    def test_missing_reload_tool_does_not_write(self):
        result, calls = self.apply("extreme", available=False)
        self.assertEqual(result, 1)
        self.assertEqual(calls, [])

    def test_reload_failure_is_not_success(self):
        result, calls = self.apply("ultra", reload_code=7)
        self.assertEqual(result, 7)
        self.assertEqual(len(calls), 10)


    def test_status_reads_effective_kde_settings_without_user_file(self):
        with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.Path, "exists", return_value=False), patch.object(profile.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "true", "")) as calls:
            self.assertEqual(profile.main(), 0)
        self.assertEqual([call.args[0][-3] for call in calls.call_args_list], list(profile.EFFECTS))
        self.assertTrue(all(call.kwargs["timeout"] == 10 for call in calls.call_args_list))

    def test_status_read_failure_is_not_success(self):
        with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.subprocess, "run", return_value=subprocess.CompletedProcess([], 7, "", "read failed")) as calls:
            self.assertEqual(profile.main(), 7)
        self.assertEqual(calls.call_count, 1)

    def test_root_cannot_modify_desktop_profile(self):
        with patch("sys.argv", [str(BIN), "extreme"]), patch.object(profile.os, "geteuid", return_value=0), patch.object(profile.shutil, "which", return_value="/usr/bin/kwriteconfig6"), patch.object(profile.subprocess, "run") as calls:
            self.assertEqual(profile.main(), 1)
        calls.assert_not_called()

    def test_partial_write_failure_skips_reload_and_reports_key(self):
        from contextlib import redirect_stderr
        from io import StringIO

        stderr = StringIO()
        results = [subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 0),
                   subprocess.CompletedProcess([], 9)]
        with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
            self.assertEqual(profile.main(), 9)
        self.assertEqual(calls.call_count, 3)
        self.assertIn("contrastEnabled", stderr.getvalue())
        self.assertIn("partially saved", stderr.getvalue())
        self.assertIn("reload skipped", stderr.getvalue())

    def test_interrupted_write_reports_partial_settings(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for error in (subprocess.TimeoutExpired("kwriteconfig6", 10), OSError("write failed")):
            with self.subTest(error=error):
                stderr = StringIO()
                results = [subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 0), error]
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                    self.assertEqual(profile.main(), 1)
                self.assertEqual(calls.call_count, 3)
                self.assertIn("contrastEnabled", stderr.getvalue())
                self.assertIn("partially saved", stderr.getvalue())
                self.assertIn("reload skipped", stderr.getvalue())

    def test_interrupted_reload_reports_saved_settings(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for error in (subprocess.TimeoutExpired("qdbus6", 10), OSError("bus unavailable")):
            with self.subTest(error=error):
                stderr = StringIO()
                results = [subprocess.CompletedProcess([], 0) for _ in range(len(profile.EFFECTS) + 1)] + [subprocess.CompletedProcess([], 0, "true", "") for _ in profile.EFFECTS] + [error]
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                    self.assertEqual(profile.main(), 1)
                self.assertEqual(calls.call_count, 2 * len(profile.EFFECTS) + 2)
                self.assertEqual(calls.call_args.args[0][-1], "reconfigure")
                self.assertIn("Settings saved", stderr.getvalue())
                self.assertIn("profile activation not verified", stderr.getvalue())

    def test_interrupted_status_read_reports_key_and_incomplete_status(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        for error in (subprocess.TimeoutExpired("kwreadconfig6", 10), OSError("read failed")):
            with self.subTest(error=error):
                stderr, stdout = StringIO(), StringIO()
                results = [subprocess.CompletedProcess([], 0, "true", ""), error]
                with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr), redirect_stdout(stdout):
                    self.assertEqual(profile.main(), 1)
                self.assertEqual(calls.call_count, 2)
                self.assertIn("blurEnabled: true", stdout.getvalue())
                self.assertIn("contrastEnabled", stderr.getvalue())
                self.assertIn("status incomplete", stderr.getvalue())
                self.assertTrue(all(call.args[0][0] == "kwreadconfig6" for call in calls.call_args_list))

    def test_status_identifies_configured_preset(self):
        from contextlib import redirect_stdout
        from io import StringIO

        for values, expected in (
            (["true", "true", "false", "false"], "high"),
            (["true", "true", "true", "false"], "ultra"),
            (["true", "true", "true", "true"], "extreme"),
            (["false", "true", "true", "true"], "custom or unknown"),
            (["true", "true", "", "false"], "custom or unknown"),
        ):
            with self.subTest(values=values):
                stdout = StringIO()
                results = [subprocess.CompletedProcess([], 0, value, "") for value in values]
                with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.subprocess, "run", side_effect=results), redirect_stdout(stdout):
                    self.assertEqual(profile.main(), 0)
                self.assertIn(f"Configured preset: {expected}", stdout.getvalue())
                self.assertIn("Runtime effect activation and GPU performance have not been verified.", stdout.getvalue())

    def test_failed_status_never_identifies_preset(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO

        stdout, stderr = StringIO(), StringIO()
        results = [subprocess.CompletedProcess([], 0, "true", ""),
                   subprocess.CompletedProcess([], 7, "", "read failed")]
        with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.subprocess, "run", side_effect=results), redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(profile.main(), 7)
        self.assertNotIn("Configured preset:", stdout.getvalue())
        self.assertIn("status incomplete", stderr.getvalue())

    def test_unreachable_kwin_never_writes(self):
        for failure in (subprocess.CompletedProcess([], 7, "", ""), OSError("bus unavailable"),
                        subprocess.TimeoutExpired("qdbus6", 10)):
            with self.subTest(failure=failure):
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=[failure]) as calls:
                    self.assertNotEqual(profile.main(), 0)
                self.assertEqual(calls.call_count, 1)
                self.assertEqual(calls.call_args.args[0][-1], "org.freedesktop.DBus.Peer.Ping")

    def test_readback_failure_skips_reload(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for failure in (subprocess.CompletedProcess([], 0, "false", ""),
                        subprocess.CompletedProcess([], 7, "", "read failed"),
                        OSError("read failed"), subprocess.TimeoutExpired("kwreadconfig6", 10)):
            with self.subTest(failure=failure):
                stderr = StringIO()
                results = [subprocess.CompletedProcess([], 0)] * 5 + [failure]
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                    self.assertNotEqual(profile.main(), 0)
                self.assertEqual(calls.call_count, 6)
                self.assertEqual(calls.call_args.args[0][0], "kwreadconfig6")
                self.assertIn("Cannot verify blurEnabled", stderr.getvalue())
                self.assertIn("reload skipped", stderr.getvalue())

    def test_success_distinguishes_configuration_from_runtime_activation(self):
        from contextlib import redirect_stdout
        from io import StringIO

        for name in ("high", "ultra", "extreme"):
            with self.subTest(name=name):
                stdout = StringIO()
                with redirect_stdout(stdout):
                    result, _ = self.apply(name)
                self.assertEqual(result, 0)
                self.assertIn(f"Configured {name.capitalize()} KWin effects profile", stdout.getvalue())
                self.assertIn("Runtime effect activation and GPU performance have not been verified.", stdout.getvalue())

    def test_missing_readback_tool_never_writes(self):
        with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: None if tool == "kwreadconfig6" else "/usr/bin/" + tool), patch.object(profile.subprocess, "run") as calls:
            self.assertEqual(profile.main(), 1)
        calls.assert_not_called()

    def test_preview_never_accesses_kde_or_writes_settings(self):
        from contextlib import redirect_stdout
        from io import StringIO

        for name, values in (
            ("high", ("true", "true", "false", "false")),
            ("ultra", ("true", "true", "true", "false")),
            ("extreme", ("true", "true", "true", "true")),
        ):
            with self.subTest(name=name):
                stdout = StringIO()
                with patch("sys.argv", [str(BIN), name, "--preview"]), patch.object(profile.shutil, "which") as which, patch.object(profile.subprocess, "run") as calls, redirect_stdout(stdout):
                    self.assertEqual(profile.main(), 0)
                which.assert_not_called()
                calls.assert_not_called()
                self.assertIn("no changes", stdout.getvalue())
                self.assertEqual(stdout.getvalue().splitlines()[1:], [
                    f"{key}: {value}" for key, value in zip(
                        ("blurEnabled", "contrastEnabled", "translucencyEnabled", "wobblyWindowsEnabled"), values)
                ])

    def test_preview_rejects_status(self):
        with patch("sys.argv", [str(BIN), "status", "--preview"]), patch.object(profile.subprocess, "run") as calls:
            with self.assertRaises(SystemExit) as error:
                profile.main()
        self.assertEqual(error.exception.code, 2)
        calls.assert_not_called()

    def test_readback_diagnostics_distinguish_mismatch_and_command_failure(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for failure, expected in (
            (subprocess.CompletedProcess([], 0, "false", ""), "observed false"),
            (subprocess.CompletedProcess([], 0, "", ""), "observed <empty>"),
            (subprocess.CompletedProcess([], 7, "", "read failed"), "read failed (exit 7): read failed"),
        ):
            with self.subTest(failure=failure):
                stderr = StringIO()
                results = [subprocess.CompletedProcess([], 0)] * 5 + [failure]
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                    self.assertEqual(profile.main(), failure.returncode or 1)
                self.assertIn(expected, stderr.getvalue())
                self.assertEqual(calls.call_count, 6)
                self.assertNotIn("reconfigure", [call.args[0][-1] for call in calls.call_args_list])

    def test_reload_failure_reports_exit_and_diagnostic(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for diagnostic in ("bus disconnected", ""):
            with self.subTest(diagnostic=diagnostic):
                stderr = StringIO()
                results = [subprocess.CompletedProcess([], 0)] * 5 + [
                    subprocess.CompletedProcess([], 0, "true", "") for _ in profile.EFFECTS
                ] + [subprocess.CompletedProcess([], 7, "", diagnostic)]
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), "extreme"]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                    self.assertEqual(profile.main(), 7)
                self.assertEqual(calls.call_count, 10)
                self.assertIn("exit 7", stderr.getvalue())
                self.assertIn(diagnostic or "no diagnostic output", stderr.getvalue())
                self.assertIn("profile activation not verified", stderr.getvalue())

    def test_preflight_failure_reports_diagnostic_without_writes(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for name in ("high", "ultra", "extreme"):
            for diagnostic in ("service unavailable", ""):
                with self.subTest(name=name, diagnostic=diagnostic):
                    stderr = StringIO()
                    failure = subprocess.CompletedProcess([], 7, "", diagnostic)
                    with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), name]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", return_value=failure) as calls, redirect_stderr(stderr):
                        self.assertEqual(profile.main(), 7)
                    self.assertEqual(calls.call_count, 1)
                    self.assertEqual(calls.call_args.args[0][-1], "org.freedesktop.DBus.Peer.Ping")
                    self.assertIn("exit 7", stderr.getvalue())
                    self.assertIn(diagnostic or "no diagnostic output", stderr.getvalue())
                    self.assertIn("no settings changed", stderr.getvalue())

    def test_write_failure_reports_exit_and_diagnostic(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for name in ("high", "ultra", "extreme"):
            for diagnostic in ("configuration is immutable", ""):
                with self.subTest(name=name, diagnostic=diagnostic):
                    stderr = StringIO()
                    results = [subprocess.CompletedProcess([], 0),
                               subprocess.CompletedProcess([], 0),
                               subprocess.CompletedProcess([], 9, "", diagnostic)]
                    with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), name]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                        self.assertEqual(profile.main(), 9)
                    self.assertEqual(calls.call_count, 3)
                    self.assertTrue(calls.call_args.kwargs["capture_output"])
                    self.assertIn("contrastEnabled (exit 9)", stderr.getvalue())
                    self.assertIn(diagnostic or "no diagnostic output", stderr.getvalue())
                    self.assertIn("reload skipped", stderr.getvalue())


    def test_status_failure_reports_exit_and_diagnostic(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        for key in profile.EFFECTS:
            for diagnostic in ("read failed", ""):
                with self.subTest(key=key, diagnostic=diagnostic):
                    stdout, stderr = StringIO(), StringIO()
                    index = list(profile.EFFECTS).index(key)
                    results = [subprocess.CompletedProcess([], 0, "true", "")] * index
                    results.append(subprocess.CompletedProcess([], 7, "", diagnostic))
                    with patch("sys.argv", [str(BIN), "status"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6"), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stdout(stdout), redirect_stderr(stderr):
                        self.assertEqual(profile.main(), 7)
                    self.assertEqual(calls.call_count, index + 1)
                    self.assertIn(f"{key} (exit 7)", stderr.getvalue())
                    self.assertIn(diagnostic or "no diagnostic output", stderr.getvalue())
                    self.assertIn("status incomplete", stderr.getvalue())
                    self.assertNotIn("Configured preset:", stdout.getvalue())
                    self.assertTrue(all(call.args[0][0] == "kwreadconfig6" for call in calls.call_args_list))


    def test_readback_failure_without_diagnostic(self):
        from contextlib import redirect_stderr
        from io import StringIO

        for name in ("high", "ultra", "extreme"):
            with self.subTest(name=name):
                stderr = StringIO()
                results = [subprocess.CompletedProcess([], 0)] * 5 + [
                    subprocess.CompletedProcess([], 7, "", "  ")
                ]
                with patch.object(profile.os, "geteuid", return_value=1000), patch("sys.argv", [str(BIN), name]), patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "test"}), patch.object(profile.shutil, "which", side_effect=lambda tool: "/usr/bin/" + tool), patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stderr(stderr):
                    self.assertEqual(profile.main(), 7)
                self.assertIn("read failed (exit 7): no diagnostic output", stderr.getvalue())
                self.assertEqual(calls.call_count, 6)
                self.assertNotIn("reconfigure", [call.args[0][-1] for call in calls.call_args_list])

    def test_check_preset_is_read_only_and_detects_mismatch(self):
        from contextlib import redirect_stdout
        from io import StringIO

        for name in ("high", "ultra", "extreme"):
            for mismatch in (False, True):
                with self.subTest(name=name, mismatch=mismatch):
                    values = ["true" if settings[name] else "false"
                              for settings in profile.EFFECTS.values()]
                    if mismatch:
                        values[0] = "system default"
                    stdout = StringIO()
                    results = [subprocess.CompletedProcess([], 0, value, "") for value in values]
                    with patch("sys.argv", [str(BIN), name, "--check"]), patch.object(profile.shutil, "which", return_value="/usr/bin/kwreadconfig6") as which, patch.object(profile.subprocess, "run", side_effect=results) as calls, redirect_stdout(stdout):
                        self.assertEqual(profile.main(), int(mismatch))
                    which.assert_called_once_with("kwreadconfig6")
                    self.assertEqual(calls.call_count, len(profile.EFFECTS))
                    self.assertTrue(all(call.args[0][0] == "kwreadconfig6" for call in calls.call_args_list))
                    self.assertIn("Preset mismatch: blurEnabled" if mismatch else f"Configured settings match {name}.", stdout.getvalue())

    def test_check_rejects_conflicting_arguments(self):
        for args in (["status", "--check"], ["high", "--check", "--preview"]):
            with patch("sys.argv", [str(BIN), *args]), patch.object(profile.subprocess, "run") as calls:
                with self.assertRaises(SystemExit) as error:
                    profile.main()
                self.assertEqual(error.exception.code, 2)
                calls.assert_not_called()
