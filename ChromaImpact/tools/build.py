#!/usr/bin/env python3
"""Prepare a pinned, user-supplied Aster checkout and build for Prism ABI 4.5.

No downloads. No upstream checkout edits. No assets committed to this repo.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib

PROJECT = Path(__file__).resolve().parents[1]
APPS = PROJECT.parent
UPSTREAM_COMMIT = "063d30949923ed8b066aa93ecc14d4bd4381e18f"
APP_ID = "aster.chromaimpact"
ABI = "4.5.0"
PACKAGE_LIMIT = 4 * 1024 * 1024
UPSTREAM_PATH = "ChromaImpact"

# Apply exact anchors once. Refuse an unfamiliar upstream instead of silently
# emitting a partially patched binary. Only the device compatibility layer is
# altered; game rules, rendering and source assets remain upstream.
OLD_DISPLAY_CHECK = (
    "    if(aster_display_get_info(0,&info,sizeof info)<0"
    "||info.app_width!=480||info.app_height!=480)return -3;\n"
)
OLD_SURFACE_FORMAT = ".height=480,.format=ASTER_PIXEL_RGB565};"
OLD_CREATE = "    if(aster_surface_create(&desc,sizeof desc,&surface)<0)return -2;\n"
OLD_BANK = "static uint32_t bank[SOUND_BANK_BYTES/4];"
OLD_READ = 'read_file("/assets/res/sound.bin",0,bank,sizeof bank)'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"upstream port anchor must occur exactly once: {old!r}")
    return text.replace(old, new, 1)


def adapt_device(text):
    text = replace_once(text, OLD_DISPLAY_CHECK, """\
    if(aster_display_get_info(0,&info,sizeof info)<0)return -3;
    bool scaled=info.app_width==460&&info.app_height==460;
    if(!scaled&&(info.app_width!=480||info.app_height!=480))return -3;
""")
    text = replace_once(text, OLD_SURFACE_FORMAT,
                        ".height=480,.format=ASTER_PIXEL_RGB565,\n"
                        "        .flags=scaled?ASTER_SURFACE_F_SCALE_FIT:0};")
    text = replace_once(text, OLD_CREATE, OLD_CREATE + """\
    /* Prism owns the 480->460 pixel and touch mapping. Keep every game-space
       coordinate in the original 480x480 space. Reject unsupported firmware
       rather than render a 480-wide row into a smaller surface. */
    aster_surface_buffer_t mapped={.size=sizeof mapped,.version=1};
    if(aster_surface_acquire(surface,&mapped,sizeof mapped)!=ASTER_OK||
       !mapped.ptr||mapped.width!=480||mapped.height!=480||
       mapped.format!=ASTER_PIXEL_RGB565||mapped.pitch<960||(mapped.pitch&1)||
       (scaled&&!(mapped.flags&ASTER_SURFACE_F_SCALE_FIT))){
        aster_surface_destroy(surface);surface=0;return -8;
    }
""")
    # SOUND_BANK_BYTES is 902466 in 1.4.1. Floor division silently
    # omitted two bytes from the last sound. Round the backing array up,
    # but read exactly the resource's declared length, not its padded size.
    text = replace_once(text, OLD_BANK,
                        "static uint32_t bank[(SOUND_BANK_BYTES+3u)/4u];")
    return replace_once(text, OLD_READ,
                        'read_file("/assets/res/sound.bin",0,bank,SOUND_BANK_BYTES)')


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE
    ).stdout


def checked_upstream(root):
    root = root.resolve(strict=True)
    if Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").strip())).resolve() != root:
        raise ValueError("pass the aster-apps checkout root, not an app subdirectory")
    if git(root, "rev-parse", "HEAD").decode().strip() != UPSTREAM_COMMIT:
        raise ValueError(f"upstream HEAD must be {UPSTREAM_COMMIT} (ChromaImpact 1.4.1)")
    git(root, "diff", "--exit-code", "--quiet", UPSTREAM_COMMIT, "--",
        UPSTREAM_PATH, "LICENSE", "THIRD_PARTY_NOTICES.md")
    # Only tracked files from the pinned tree may be used; never accidentally
    # stage local saves, edited source or unrelated user data.
    tracked = set(git(root, "ls-tree", "-r", "--name-only", "-z",
                      UPSTREAM_COMMIT, "--", UPSTREAM_PATH, "LICENSE",
                      "THIRD_PARTY_NOTICES.md").decode("utf-8").split("\0"))
    return root, tracked


def safe_relative(name):
    if not isinstance(name, str):
        raise ValueError("path must be a string")
    path = PurePosixPath(name)
    if ("\\" in name or path.is_absolute()
            or not path.parts or any(p in ("", ".", "..") for p in name.split("/"))
            or ":" in name):
        raise ValueError(f"unsafe relative path: {name!r}")
    return path


def tracked_file(root, tracked, name):
    path = safe_relative(name)
    if name not in tracked:
        raise ValueError(f"not present in the pinned tree: {name}")
    source = root.joinpath(*path.parts)
    if (not source.is_file() or source.is_symlink()
            or not source.resolve().is_relative_to(root)
            or any(p.is_symlink() for p in source.parents if p != root and p.is_relative_to(root))):
        raise ValueError(f"missing or unsafe tracked file: {name}")
    return source


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy_tracked(root, tracked, name, destination):
    source = tracked_file(root, tracked, name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    if digest(source) != digest(destination):
        raise ValueError(f"copy failed integrity check: {name}")
    return {"bytes": destination.stat().st_size, "sha256": digest(destination)}


def stage(root, tracked, destination, version=None):
    original = tomllib.loads(tracked_file(root, tracked,
        f"{UPSTREAM_PATH}/app.toml").read_text(encoding="utf-8"))["app"]
    if original["id"] != APP_ID or original["version"] != "1.4.1":
        raise ValueError("upstream app identity/version differs from the pinned port")
    project = destination / "source"
    resources = destination / "resources"
    project.mkdir(parents=True)
    resources.mkdir()
    manifest = (PROJECT / "app.toml").read_text(encoding="utf-8")
    if version:
        if not re.fullmatch(r"\d+\.\d+\.\d+", version) or any(
                int(part) > 255 for part in version.split(".")):
            raise ValueError("version must have three numeric components in 0..255")
        manifest = replace_once(manifest, 'version = "1.4.1"', f'version = "{version}"')
    (project / "app.toml").write_text(manifest, encoding="utf-8")
    app = tomllib.loads(manifest)["app"]
    if app["assets"] or app["abi"] != ABI or app["abi_min"] != "4.5":
        raise ValueError("port manifest must keep a split-resource ABI 4.5 package")
    source_prefix = UPSTREAM_PATH + "/src/"
    source_files = sorted(p for p in tracked if p.startswith(source_prefix)
                          and PurePosixPath(p).suffix in (".c", ".h"))
    if not source_files or (source_prefix + "device.c") not in source_files:
        raise ValueError("missing pinned game source")
    for name in source_files:
        rel = safe_relative(name.removeprefix(UPSTREAM_PATH + "/"))
        copy_tracked(root, tracked, name, project.joinpath(*rel.parts))
    device = project / "src/device.c"
    device.write_text(adapt_device(device.read_text(encoding="utf-8")), encoding="utf-8")
    # Retain code provenance in the generated local source tree and include
    # notices in the read-only installed resource tree (not user saves).
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        copy_tracked(root, tracked, name, project / name)
        copy_tracked(root, tracked, name, resources / "licenses" / name)
    linked = resources / "licenses/UPSTREAM.txt"
    linked.write_text("Upstream: https://github.com/hello-myj/aster-apps\n"
                      f"Commit: {UPSTREAM_COMMIT}\n"
                      "Local PrismOS ABI 4.5 compatibility build; original assets retain "
                      "their individual rights and attribution.\n", encoding="utf-8")
    report = {}
    assets = original["assets"]
    if len(assets) != 40 or len(set(assets)) != len(assets):
        raise ValueError("expected 40 unique upstream runtime assets")
    for name in assets:
        rel = safe_relative(name)
        if rel.parts[0] != "res":
            raise ValueError(f"unexpected runtime asset path: {name}")
        report[name] = copy_tracked(root, tracked, f"{UPSTREAM_PATH}/{name}",
                                     resources.joinpath(*rel.parts))
    icon = safe_relative(original["icon"])
    if icon.as_posix() != app["icon"]:
        raise ValueError("upstream icon path changed")
    copy_tracked(root, tracked, f"{UPSTREAM_PATH}/{icon.as_posix()}",
                 project.joinpath(*icon.parts))
    if project.joinpath(*icon.parts).read_bytes()[:4] != b"ASTI":
        raise ValueError("upstream icon is not ASTI")
    return project, resources, {
        "upstream_commit": UPSTREAM_COMMIT, "app_version": app["version"],
        "abi": ABI, "source_files": len(source_files), "assets": report,
        "runtime_asset_bytes": sum(a["bytes"] for a in report.values()),
    }


def find_sdk(explicit):
    sys.path.insert(0, str(APPS / "tools"))
    from workspace_paths import resolve_sdk
    sdk = resolve_sdk(explicit, APPS)
    contract = json.loads((sdk / "contract/api.json").read_text(encoding="utf-8"))
    if contract["abi"] != ABI:
        raise ValueError(f"this port baseline requires SDK ABI {ABI}, got {contract['abi']}")
    board = json.loads((sdk / "hardware/fakepod-s31.json").read_text(encoding="utf-8"))
    if (board["display"]["width"], board["display"]["height"]) != (460, 460):
        raise ValueError("unexpected fakepod-s31 hardware profile")
    required = set(tomllib.loads((PROJECT / "app.toml").read_text(encoding="utf-8"))
                   ["app"]["requires"])
    if not required.issubset(board["capabilities"]):
        raise ValueError("S31 profile is missing required capabilities")
    if "ASTER_SURFACE_F_SCALE_FIT" not in (
            sdk / "include/aster/surface.h").read_text(encoding="utf-8"):
        raise ValueError("SDK does not advertise the required scaled surface")
    return sdk


def verify_package(path, no_aot):
    # SDK build.py already calls verify_ast.check, including allowed imports.
    # Additionally enforce the memory-critical port-specific package contract.
    if path.stat().st_size > PACKAGE_LIMIT:
        raise ValueError("AST exceeds the 4 MiB split-package limit")
    data = path.read_bytes()
    if not data.startswith(b"ASTP") or len(data) < 64:
        raise ValueError("expected a verified ASTP package")
    hdr = struct.unpack_from("<H", data, 6)[0]
    if hdr not in (64, 72) or len(data) < hdr:
        raise ValueError("invalid AST header length")
    mo, ml = struct.unpack_from("<II", data, 12)
    if mo < hdr or ml == 0 or mo + ml > len(data):
        raise ValueError("invalid AST manifest bounds")
    _, aot_bytes, _ = struct.unpack_from("<III", data, 28)
    assets_bytes = struct.unpack_from("<I", data, 68)[0] if hdr >= 72 else 0
    manifest = json.loads(data[mo:mo + ml])
    if (manifest["id"] != APP_ID or manifest["abi"]["min"] != "4.5"
            or manifest["abi"]["target"] != ABI
            or "fakepod-s31" not in manifest.get("supported_boards", [])):
        raise ValueError("AST manifest is not the tested S31 compatibility contract")
    if bool(aot_bytes) == no_aot or assets_bytes or len(data) > PACKAGE_LIMIT:
        raise ValueError("AST AOT mode, embedded assets or size disagrees with split strategy")
    return {"bytes": len(data), "sha256": digest(path), "aot_bytes": aot_bytes,
            "embedded_asset_bytes": assets_bytes}


def promote(staged, final):
    # Keep prior successful output if a new build or rename fails.
    final.parent.mkdir(parents=True, exist_ok=True)
    backup = final.with_name(final.name + ".previous")
    if backup.exists():
        raise ValueError(f"previous output recovery directory exists: {backup}")
    if final.exists():
        final.rename(backup)
    try:
        staged.rename(final)
    except BaseException:
        if backup.exists():
            backup.rename(final)
        raise
    if backup.exists():
        shutil.rmtree(backup)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True,
                        help="path to user-supplied aster-apps checkout at the pinned commit")
    parser.add_argument("--sdk", type=Path, help="prism-sdk root (or ASTER_SDK)")
    parser.add_argument("--no-aot", action="store_true", help="portable simulator only")
    parser.add_argument("--prepare-only", action="store_true", help="stage source and resources; no SDK build")
    parser.add_argument("--version", help="numeric local port version; increment for changed Store releases")
    args = parser.parse_args(argv)
    root, tracked = checked_upstream(args.upstream)
    sdk = None if args.prepare_only else find_sdk(args.sdk)
    build_root = PROJECT / "build"
    build_root.mkdir(exist_ok=True)
    variant = "sim" if args.no_aot else "s31"
    with tempfile.TemporaryDirectory(prefix="port-", dir=build_root) as tmp:
        work = Path(tmp)
        source, resources, report = stage(root, tracked, work / "prepared", args.version)
        if args.prepare_only:
            (source.parent / "port-report.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            target = build_root / f"prepared-{variant}"
            promote(source.parent, target)
            print(f"Prepared source/resources only: {target}")
            return 0
        workspace = work / "sdk-output"
        env = os.environ | {"ASTER_WORKSPACE": str(workspace), "ASTER_SDK": str(sdk),
                              "PYTHONUTF8": "1"}
        cmd = [sys.executable, str(sdk / "tools/build.py"), str(source),
               "--target", "riscv", "--no-aot" if args.no_aot else "--aot"]
        subprocess.run(cmd, cwd=source, env=env, check=True)
        package = workspace / "dist/riscv" / (APP_ID + ".ast")
        report["package"] = verify_package(package, args.no_aot)
        report["sdk_abi"] = ABI
        report["sdk_commit"] = git(sdk, "rev-parse", "HEAD").decode().strip()
        report["variant"] = variant
        report["hardware_verified"] = False
        release = work / "release"
        release.mkdir()
        shutil.copyfile(package, release / package.name)
        resources.rename(release / "resources")
        (release / "port-report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        target = PROJECT / "dist" / variant
        promote(release, target)
        # Keep the adapted corresponding source locally for debugging/rebuild.
        promote(source.parent, build_root / f"prepared-{variant}")
        print(f"Verified split package: {target / package.name}")
        print(f"Resources: {target / 'resources'}")
        print(f"Report: {target / 'port-report.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"ChromaImpact port: {exc}")
