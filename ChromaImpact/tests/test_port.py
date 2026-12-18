"""Adapter tests; use synthetic fixtures, never upstream game assets."""
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "tools/build.py"
SPEC = importlib.util.spec_from_file_location("chroma_port", MODULE)
port = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(port)


def device_fixture():
    return "\n".join([port.OLD_BANK, port.OLD_READ, port.OLD_DISPLAY_CHECK,
                      port.OLD_SURFACE_FORMAT, port.OLD_CREATE])


def fake_ast(path, *, aot=1, external=True, board="fakepod-s31",
             abi="4.5.0", app=port.APP_ID):
    manifest = json.dumps({"id": app, "abi": {"min": "4.5", "target": abi},
                           "supported_boards": [board]}).encode()
    data = bytearray(72)
    data[:4] = b"ASTP"
    struct.pack_into("<HH", data, 4, 1, 72)
    struct.pack_into("<II", data, 12, 72, len(manifest))
    struct.pack_into("<III", data, 28, 0, aot, 0)
    struct.pack_into("<II", data, 64, 0, 0 if external else 100)
    path.write_bytes(data + manifest)


class PortTests(unittest.TestCase):
    def test_exact_surface_mapping_and_audio_bank(self):
        patched = port.adapt_device(device_fixture())
        self.assertIn("info.app_width==460&&info.app_height==460", patched)
        self.assertIn("scaled?ASTER_SURFACE_F_SCALE_FIT:0", patched)
        self.assertIn("mapped.width!=480||mapped.height!=480", patched)
        self.assertIn("mapped.pitch<960", patched)
        self.assertIn("!(mapped.flags&ASTER_SURFACE_F_SCALE_FIT)", patched)
        self.assertIn("aster_surface_destroy(surface);surface=0;return -8;", patched)
        self.assertIn("bank[(SOUND_BANK_BYTES+3u)/4u]", patched)
        self.assertIn("bank,SOUND_BANK_BYTES", patched)
        self.assertNotIn(port.OLD_BANK, patched)

    def test_patch_rejects_missing_or_duplicate_anchor(self):
        for bad in [device_fixture().replace(port.OLD_CREATE, ""),
                    device_fixture() + port.OLD_CREATE,
                    port.adapt_device(device_fixture())]:
            with self.assertRaises(ValueError):
                port.adapt_device(bad)

    def test_safe_path(self):
        self.assertEqual(str(port.safe_relative("res/audio/test.mp3")),
                         "res/audio/test.mp3")
        for path in ["../bad", "res/../bad", "/etc/passwd", "C:/bad",
                     "res\\bad", "res//bad", "res/./bad", "", None]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                port.safe_relative(path)

    def test_stage_manifest_and_exact_resource_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "upstream"
            root.mkdir()
            tracked = set()

            def make(name, content):
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content)
                tracked.add(name)

            assets = ["res/music/clip%02d.wav" % i for i in range(40)]
            manifest = ('[app]\nid="aster.chromaimpact"\nversion="1.4.1"\n'
                        'icon="res/icon.bin"\nassets=' + json.dumps(assets))
            make("ChromaImpact/app.toml", manifest.encode())
            make("ChromaImpact/src/device.c", device_fixture().encode())
            make("ChromaImpact/src/app.h", b"/* synthetic fixture */")
            make("ChromaImpact/res/icon.bin", b"ASTIfixture")
            make("LICENSE", b"fake test license")
            make("THIRD_PARTY_NOTICES.md", b"fake test notice")
            for i, name in enumerate(assets):
                make("ChromaImpact/" + name, bytes([i, 10, 13, 255]))
            make("ChromaImpact/res/unused.wav", b"not in the asset manifest")
            project, resources, report = port.stage(root, tracked,
                Path(tmp) / "output", version="1.4.2")
            self.assertEqual(report["app_version"], "1.4.2")
            self.assertEqual(report["source_files"], 2)
            self.assertEqual(len(report["assets"]), 40)
            self.assertEqual(report["runtime_asset_bytes"], 160)
            self.assertEqual((resources / assets[-1]).read_bytes(), bytes([39, 10, 13, 255]))
            self.assertTrue((resources / "licenses/LICENSE").is_file())
            self.assertFalse((resources / "res/unused.wav").exists())
            self.assertFalse((project / "res/music").exists())
            self.assertEqual((project / "res/icon.bin").read_bytes(), b"ASTIfixture")
            self.assertIn("ASTER_SURFACE_F_SCALE_FIT", (project / "src/device.c").read_text())
            self.assertEqual((root / "ChromaImpact/src/device.c").read_text(), device_fixture())

    def test_no_untracked_resource(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "fake.bin").write_bytes(b"f")
            with self.assertRaises(ValueError):
                port.tracked_file(root, set(), "fake.bin")

    def test_package_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "app.ast"
            fake_ast(package)
            self.assertEqual(port.verify_package(package, False)["aot_bytes"], 1)
            fake_ast(package, aot=0)
            self.assertEqual(port.verify_package(package, True)["embedded_asset_bytes"], 0)
            for opts, no_aot in [({}, True), ({"aot": 0}, False),
                                 ({"external": False}, False),
                                 ({"abi": "4.7.0"}, False),
                                 ({"board": "osptek-p4-st7102"}, False)]:
                fake_ast(package, **opts)
                with self.subTest(opts=opts), self.assertRaises(ValueError):
                    port.verify_package(package, no_aot)
            package.write_bytes(b"ASTP")
            with self.assertRaises(ValueError):
                port.verify_package(package, False)
            package.write_bytes(b"x" * (port.PACKAGE_LIMIT + 1))
            with self.assertRaises(ValueError):
                port.verify_package(package, False)

    def test_promote_replacement_and_failed_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            final = root / "output"
            final.mkdir()
            (final / "old").touch()
            with self.assertRaises(FileNotFoundError):
                port.promote(root / "absent", final)
            self.assertTrue((final / "old").exists())
            next_stage = root / "next"
            next_stage.mkdir()
            (next_stage / "new").touch()
            port.promote(next_stage, final)
            self.assertTrue((final / "new").exists())
            self.assertFalse((final / "old").exists())


if __name__ == "__main__":
    unittest.main()
