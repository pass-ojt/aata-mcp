"""Inputs for screen observation tools."""

from __future__ import annotations

from pydantic import Field

from aata_mcp.models.common import ScreenTarget


class CaptureScreenRequest(ScreenTarget):
    """Capture a screenshot of one screen."""


class ReadScreenTextRequest(ScreenTarget):
    """Read the visible text of one screen."""


class RecordScreenRequest(ScreenTarget):
    """Record a short video of one screen."""

    duration_s: int = Field(
        default=5,
        ge=1,
        le=30,
        description="Recording length in seconds.",
    )
