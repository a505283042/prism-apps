"""Production Aster targets cannot be selected accidentally from Prism Apps."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PublicationGuardTests(unittest.TestCase):
    def test_no_default_repository_or_legacy_target(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'out'
            base = [sys.executable, str(ROOT / 'tools/prepare-publication.py'),
                    '--output', str(out), '--tag', 'test']
            for args, error in [
                ([], '--repository'),
                (['--repository', 'hello-myj/aster-releases'], 'Legacy Aster release'),
                (['--repository', 'a505283042/aster-releases'], 'Legacy Aster release'),
                (['--repository', 'a505283042/prism-releases', '--origin',
                  'https://aster-releases.obs.cn-south-1.myhuaweicloud.com'], 'Legacy Aster production'),
            ]:
                with self.subTest(args=args):
                    result = subprocess.run(base + args, text=True, capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertFalse(out.exists())
                    self.assertFalse((out.parent / 'input-test').exists())


if __name__ == '__main__':
    unittest.main()
