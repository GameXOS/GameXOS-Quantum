import os
import subprocess
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / 'build.sh'
OUTPUTS = ('live-image-amd64.hybrid.iso', 'GameXOS-Quantum.iso',
           'GameXOS-Quantum.iso.sha256', 'boot-report.txt')


class BuildFreshnessTest(unittest.TestCase):
    def test_stale_outputs_cannot_pass_when_builder_produces_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in OUTPUTS:
                (root / name).write_text('stale')
            # Simulate a builder returning success without producing an ISO.
            lb = root / 'lb'
            lb.write_text('#!/bin/sh\nexit 0\n')
            lb.chmod(0o755)
            env = dict(os.environ, PATH=f'{root}:{os.environ["PATH"]}')
            result = subprocess.run(['bash', str(BUILD)], cwd=root, env=env,
                                    capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            for name in OUTPUTS:
                self.assertFalse((root / name).exists(), name)
