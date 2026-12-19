import runpy
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/bin"
report = runpy.run_path(str(BIN / "quantum-cpu-scheduler"))["report"]


class SchedulerTest(unittest.TestCase):
    def test_load_and_pressure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            (root / "loadavg").write_text("0.25 0.50 1.00 2/100 123\n")
            (root / "pressure/cpu").write_text(
                "some avg10=0.25 avg60=0.10 avg300=0.05 total=12345\n")
            result = report(root)
            self.assertEqual(result["load"], {
                "1m": 0.25, "5m": 0.5, "15m": 1.0,
                "runnable": 2, "tasks": 100})
            self.assertEqual(result["cpu_pressure"]["some"]["total"], 12345)
            self.assertEqual(result["cpu_pressure"]["some"]["avg10"], 0.25)

    def test_missing_kernel_interfaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(report(Path(tmp)), {
                "load": None, "cpu_pressure": None})

    def test_malformed_kernel_interfaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            (root / "loadavg").write_text("invalid")
            (root / "pressure/cpu").write_text("some total=invalid")
            self.assertEqual(report(root), {
                "load": None, "cpu_pressure": None})
