import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/lib/quantum-repair.py"
spec = importlib.util.spec_from_file_location("repair", path)
repair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repair)

class RepairTests(unittest.TestCase):
    def test_installed(self):
        self.assertTrue(repair.eligible("quiet", "0.3", False))
    def test_live(self):
        self.assertFalse(repair.eligible("boot=live", "0.3", False))
        self.assertFalse(repair.eligible("quiet", "0.3", True))
    def test_unknown(self):
        self.assertFalse(repair.eligible("quiet", "", False))
