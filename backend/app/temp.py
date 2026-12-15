"""Temporary file storage for uploaded and generated media.

Files live under a single temp root with a short TTL. A :func:`sweep`
helper is registered on application startup so stale files are removed.
"""

from __future__ import annotations

import os
import shutil
import time
import uuid
from pathlib import Path

TEMP_ROOT = Path(os.getenv("STEGO_TEMP_DIR", "temp_files"))
TTL_SECONDS = int(os.getenv("STEGO_TEMP_TTL", "3600"))


def ensure_root() -> Path:
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    return TEMP_ROOT


def new_path(suffix: str = "") -> Path:
    return ensure_root() / f"{uuid.uuid4().hex}{suffix}"


def save_upload(data: bytes, suffix: str) -> Path:
    path = new_path(suffix)
    path.write_bytes(data)
    return path


def age_seconds(path: Path) -> float:
    return time.time() - path.stat().st_mtime


def sweep(max_age: int = TTL_SECONDS) -> int:
    """Delete files older than ``max_age`` seconds. Returns count removed."""
    root = ensure_root()
    removed = 0
    for entry in root.iterdir():
        try:
            if entry.is_file() and age_seconds(entry) > max_age:
                entry.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def cleanup_all() -> None:
    root = ensure_root()
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)
