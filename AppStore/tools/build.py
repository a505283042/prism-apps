"""Build a configured Store without editing the source manifest."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib
from urllib.parse import urlsplit

project = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--sdk", type=Path, help="SDK root (or set ASTER_SDK)")
p.add_argument("--target", choices=("riscv", "xtensa"), required=True)
defaults = tomllib.loads((project / 'app.toml').read_text(encoding='utf-8-sig'))['build']['defines']
default_url = json.loads(next(value.split('=', 1)[1] for value in defaults if value.startswith('STORE_URL=')))
p.add_argument("--server-url", default=default_url, help="Override STORE_URL from app.toml")
p.add_argument("--no-aot", action="store_true")
a = p.parse_args()
configured_sdk = a.sdk or (Path(os.environ['ASTER_SDK']) if os.environ.get('ASTER_SDK') else None)
sdk_candidates = [configured_sdk] if configured_sdk else [
    project.parents[1] / "prism-sdk",
    project.parents[1] / "aster-sdk",
]
sdk = next((candidate.expanduser().resolve() for candidate in sdk_candidates
            if (candidate.expanduser().resolve() / "tools" / "build.py").is_file()), None)
if sdk is None:
    p.error("SDK not found; pass --sdk PATH or set ASTER_SDK to a directory containing tools/build.py")
url = urlsplit(a.server_url)
if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password or url.query or url.fragment or any(ord(c) <= 32 or ord(c) >= 127 or c in "'\\" for c in a.server_url):
    p.error("server URL must be an ASCII HTTP(S) base URL without credentials/query/fragment")
configured = project / "build/configured" / a.target
configured.mkdir(parents=True, exist_ok=True)
shutil.copytree(project / "src", configured / "src", dirs_exist_ok=True)
shutil.copytree(project / "assets", configured / "assets", dirs_exist_ok=True)
manifest = (project / "app.toml").read_text(encoding="utf-8-sig")
if a.target == "xtensa":
        manifest = re.sub(r"heap = \d+", "heap = 393216", manifest)
    manifest = manifest.replace('orientation = "landscape"', 'orientation = "portrait"')
manifest = re.sub(r"defines = \[.*\]", "defines = ['STORE_URL=" + json.dumps(a.server_url.rstrip('/')) + "']", manifest)
(configured / "app.toml").write_text(manifest, encoding="utf-8")
environment = os.environ | {
    "ASTER_WORKSPACE": str(project / "build/sim" / a.target if a.no_aot else project),
    "ASTER_SDK": str(sdk),
}
cmd = [sys.executable, str(sdk / "tools/build.py"), str(configured), "--target", a.target, "--no-aot" if a.no_aot else "--aot"]
raise SystemExit(subprocess.run(cmd, env=environment).returncode)
