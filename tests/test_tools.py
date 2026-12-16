"""Tests for the advertised tool surface."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from aata_mcp.main import mcp

TEMPLATE = ("Description:", "Input:", "Output:", "Errors:")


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


def test_server_advertises_no_instructions() -> None:
    """The MCP provides actions only.

    Persona, workflow and task instructions belong to the connected agent
    system; the server must not inject any of them. Its advertisement is
    exactly the tool list: names, descriptions and schemas.
    """

    assert not (mcp.instructions or "").strip()


def test_advertisement_describes_actions_without_persona_or_implementation() -> None:
    """Tool text explains each action; it directs no one and names no implementation."""

    advertised: list[str] = []
    for tool in _tools().values():
        advertised.append(tool.description or "")
        advertised.append(json.dumps(tool.parameters))
        if tool.output_schema is not None:
            advertised.append(json.dumps(tool.output_schema))

    text = "\n".join(advertised).casefold()
    for term in (
        "tester",
        "you are",
        "when to use:",
        "purpose:",
        "emulat",
        "android",
        "bench",
    ):
        assert term not in text, f"advertisement mentions {term!r}"
    assert re.search(r"\badb\b", text) is None
    assert re.search(r"\b(you|your|should|must)\b", text) is None


def test_capture_screen_returns_content_without_output_schema() -> None:
    capture = _tools()["capture_screen"]

    assert capture.output_schema is None
    assert set(capture.parameters["properties"]) == {"device_id", "screen_id"}
