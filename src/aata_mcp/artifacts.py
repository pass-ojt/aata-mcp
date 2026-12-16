"""Paths for files produced by observation tools."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

_ARTIFACT_DIR = Path(os.getenv("AATA_ARTIFACT_DIR", "artifacts"))
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def artifact_path(kind: str, name: str, suffix: str) -> Path:
    """Return a unique path under the artifact directory.

    ``kind`` groups files (``screenshots``, ``videos``) and ``name`` is a short
    label such as the device and screen id.
    """

    directory = _ARTIFACT_DIR / kind
    directory.mkdir(parents=True, exist_ok=True)
    safe_name = _UNSAFE.sub("_", name).strip("_") or "capture"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return (directory / f"{safe_name}_{stamp}_{time.time_ns()}{suffix}").resolve()
