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

    def test_invalid_numeric_counters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            for value in ("nan", "inf", "-1"):
                with self.subTest(load=value):
                    (root / "loadavg").write_text(f"{value} 0 0 1/2 123")
                    self.assertIsNone(report(root)["load"])
            for line in ("some total=1", "some avg10=nan avg60=0 avg300=0 total=1",
                         "some avg10=101 avg60=0 avg300=0 total=1", ""):
                with self.subTest(pressure=line):
                    (root / "pressure/cpu").write_text(line)
                    self.assertIsNone(report(root)["cpu_pressure"])

    def test_blank_pressure_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            (root / "pressure/cpu").write_text(
                "some avg10=0 avg60=0 avg300=0 total=1\n\n")
            self.assertEqual(report(root)["cpu_pressure"]["some"]["total"], 1)

    def test_duplicate_pressure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            path = root / "pressure/cpu"
            line = "some avg10=0 avg60=0 avg300=0 total=1"
            for invalid in (line + " total=2", line + "\n" + line):
                with self.subTest(invalid=invalid):
                    path.write_text(invalid)
                    self.assertIsNone(report(root)["cpu_pressure"])
            path.write_text(line + "\n" + line.replace("some", "full"))
            self.assertEqual(set(report(root)["cpu_pressure"]), {"some", "full"})

    def test_pressure_category_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            path = root / "pressure/cpu"
            counters = " avg10=0 avg60=0 avg300=0 total=1"
            for categories in (("full",), ("other",), ("some", "other")):
                with self.subTest(categories=categories):
                    path.write_text("\n".join(kind + counters for kind in categories))
                    self.assertIsNone(report(root)["cpu_pressure"])
            for categories in (("some",), ("some", "full")):
                with self.subTest(categories=categories):
                    path.write_text("\n".join(kind + counters for kind in categories))
                    self.assertEqual(set(report(root)["cpu_pressure"]), set(categories))

    def test_task_count_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "loadavg"
            for counts in ("0/0", "2/1", "-1/2", "0/-1"):
                with self.subTest(counts=counts):
                    path.write_text(f"0 0 0 {counts} 123\n")
                    self.assertIsNone(report(root)["load"])
            for counts in ("0/1", "1/1"):
                with self.subTest(counts=counts):
                    path.write_text(f"0 0 0 {counts} 123\n")
                    self.assertEqual(report(root)["load"]["tasks"], 1)

    def test_load_snapshot_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "loadavg"
            for snapshot in ("0 0 0 1/2", "0 0 0 1/2 bad",
                             "0 0 0 1/2 -1", "0 0 0 1/2 123 extra"):
                with self.subTest(snapshot=snapshot):
                    path.write_text(snapshot)
                    self.assertIsNone(report(root)["load"])
            path.write_text("0 0 0 1/2 123\n")
            self.assertEqual(report(root)["load"]["tasks"], 2)

    def test_task_count_ascii_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "loadavg"
            for counts in ("+1/2", "1/+2", "1/2_0", "١/2", "1/２", "1/2/3"):
                with self.subTest(counts=counts):
                    path.write_text(f"0 0 0 {counts} 123")
                    self.assertIsNone(report(root)["load"])
            path.write_text("0 0 0 1/20 123")
            self.assertEqual(report(root)["load"]["tasks"], 20)

    def test_pressure_total_ascii_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            path = root / "pressure/cpu"
            for total in ("+1", "1_0", "١", "２", "-0", "1.0"):
                with self.subTest(total=total):
                    path.write_text(f"some avg10=0 avg60=0 avg300=0 total={total}")
                    self.assertIsNone(report(root)["cpu_pressure"])
            for total in ("0", "18446744073709551615"):
                path.write_text(f"some avg10=0 avg60=0 avg300=0 total={total}")
                self.assertEqual(report(root)["cpu_pressure"]["some"]["total"], int(total))

    def test_decimal_counter_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pressure").mkdir()
            for value in ("+1", "-0", "1_0", "١", "１", "1e0", ".5", "1."):
                with self.subTest(value=value):
                    (root / "loadavg").write_text(f"{value} 0 0 1/2 123")
                    (root / "pressure/cpu").write_text(
                        f"some avg10={value} avg60=0 avg300=0 total=1")
                    result = report(root)
                    self.assertIsNone(result["load"])
                    self.assertIsNone(result["cpu_pressure"])
            for value in ("0", "0.25", "100.00"):
                with self.subTest(value=value):
                    (root / "loadavg").write_text(f"{value} 0 0 1/2 123")
                    (root / "pressure/cpu").write_text(
                        f"some avg10={value} avg60=0 avg300=0 total=1")
                    result = report(root)
                    self.assertEqual(result["load"]["1m"], float(value))
                    self.assertEqual(result["cpu_pressure"]["some"]["avg10"], float(value))
