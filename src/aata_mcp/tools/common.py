"""Shared helpers used by multiple tool packages."""

from __future__ import annotations

import os
import time
from pathlib import Path

from mcp.server.mcpserver import Image
from mcp.types import CallToolResult, TextContent

from aata_mcp import adb, android
from aata_mcp.models.ui import ScreenshotResult

_ARTIFACT_DIR = Path(os.getenv("AATA_ARTIFACT_DIR", "artifacts"))


def artifact_path(kind: str, serial: str, suffix: str) -> Path:
    """Return a unique path under the configured artifact directory."""

    directory = _ARTIFACT_DIR / kind
    directory.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return (directory / f"{serial}_{stamp}_{time.time_ns()}{suffix}").resolve()


def capture_screenshot(
    serial: str,
    label: str,
    display_id: int | None = None,
) -> CallToolResult:
    """Capture a PNG, save it and return it inline with structured metadata."""

    args = ["screencap", "-p"]
    if display_id is not None:
        args.extend(["-d", str(display_id)])
    data = adb.exec_out(serial, args, timeout=30)

    path = artifact_path("screenshots", serial, ".png")
    path.write_bytes(data)

    size = android.get_screen_size(serial)
    width, height = size if size is not None else (0, 0)
    result = ScreenshotResult(
        device_id=serial,
        path=str(path),
        width=width,
        height=height,
        size_bytes=len(data),
    )
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=(
                    f"{label} screenshot captured from {serial} "
                    f"({width}x{height}, saved to {path})."
                ),
            ),
            Image(path=path).to_image_content(),
        ],
        structured_content=result.model_dump(mode="json"),
    )
