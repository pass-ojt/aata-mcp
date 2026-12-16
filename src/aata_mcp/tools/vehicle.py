"""Tools for reading and driving the vehicle signal bus."""

from __future__ import annotations

from aata_mcp.contract.models import (
    VehicleSignalList,
    VehicleSignalValue,
    VehicleSignalValues,
)
from aata_mcp.models.vehicle import (
    EmitVehicleSignalRequest,
    ListVehicleSignalsRequest,
    ReadVehicleSignalRequest,
    SetVehicleSignalRequest,
    SignalOutcome,
)
from aata_mcp.server import mcp
from aata_mcp.tools.common import environment, environment_errors
from aata_mcp.tools.registry import model_tool


@model_tool(mcp)
def list_vehicle_signals(
    request: ListVehicleSignalsRequest,
) -> VehicleSignalList:
    """List the vehicle signals reported by the connected environment.

    Description: Returns the signal catalogue reported by the vehicle at
    runtime: name, numeric id, access mode, change mode, supported areas
    (with declared ranges when reported) and raw config values, whose
    meaning is signal-specific. name_contains filters by case-insensitive
    substring on the name; writable_only restricts the result to signals
    with write access. limit caps the returned list, with total and
    truncated reporting the full match count. Read-only. Availability
    follows the vehicle access mode reported by inspect_environment:
    listing is available in both read_write and list_only modes.

    Input: name_contains (optional), writable_only (optional), limit.

    Output: VehicleSignalList with signals, total and truncated.

    Errors: DeviceNotFound when no ready head unit provides vehicle access;
    ActionFailed when the vehicle reports no catalogue.
    """

    with environment_errors():
        return environment().list_vehicle_signals(
            request.name_contains, request.writable_only, request.limit
        )


@model_tool(mcp)
def read_vehicle_signal(
    request: ReadVehicleSignalRequest,
) -> VehicleSignalValues:
    """Read the current value of one vehicle signal.

    Description: Returns the value the vehicle currently reports for one
    signal: a single area when area is given, otherwise every supported
    area. Values are parsed into boolean, number or string, with a unit
    when the vehicle reports one, plus the signal status per area.
    Read-only. Reading requires the environment's read_write vehicle access
    mode (see inspect_environment).

    Input: signal name or numeric id, area (optional; default: all areas).

    Output: VehicleSignalValues with one value per returned area.

    Errors: UnsupportedCapability when the environment's vehicle access is
    list-only or unavailable; InvalidRequest for a malformed signal name or
    a negative area; DeviceNotFound when no ready head unit provides
    vehicle access; ActionFailed when the vehicle reports no value for the
    signal and area.
    """

    with environment_errors():
        return environment().read_vehicle_signal(request.signal, request.area)


@model_tool(mcp)
def set_vehicle_signal(request: SetVehicleSignalRequest) -> VehicleSignalValue:
    """Change a vehicle signal to a new persistent value.

    Description: Writes a new stored value for one area of a signal (area 0
    for global signals) and reads it back, returning the applied value. Only
    signals with write access accept a change; the value kind (boolean,
    number or string) and accepted range are those the signal declares in
    list_vehicle_signals. The stored value persists until changed again,
    unlike emit_vehicle_signal's transient event. Writing requires the
    environment's read_write vehicle access mode.

    Input: signal name or numeric id, area id, value.

    Output: VehicleSignalValue for the written area, as read back.

    Errors: UnsupportedCapability when vehicle writing is unavailable in
    the connected environment; InvalidRequest for a malformed signal name,
    a negative area or a value of the wrong kind; DeviceNotFound when no
    ready head unit provides vehicle access; ActionFailed when the vehicle
    refuses the value (read-only signal or out of range) or the read-back
    does not return the area.
    """

    with environment_errors():
        return environment().set_vehicle_signal(
            request.signal, request.area, request.value
        )


@model_tool(mcp)
def emit_vehicle_signal(request: EmitVehicleSignalRequest) -> SignalOutcome:
    """Fire a transient vehicle event for one signal.

    Description: Delivers one event carrying a value for one area of a
    signal (area 0 for global signals) without changing the signal's stored
    value: a subsequent read returns the stored value, not the emitted one.
    Suitable for live inputs such as speed, gear or indicators, whose
    effect is in the reaction they provoke rather than in stored state. The
    result reports the delivered event only. Requires the environment's
    read_write vehicle access mode.

    Input: signal name or numeric id, area id, event value.

    Output: SignalOutcome with the emitted signal, area, value and message.

    Errors: UnsupportedCapability when vehicle events are unavailable in
    the connected environment; InvalidRequest for a malformed signal name,
    a negative area or a value of the wrong kind; DeviceNotFound when no
    ready head unit provides vehicle access; ActionFailed when the event
    cannot be delivered.
    """

    with environment_errors():
        environment().emit_vehicle_signal(request.signal, request.area, request.value)
    return SignalOutcome(
        signal=request.signal,
        area=request.area,
        value=request.value,
        message=(f"Emitted {request.signal}={request.value} for area {request.area}."),
    )
