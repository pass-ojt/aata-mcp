"""Environment discovery and device lifecycle tools."""

from __future__ import annotations

from aata_mcp.contract.models import Connection, EnvironmentStatus, RebootResult
from aata_mcp.models.common import ActionOutcome
from aata_mcp.models.environment import (
    ConnectDeviceRequest,
    DisconnectDeviceRequest,
    RebootDeviceRequest,
    ResetDeviceRequest,
)
from aata_mcp.server import mcp
from aata_mcp.tools.common import environment, environment_errors, outcome
from aata_mcp.tools.registry import model_tool


@mcp.tool()
def inspect_environment() -> EnvironmentStatus:
    """Report the testing bench: devices, screens, controls and vehicle access.

    Purpose: Show what the tester can see and operate before a scenario starts.

    When to use: Call this first in every scenario, and whenever the scenario
    does not name the devices under test. The device and screen ids returned
    here are the ids every other tool expects.

    Input: none.

    Behavior: Read-only. Only devices currently present on the bench are
    listed. A device that is offline or booting is reported but cannot be
    operated until it becomes ready.

    Output: Every device with its kind, status, capabilities, screens,
    physical controls and physical connections; whether vehicle signals are
    available; and a short summary of the bench.
    """

    with environment_errors():
        return environment().inspect()


@model_tool(mcp)
def reset_device(request: ResetDeviceRequest) -> ActionOutcome:
    """Return a device to a neutral state: awake, unlocked and on its home screen.

    Purpose: Give a scenario a clean starting point.

    When to use: Between scenarios, after a previous test left an app open, or
    when the screen is dark or shows the lock screen.

    Input: device_id (optional, defaults to the head unit).

    Behavior: Wakes the device, dismisses the lock screen and sends the Home
    action. It does not clear app data or uninstall anything.

    Output: The device that was reset and a short confirmation.
    """

    with environment_errors():
        device_id = environment().reset_device(request.device_id)
    return outcome(
        "reset_device",
        "Device is awake and on its home screen.",
        device_id=device_id,
    )


@model_tool(mcp)
def reboot_device(request: RebootDeviceRequest) -> RebootResult:
    """Restart a device and optionally wait until it finishes booting.

    Purpose: Exercise boot behavior, or restore a device that stopped
    responding.

    When to use: Scenarios that test startup, or as a recovery step after a
    failed interaction. Do not use it when a scenario only needs a clean screen;
    reset_device is faster.

    Input: device_id (optional, defaults to the head unit), whether to wait for
    boot, and the maximum wait.

    Behavior: Requests a restart. With wait enabled, the tool returns only after
    the device reports that boot completed, so a ready result means the next
    tool call can run.

    Output: Whether the device became ready and how long the wait took.
    """

    with environment_errors():
        return environment().reboot_device(
            request.device_id, request.wait, request.timeout_s
        )


@model_tool(mcp)
def connect_device(request: ConnectDeviceRequest) -> Connection:
    """Physically attach an external device to the head unit.

    Purpose: Reproduce the tester plugging a USB storage device or a media
    player into the car.

    When to use: A scenario starts by connecting an external device and expects
    the HMI to react to it.

    Input: the external device_id from inspect_environment, an optional host_id
    (defaults to the head unit) and an optional port.

    Behavior: The current emulated bench cannot change physical connections and
    returns an unsupported error. The tool is still the correct contract for a
    bench that supports it; do not retry the same call after that error.

    Output: The resulting connection when the environment supports it.
    """

    with environment_errors():
        return environment().connect_device(
            request.device_id, request.host_id, request.port
        )


@model_tool(mcp)
def disconnect_device(request: DisconnectDeviceRequest) -> Connection:
    """Physically detach an external device from the head unit.

    Purpose: Reproduce the tester unplugging a USB storage device or a media
    player.

    When to use: A scenario checks that the HMI notices a device removal.

    Input: the external device_id from inspect_environment.

    Behavior: The current emulated bench cannot change physical connections and
    returns an unsupported error. The tool is still the correct contract for a
    bench that supports it; do not retry the same call after that error.

    Output: The resulting connection when the environment supports it.
    """

    with environment_errors():
        return environment().disconnect_device(request.device_id)
