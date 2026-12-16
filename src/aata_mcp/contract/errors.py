"""Agent-facing failures raised by an environment adapter.

Every adapter failure is one of these types. The message is shown to the
agent, so it must say what failed and what the agent can do next. It must not
contain raw command output, stack traces or transport details; keep those in
the exception chain (``raise ... from exc``) for logs instead.
"""

from __future__ import annotations


class EnvironmentError(Exception):
    """An action the environment could not perform."""


class DeviceNotFound(EnvironmentError):
    """The requested device, screen, control or signal is not in the environment.

    The message lists the ids that do exist so the agent can correct itself
    without another discovery round-trip.
    """


class DeviceNotReady(EnvironmentError):
    """The device exists but cannot be used right now (booting, offline, ...)."""


class UnsupportedCapability(EnvironmentError):
    """This environment does not implement the interaction.

    Distinct from :class:`ActionFailed`: retrying the same call will never
    succeed here, so the agent should report or adapt instead of retrying.
    """


class InvalidRequest(EnvironmentError):
    """The request itself is wrong for the environment (bad point, bad value).

    The message states the accepted range or form so the agent can fix the
    call. Retrying unchanged will fail again.
    """


class ActionFailed(EnvironmentError):
    """The environment attempted the action and it failed.

    Used for transport problems and device-side refusals. Unlike
    :class:`UnsupportedCapability`, a later retry may succeed (for example
    after the device is reset or reconnected).
    """
