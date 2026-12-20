import importlib.machinery
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'config/includes.chroot/usr/local/bin/quantum-session-check'
loader = importlib.machinery.SourceFileLoader('session_check', str(PATH))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)


class SessionTests(unittest.TestCase):
    def check(self, properties='', processes='plasmashell\nkwin_wayland\n'):
        def run(*args):
            if args[1] == 'list-sessions':
                return '2 1000 live seat0 tty2\n'
            if args[1] == 'show-session':
                return properties
            return processes
        return module.active_plasma(run)

    def test_wayland(self):
        self.assertTrue(self.check('Active=yes\nRemote=no\nClass=user\nType=wayland\nUser=1000'))

    def test_x11(self):
        self.assertTrue(self.check('Active=yes\nRemote=no\nClass=user\nType=x11\nUser=1000', 'plasmashell\nkwin_x11'))

    def test_reject_non_desktop_sessions(self):
        base = 'Active=yes\nRemote=no\nClass=user\nType=wayland\nUser=1000'
        for old, new in [('Active=yes','Active=no'), ('Remote=no','Remote=yes'), ('Class=user','Class=greeter'), ('Type=wayland','Type=tty'), ('User=1000','User=0')]:
            with self.subTest(new=new):
                self.assertFalse(self.check(base.replace(old, new)))

    def test_missing_compositor(self):
        self.assertFalse(self.check('Active=yes\nRemote=no\nClass=user\nType=wayland\nUser=1000', 'plasmashell'))
