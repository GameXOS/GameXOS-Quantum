import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
import subprocess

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

    def test_disappearing_session_does_not_hide_ready_session(self):
        def run(*args):
            if args[1] == 'list-sessions':
                return '1 1000 live seat0 tty1\n2 1000 live seat0 tty2\n'
            if args[1] == 'show-session':
                if args[2] == '1':
                    raise subprocess.CalledProcessError(1, args)
                return 'Active=yes\nRemote=no\nClass=user\nType=wayland\nUser=1000'
            return 'plasmashell\nkwin_wayland\n'
        self.assertTrue(module.active_plasma(run))

    def test_failed_session_query_is_not_silently_ignored(self):
        def run(*args):
            if args[1] == 'list-sessions':
                return '1 1000 live seat0 tty1\n'
            raise subprocess.CalledProcessError(1, args)
        with self.assertRaises(subprocess.CalledProcessError):
            module.active_plasma(run)

    def test_failed_process_query_does_not_hide_ready_session(self):
        def run(*args):
            if args[0] == 'ps':
                if args[2] == '1000':
                    raise subprocess.CalledProcessError(1, args)
                return 'plasmashell\nkwin_wayland\n'
            if args[1] == 'list-sessions':
                return '1 1000 live seat0 tty1\n2 1001 live seat1 tty2\n'
            uid = '1000' if args[2] == '1' else '1001'
            return 'Active=yes\nRemote=no\nClass=user\nType=wayland\nUser=' + uid
        self.assertTrue(module.active_plasma(run))

    def test_failed_process_query_is_not_silently_ignored(self):
        def run(*args):
            if args[0] == 'ps':
                raise subprocess.CalledProcessError(1, args)
            if args[1] == 'list-sessions':
                return '1 1000 live seat0 tty1\n'
            return 'Active=yes\nRemote=no\nClass=user\nType=wayland\nUser=1000'
        with self.assertRaises(subprocess.CalledProcessError):
            module.active_plasma(run)
