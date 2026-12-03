"""Resolve the Prism workspace SDK and firmware without silent legacy fallbacks."""
from pathlib import Path
import os


def _resolve(explicit, env_name, default_path, required, label):
    configured = explicit if explicit is not None else os.environ.get(env_name)
    candidates = [Path(configured)] if configured else [Path(default_path)]
    for candidate in candidates:
        resolved = candidate.expanduser().resolve()
        if (resolved / required).is_file():
            return resolved
    searched = ", ".join(str(path.expanduser().resolve()) for path in candidates)
    raise SystemExit(
        f"{label} not found. Pass an explicit path or set {env_name}; "
        f"expected {required}. Searched: {searched}"
    )


def resolve_sdk(explicit, apps_root, required=Path("tools/build.py")):
    """Resolve SDK from CLI, ASTER_SDK, or the sibling prism-sdk directory."""
    apps_root = Path(apps_root).resolve()
    return _resolve(
        explicit, "ASTER_SDK", apps_root.parent / "prism-sdk",
        Path(required), "Prism SDK",
    )


def resolve_firmware(explicit, apps_root):
    """Resolve firmware from CLI, ASTER_FIRMWARE, or sibling PrismOS."""
    apps_root = Path(apps_root).resolve()
    return _resolve(
        explicit, "ASTER_FIRMWARE", apps_root.parent / "PrismOS",
        Path("resources/fonts/NOTICE"), "PrismOS firmware",
    )
