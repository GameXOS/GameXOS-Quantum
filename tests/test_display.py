import runpy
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
            call.assert_called_once_with(["kscreen-doctor", "-o"])

    def test_settings(self):
        with patch("sys.argv", ["quantum-display", "settings"]), patch("subprocess.call", return_value=1) as call:
            self.assertEqual(tool["main"](), 1)
            call.assert_called_once_with(["kcmshell6", "kcm_kscreen"])
