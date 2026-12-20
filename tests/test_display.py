import runpy
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

tool = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                          "config/includes.chroot/usr/local/bin/quantum-display"))


class DisplayTest(unittest.TestCase):
    def test_modes(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="2",
                      modes=[dict(id=i, size=dict(width=1920, height=1080), refreshRate=hz)
                             for i, hz in enumerate([144, 59.94, 144])])
        result = tool["modes"](dict(outputs=[screen, dict(connected=False)]))
        self.assertIn("1920x1080: 59.94, 144* Hz", result)

    def test_empty(self):
        self.assertIn("No connected", tool["modes"]({"outputs": []}))

    def test_status(self):
        with patch("sys.argv", ["quantum-display"]), patch("subprocess.call", return_value=0) as call:
            self.assertEqual(tool["main"](), 0)
            call.assert_called_once_with(["kscreen-doctor", "-o"], timeout=10)

    def test_settings(self):
        with patch("sys.argv", ["quantum-display", "settings"]), patch("subprocess.call", return_value=1) as call:
            self.assertEqual(tool["main"](), 1)
            call.assert_called_once_with(["kcmshell6", "kcm_kscreen"])

    def test_recommend_only_current_resolution(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=i, size=dict(width=w, height=h), refreshRate=hz)
                             for i, w, h, hz in [(1, 1920, 1080, 60),
                                                 (2, 1920, 1080, 144),
                                                 (3, 1280, 720, 240),
                                                 (4, 1920, 1080, float("inf")),
                                                 (5, 1920, 1080, -1)]])
        result = tool["recommend"](dict(outputs=[screen]))
        self.assertIn("1920x1080 up to 144 Hz", result)
        self.assertNotIn("240", result)
        self.assertIn("not applied", result)

    def test_recommend_unknown_or_disabled(self):
        screen = dict(name="DP-1", connected=True, enabled=True,
                      currentModeId="missing", modes=[])
        self.assertIn("current mode unknown", tool["recommend"](dict(outputs=[screen])))
        screen["enabled"] = False
        self.assertIn("No eligible", tool["recommend"](dict(outputs=[screen])))

    def test_vrr_policy_is_not_hardware_capability(self):
        outputs = [dict(name="DP-" + str(i), connected=True, vrrPolicy=policy)
                   for i, policy in enumerate([0, 1, 2, None, True])]
        outputs.append(dict(name="HDMI-1", connected=False, vrrPolicy=2))
        result = tool["vrr"](dict(outputs=outputs))
        for label in ("Never", "Always", "Automatic", "not reported"):
            self.assertIn("VRR policy " + label, result)
        self.assertEqual(result.count("hardware support not inferred"), 5)
        self.assertNotIn("HDMI-1", result)

    def test_invalid_json_returns_failure(self):
        with patch("sys.argv", ["quantum-display", "vrr"]), patch(
                "subprocess.check_output", return_value=b"invalid"), patch("sys.stderr"):
            self.assertEqual(tool["main"](), 1)

    def test_query_timeout(self):
        with patch("sys.argv", ["quantum-display", "recommend"]), patch(
                "subprocess.check_output", side_effect=subprocess.TimeoutExpired("kscreen-doctor", 10)) as query, patch("sys.stderr"):
            self.assertEqual(tool["main"](), 1)
            query.assert_called_once_with(["kscreen-doctor", "-j"], timeout=10)

    def test_malformed_mode_dimensions_do_not_hide_valid_modes(self):
        size = dict(width=1920, height=1080)
        for invalid in (None, {}, dict(width=True, height=1080),
                        dict(width=1920.5, height=1080),
                        dict(width="1920", height=1080),
                        dict(width=float("inf"), height=1080)):
            with self.subTest(invalid=invalid):
                screen = dict(name="DP-1", connected=True, enabled=True,
                              currentModeId="1", modes=[
                                  dict(id=1, size=size, refreshRate=60),
                                  dict(id=2, size=invalid, refreshRate=240),
                                  dict(id=3, refreshRate=360),
                                  dict(id=4, size=size, refreshRate=144)])
                self.assertIn("60*, 144 Hz", tool["modes"](dict(outputs=[screen])))

    def test_status_timeout(self):
        with patch("sys.argv", ["quantum-display", "status"]), patch(
                "subprocess.call", side_effect=subprocess.TimeoutExpired("kscreen-doctor", 10)) as call, patch("sys.stderr"):
            self.assertEqual(tool["main"](), 1)
            call.assert_called_once_with(["kscreen-doctor", "-o"], timeout=10)

    def test_recommend_reports_each_active_display_without_valid_rates(self):
        screens = [dict(name=name, connected=True, enabled=True, currentModeId="1",
                        modes=[dict(id=1, size=dict(width=1920, height=1080), refreshRate=hz)])
                   for name, hz in [("DP-1", 0), ("DP-2", 144)]]
        result = tool["recommend"](dict(outputs=screens))
        self.assertIn("DP-1: no valid advertised refresh rates", result)
        self.assertIn("DP-2: 1920x1080 up to 144 Hz", result)

    def test_recommend_rejects_nonpositive_resolution(self):
        for width, height in [(0, 1080), (1920, -1)]:
            with self.subTest(width=width, height=height):
                screen = dict(name="DP-1", connected=True, enabled=True,
                              currentModeId="1", modes=[dict(id=1,
                              size=dict(width=width, height=height), refreshRate=144)])
                result = tool["recommend"](dict(outputs=[screen]))
                self.assertIn("invalid current resolution", result)
                self.assertNotIn("144 Hz", result)

    def test_null_current_mode_is_not_active_or_recommended(self):
        screen = dict(name="DP-1", connected=True, enabled=True,
                      modes=[dict(id=None, size=dict(width=1920, height=1080), refreshRate=144)])
        for current in ({}, {"currentModeId": None}):
            with self.subTest(current=current):
                data = dict(outputs=[dict(screen, **current)])
                self.assertNotIn("144*", tool["modes"](data))
                self.assertIn("current mode unknown", tool["recommend"](data))

    def test_null_mode_id_does_not_match_literal_current_id(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="None",
                      modes=[dict(id=None, size=dict(width=1920, height=1080), refreshRate=144),
                             dict(id="None", size=dict(width=1920, height=1080), refreshRate=60)])
        result = tool["modes"](dict(outputs=[screen]))
        self.assertIn("60*, 144 Hz", result)
        self.assertNotIn("144*", result)

    def test_recommend_excludes_unidentified_modes(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=1, size=dict(width=1920, height=1080), refreshRate=60),
                             dict(id=None, size=dict(width=1920, height=1080), refreshRate=144)])
        result = tool["recommend"](dict(outputs=[screen]))
        self.assertIn("up to 60 Hz", result)
        self.assertNotIn("144", result)

    def test_absent_mode_id_does_not_abort_queries(self):
        size = dict(width=1920, height=1080)
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(size=size, refreshRate=144),
                             dict(id=1, size=size, refreshRate=60)])
        data = dict(outputs=[screen])
        self.assertIn("60*, 144 Hz", tool["modes"](data))
        self.assertIn("up to 60 Hz", tool["recommend"](data))

    def test_vrr_unknown_policy_is_not_a_known_policy(self):
        outputs = [dict(name="DP-1", connected=True, vrrPolicy=99),
                   dict(name="DP-2", connected=True, vrrPolicy="Always")]
        result = tool["vrr"](dict(outputs=outputs))
        self.assertIn("DP-1: VRR policy unknown (99)", result)
        self.assertIn("DP-2: VRR policy not reported", result)
        self.assertNotIn("VRR policy Always", result)

    def test_malformed_mode_ids_are_not_active_or_recommended(self):
        size = dict(width=1920, height=1080)
        for invalid in ("", " ", True, [], {}, 1.5):
            with self.subTest(invalid=invalid):
                screen = dict(name="DP-1", connected=True, enabled=True,
                              currentModeId=invalid,
                              modes=[dict(id=invalid, size=size, refreshRate=144),
                                     dict(id=1, size=size, refreshRate=60)])
                data = dict(outputs=[screen])
                self.assertNotIn("* Hz", tool["modes"](data))
                self.assertIn("current mode unknown", tool["recommend"](data))
                screen["currentModeId"] = "1"
                self.assertIn("60*, 144 Hz", tool["modes"](data))
                self.assertIn("up to 60 Hz", tool["recommend"](data))

    def test_boolean_refresh_rates_are_not_displayed_or_recommended(self):
        size = dict(width=1920, height=1080)
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=1, size=size, refreshRate=True),
                             dict(id=2, size=size, refreshRate=False)])
        data = dict(outputs=[screen])
        self.assertIn("No modes reported", tool["modes"](data))
        self.assertIn("no valid advertised refresh rates", tool["recommend"](data))
        screen["modes"].append(dict(id=3, size=size, refreshRate=59.94))
        self.assertIn("1920x1080: 59.94 Hz", tool["modes"](data))
        self.assertIn("up to 59.94 Hz", tool["recommend"](data))

    def test_malformed_refresh_rates_do_not_hide_valid_modes(self):
        size = dict(width=1920, height=1080)
        for invalid in (None, "", "invalid", [], {}, 10**400):
            with self.subTest(invalid=invalid):
                screen = dict(name="DP-1", connected=True, enabled=True,
                              currentModeId="1", modes=[
                                  dict(id=1, size=size, refreshRate=60),
                                  dict(id=2, size=size, refreshRate=invalid),
                                  dict(id=3, size=size),
                                  dict(id=4, size=size, refreshRate=144)])
                data = dict(outputs=[screen])
                self.assertIn("60*, 144 Hz", tool["modes"](data))
                self.assertIn("up to 144 Hz", tool["recommend"](data))

    def test_recommend_validates_pixel_dimensions_and_ignores_metadata(self):
        size = dict(width=1920, height=1080)
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=1, size=size, refreshRate=60),
                             dict(id=2, size=dict(size, extra=True), refreshRate=144),
                             dict(id=3, size=dict(width=1920.0, height=1080), refreshRate=240),
                             dict(id=4, size=None, refreshRate=360),
                             dict(id=5, refreshRate=480)])
        data = dict(outputs=[screen])
        self.assertIn("1920x1080 up to 144 Hz", tool["recommend"](data))
        for invalid in (None, {}, dict(width=True, height=1080),
                        dict(width=1920.5, height=1080), dict(width="1920", height=1080)):
            with self.subTest(invalid=invalid):
                screen["modes"][0]["size"] = invalid
                self.assertIn("invalid current resolution", tool["recommend"](data))

    def test_malformed_mode_entries_do_not_abort_queries(self):
        size = dict(width=1920, height=1080)
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1")
        for invalid in (None, 7, "invalid", {}, [None]):
            with self.subTest(invalid=invalid):
                screen["modes"] = [invalid, dict(id=1, size=size, refreshRate=60),
                                   dict(id=2, size=size, refreshRate=144)]
                data = dict(outputs=[screen])
                self.assertIn("60*, 144 Hz", tool["modes"](data))
                self.assertIn("up to 144 Hz", tool["recommend"](data))
                screen["modes"] = invalid
                self.assertIn("No modes reported", tool["modes"](data))
                self.assertIn("current mode unknown", tool["recommend"](data))

    def test_malformed_connectors_do_not_hide_valid_displays(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      vrrPolicy=2, modes=[dict(id=1, size=dict(width=1920, height=1080),
                                               refreshRate=144)])
        data = dict(outputs=[None, 7, "bad", dict(connected=True),
                             dict(name="", connected=True), screen])
        self.assertIn("144* Hz", tool["modes"](data))
        self.assertIn("up to 144 Hz", tool["recommend"](data))
        self.assertIn("DP-1: VRR policy Automatic", tool["vrr"](data))

    def test_invalid_output_container_returns_failure(self):
        for action in ("modes", "recommend", "vrr"):
            with self.subTest(action=action), patch("sys.argv", ["quantum-display", action]), patch(
                    "subprocess.check_output", return_value=b'{"outputs": {}}'), patch("sys.stderr"):
                self.assertEqual(tool["main"](), 1)

    def test_malformed_connection_and_enabled_flags(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      vrrPolicy=2, modes=[dict(id=1, size=dict(width=1920, height=1080),
                                               refreshRate=144)])
        for invalid in ("false", "true", 1, [], {}, None):
            with self.subTest(invalid=invalid):
                data = dict(outputs=[dict(screen, connected=invalid)])
                self.assertIn("No connected", tool["modes"](data))
                self.assertIn("No connected", tool["vrr"](data))
                self.assertIn("No eligible", tool["recommend"](data))
                data = dict(outputs=[dict(screen, enabled=invalid)])
                self.assertIn("DP-1 (disabled)", tool["modes"](data))
                self.assertNotIn("144*", tool["modes"](data))
                self.assertIn("No eligible", tool["recommend"](data))
        self.assertIn("144* Hz", tool["modes"](dict(outputs=[screen])))
        self.assertIn("up to 144 Hz", tool["recommend"](dict(outputs=[screen])))

    def test_duplicate_current_mode_id_is_ambiguous(self):
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=1, size=dict(width=1920, height=1080), refreshRate=60),
                             dict(id="1", size=dict(width=1280, height=720), refreshRate=144)])
        other = dict(name="DP-2", connected=True, enabled=True, currentModeId="1",
                     modes=[dict(id=1, size=dict(width=1920, height=1080), refreshRate=120)])
        result = tool["recommend"](dict(outputs=[screen, other]))
        self.assertIn("DP-1: ambiguous current mode; no recommendation", result)
        self.assertIn("DP-2: 1920x1080 up to 120 Hz", result)
        self.assertNotIn("144 Hz", result)

    def test_duplicate_current_mode_is_not_marked(self):
        size = dict(width=1920, height=1080)
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=1, size=size, refreshRate=60),
                             dict(id="1", size=size, refreshRate=144)])
        other = dict(name="DP-2", connected=True, enabled=True, currentModeId="1",
                     modes=[dict(id=1, size=size, refreshRate=120)])
        result = tool["modes"](dict(outputs=[screen, other]))
        self.assertIn("60, 144 Hz", result)
        self.assertIn("Ambiguous current mode", result)
        self.assertNotIn("60*", result)
        self.assertNotIn("144*", result)
        self.assertIn("120* Hz", result)

    def test_recommend_excludes_ambiguous_candidate_modes(self):
        size = dict(width=1920, height=1080)
        screen = dict(name="DP-1", connected=True, enabled=True, currentModeId="1",
                      modes=[dict(id=1, size=size, refreshRate=60),
                             dict(id=2, size=size, refreshRate=144),
                             dict(id="2", size=dict(width=1280, height=720), refreshRate=240),
                             dict(id=3, size=size, refreshRate=120)])
        result = tool["recommend"](dict(outputs=[screen]))
        self.assertIn("up to 120 Hz", result)
        self.assertNotIn("144 Hz", result)
