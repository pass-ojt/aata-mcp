"""Shared runtime helpers for the tool modules."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from fastmcp.exceptions import ToolError

from aata_mcp.adapters.emulator import EmulatorEnvironment
from aata_mcp.contract.environment import Environment
from aata_mcp.contract.errors import EnvironmentError
from aata_mcp.models.common import ActionOutcome


@lru_cache(maxsize=1)
def environment() -> Environment:
    """Return the environment adapter used by every tool."""

    return EmulatorEnvironment()


@contextmanager
def environment_errors() -> Iterator[None]:
    """Translate contract failures into agent-facing MCP tool errors."""

    try:
        yield
    except EnvironmentError as exc:
        raise ToolError(str(exc)) from exc


def outcome(
    action: str,
    message: str,
    *,
    device_id: str,
    screen_id: str | None = None,
) -> ActionOutcome:
    """Build the standard result of a device interaction."""

    return ActionOutcome(
        action=action,
        device_id=device_id,
        screen_id=screen_id,
        message=message,
    )
