import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.workspace_paths import resolve_firmware, resolve_sdk


class WorkspacePathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.apps = self.base / "prism-apps"
        self.apps.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def make_sdk(self, path):
        (path / "tools").mkdir(parents=True)
        (path / "tools/build.py").write_text("# sdk entry", encoding="utf-8")
        return path

    def make_firmware(self, path):
        notice = path / "resources/fonts/NOTICE"
        notice.parent.mkdir(parents=True)
        notice.write_text("font notices", encoding="utf-8")
        return path

    def test_sibling_prism_sdk_is_default(self):
        prism = self.make_sdk(self.base / "prism-sdk")
        legacy = self.make_sdk(self.base / "aster-sdk")
        self.assertEqual(resolve_sdk(None, self.apps), prism.resolve())
        self.assertNotEqual(resolve_sdk(None, self.apps), legacy.resolve())

    def test_legacy_sdk_is_not_a_silent_fallback(self):
        self.make_sdk(self.base / "aster-sdk")
        with self.assertRaisesRegex(SystemExit, "Prism SDK not found"):
            resolve_sdk(None, self.apps)

    def test_explicit_sdk_path_wins_over_environment(self):
        explicit = self.make_sdk(self.base / "explicit-sdk")
        env_sdk = self.make_sdk(self.base / "env-sdk")
        with patch.dict(os.environ, {"ASTER_SDK": str(env_sdk)}):
            self.assertEqual(resolve_sdk(explicit, self.apps), explicit.resolve())

    def test_aster_sdk_environment_override_is_preserved(self):
        env_sdk = self.make_sdk(self.base / "env-sdk")
        with patch.dict(os.environ, {"ASTER_SDK": str(env_sdk)}):
            self.assertEqual(resolve_sdk(None, self.apps), env_sdk.resolve())

    def test_sibling_prismos_is_default(self):
        prism = self.make_firmware(self.base / "PrismOS")
        legacy = self.make_firmware(self.base / "aster-firmware")
        self.assertEqual(resolve_firmware(None, self.apps), prism.resolve())
        self.assertNotEqual(resolve_firmware(None, self.apps), legacy.resolve())

    def test_legacy_firmware_is_not_a_silent_fallback(self):
        self.make_firmware(self.base / "aster-firmware")
        with self.assertRaisesRegex(SystemExit, "PrismOS firmware not found"):
            resolve_firmware(None, self.apps)

    def test_firmware_environment_override_is_preserved(self):
        env_firmware = self.make_firmware(self.base / "custom-firmware")
        with patch.dict(os.environ, {"ASTER_FIRMWARE": str(env_firmware)}):
            self.assertEqual(resolve_firmware(None, self.apps), env_firmware.resolve())


if __name__ == "__main__":
    unittest.main()
