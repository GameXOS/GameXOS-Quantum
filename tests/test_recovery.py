import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/lib/quantum-recovery.py"
spec = importlib.util.spec_from_file_location("quantum_recovery", path)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)

class RecoveryTests(unittest.TestCase):
    @patch.object(recovery.subprocess, "run")
    def test_reports_failure(self, run):
        run.return_value = subprocess.CompletedProcess(["lsblk"], 1, "", "denied")
        self.assertIn("exit 1", recovery.collect([("Disks", ("lsblk",))]))
        self.assertIn("denied", recovery.collect([("Disks", ("lsblk",))]))
        self.assertEqual(run.call_args.kwargs["timeout"], 15)

    @patch.object(recovery.subprocess, "run", side_effect=FileNotFoundError("missing"))
    def test_missing_tool(self, run):
        self.assertIn("unavailable", recovery.collect([("Disks", ("lsblk",))]))

    @patch.object(recovery.subprocess, "run", side_effect=subprocess.TimeoutExpired("lsblk", 15))
    def test_timeout(self, run):
        self.assertIn("unavailable", recovery.collect([("Disks", ("lsblk",))]))
