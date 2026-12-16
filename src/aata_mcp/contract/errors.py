"""Agent-facing failures raised by an environment adapter."""

from __future__ import annotations


class EnvironmentError(Exception):
    """An action the environment could not perform.

    The message is shown to the agent, so it must say what failed and what the
    agent can do next. It must not contain raw command output.
    """


class DeviceNotFound(EnvironmentError):
    """The requested device, screen or control is not part of the environment."""


class DeviceNotReady(EnvironmentError):
    """The device exists but cannot be used right now."""


class UnsupportedCapability(EnvironmentError):
    """The environment does not implement this interaction."""


class ActionFailed(EnvironmentError):
    """The environment attempted the action and it failed."""
