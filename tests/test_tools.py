"""Tests for the agent-facing tool surface."""

from __future__ import annotations

import asyncio
from typing import Any

from aata_mcp.main import mcp

TEMPLATE = ("Purpose:", "When to use:", "Input:", "Behavior:", "Output:")


def _tools() -> dict[str, Any]:
    return {tool.name: tool for tool in asyncio.run(mcp.list_tools())}


def test_request_models_are_exposed_as_flat_arguments() -> None:
    tap = _tools()["tap_screen"]

    assert set(tap.parameters["properties"]) == {
        "device_id",
        "screen_id",
        "x",
        "y",
    }
    assert tap.parameters["required"] == ["x", "y"]
    assert "request" not in tap.parameters["properties"]


def test_tools_follow_the_shared_description_template() -> None:
    for name, tool in _tools().items():
        description = tool.description or ""
        missing = [part for part in TEMPLATE if part not in description]
        assert not missing, f"{name} is missing {missing}"


def test_capture_screen_returns_content_without_output_schema() -> None:
    capture = _tools()["capture_screen"]

    assert capture.output_schema is None
    assert set(capture.parameters["properties"]) == {"device_id", "screen_id"}
