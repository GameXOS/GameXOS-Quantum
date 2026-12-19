import os
import subprocess
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/bin/quantum-gpu"


class GpuMonitorTest(unittest.TestCase):
    def monitor(self, root):
        return subprocess.check_output(
            ["sh", str(BIN), "monitor"], text=True,
            env={**os.environ, "QUANTUM_DRM_ROOT": str(root)})

    def test_bound_and_unbound_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("card0", "card12", "card0-HDMI-A-1", "card1foo2"):
                (root / name / "device").mkdir(parents=True)
            device = root / "card0/device"
            (device / "driver").symlink_to("/sys/bus/pci/drivers/amdgpu")
            (device / "gpu_busy_percent").write_text("42\n")
            output = self.monitor(root)
            self.assertIn("card0\n  driver: amdgpu", output)
            self.assertIn("gpu_busy_percent: 42", output)
            self.assertIn("card12\n  driver: unbound-or-unavailable", output)
            self.assertNotIn("HDMI", output)
            self.assertNotIn("foo", output)

    def test_no_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.monitor(tmp), "No DRM GPU device detected.\n")
