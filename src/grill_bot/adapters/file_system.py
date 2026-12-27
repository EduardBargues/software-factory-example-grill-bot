"""File-system adapter — pure functions over the local filesystem (pathlib/json only).

Speaks `pathlib.Path` — the filesystem's own type. The use case composes the paths, so this
adapter never sees another technology's model (one tech per adapter). See CODING_STANDARDS.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path


def ensure_dir(path: Path) -> None:
    """Creates `path` (and any parents) if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def make_unique_dir(parent: Path, prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix, dir=parent))


def copy_tree(src: Path, dst: Path) -> None:
    """Recursively copies the `src` directory tree to `dst` (which must not yet exist)."""
    shutil.copytree(src, dst)


def remove(path: Path) -> None:
    """Recursively removes `path` if present (best-effort)."""
    shutil.rmtree(path, ignore_errors=True)


def write_json(path: Path, data: dict[str, object]) -> None:
    """Writes `data` as pretty JSON to `path`."""
    path.write_text(json.dumps(data, indent=2))


def resolve(path: Path) -> Path:
    return path.resolve()


def is_file(path: Path) -> bool:
    return os.path.isfile(path)
