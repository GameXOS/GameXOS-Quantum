import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/bin/quantum-hardware"
loader = importlib.machinery.SourceFileLoader("quantum_hardware", str(BIN))
spec = importlib.util.spec_from_loader(loader.name, loader)
hardware = importlib.util.module_from_spec(spec)
loader.exec_module(hardware)


class HardwareDetectionTest(unittest.TestCase):
    def test_missing_and_malformed_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cpuinfo").write_text("vendor_id\n")
            self.assertEqual(hardware.detect(root, root / "pci"),
                             {"cpu_vendor": None, "gpu": [], "swap": None, "mode": "read-only"})
            (root / "cpuinfo").write_bytes(b"\xff")
            self.assertIsNone(hardware.detect(root, root / "pci")["cpu_vendor"])

    def test_multiple_pci_gpus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cpuinfo").write_text("vendor_id : GenuineIntel\n")
            pci = root / "pci"
            for name, cls, vendor in (("0000:02:00.0", "0x030200", "0x1002"),
                                      ("0000:00:02.0", "0x030000", "0x8086"),
                                      ("0000:03:00.0", "0x020000", "0x10de")):
                p = pci / name
                p.mkdir(parents=True)
                (p / "class").write_text(cls)
                (p / "vendor").write_text(vendor)
            (pci / "0000:00:02.0" / "driver").symlink_to("/sys/bus/pci/drivers/i915")
            result = hardware.detect(root, pci)
            self.assertEqual(result["cpu_vendor"], "GenuineIntel")
            self.assertEqual([g["profile"] for g in result["gpu"]], ["Intel", "AMD"])
            self.assertEqual([g["driver"] for g in result["gpu"]], ["i915", None])
