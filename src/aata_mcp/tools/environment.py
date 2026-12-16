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
    """Report devices, screens, controls, connections and vehicle access.

    Description: Probes the connected testing environment and returns every
    device found in it, with kind, status, capabilities, screens, physical
    controls and physical connections, plus the vehicle access mode and a
    one-paragraph summary. Devices appear only when present in the
    environment at probe time. A device that is offline or booting is
    reported with that status and cannot be operated through the other tools
    until it becomes ready. The returned device, screen and control ids are
    the identifiers accepted by the other tools, and the reported defaults
    (head unit, primary screen) define the meaning of omitted optional ids
    elsewhere. Read-only.

    Input: none.

    Output: EnvironmentStatus with devices, vehicle status and summary.

    Errors: ActionFailed when the environment cannot be probed.
    """

    with environment_errors():
        return environment().inspect()


@model_tool(mcp)
def reset_device(request: ResetDeviceRequest) -> ActionOutcome:
    """Return a device to a neutral state: awake, unlocked, on its home screen.

    Description: Wakes the device, dismisses the lock screen when present and
    performs the home action, independent of the app previously in front.
    App data is not cleared and nothing is uninstalled. The result confirms
    delivery of the wake/home actions, not any further screen state.

    Input: device_id (optional; default: the head unit).

    Output: ActionOutcome naming the device that was reset.

    Errors: DeviceNotFound for an unknown device_id (the error lists the
    known devices); DeviceNotReady when the device is offline or booting;
    ActionFailed on transport failure.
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
    """Restart a device, optionally waiting until it finishes booting.

    Description: Requests a restart of the device, which is unavailable
    during boot. With wait enabled (the default) the call returns after boot
    completion is reported or after timeout_s, whichever comes first, and
    the result states which happened and how long the wait took. With wait
    disabled the call returns immediately after the restart request, with
    ready=false and no waited time.

    Input: device_id (optional; default: the head unit), wait (boolean),
    timeout_s (maximum boot wait in seconds when wait is true).

    Output: RebootResult with ready, waited_seconds and a message.

    Errors: DeviceNotFound for an unknown device_id; DeviceNotReady when the
    device cannot currently be restarted this way; ActionFailed when the
    restart request cannot be delivered.
    """

    with environment_errors():
        return environment().reboot_device(
            request.device_id, request.wait, request.timeout_s
        )


@model_tool(mcp)
def connect_device(request: ConnectDeviceRequest) -> Connection:
    """Physically attach an external device to a host device.

    Description: Changes the physical connection of an external device (for
    example USB storage or a media player) to the named host, optionally on
    a named port. Changing physical connections is environment-dependent:
    an environment without switching returns an unsupported error, meaning
    the action is unavailable there rather than failed.

    Input: device_id of the external device, host_id (optional; default: the
    head unit), port (optional; default: environment-selected).

    Output: The resulting Connection (host, port, status) when supported.

    Errors: DeviceNotFound for an unknown external device or host (the error
    lists the known ids); UnsupportedCapability when the connected
    environment cannot change physical connections.
    """

    with environment_errors():
        return environment().connect_device(
            request.device_id, request.host_id, request.port
        )


@model_tool(mcp)
def disconnect_device(request: DisconnectDeviceRequest) -> Connection:
    """Physically detach an external device from its host device.

    Description: Changes the physical connection of an external device (for
    example USB storage or a media player) to disconnected. Changing
    physical connections is environment-dependent: an environment without
    switching returns an unsupported error, meaning the action is
    unavailable there rather than failed.

    Input: device_id of the external device.

    Output: The resulting Connection when supported.

    Errors: DeviceNotFound for an unknown external device; InvalidRequest
    when the device is not connected to any host; UnsupportedCapability when
    the connected environment cannot change physical connections.
    """

    with environment_errors():
        return environment().disconnect_device(request.device_id)
