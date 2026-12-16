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
    """Discover the vehicle signals that the HMI can control or react to.

    Purpose: Find the signal names, types, areas and allowed values needed by
    the other vehicle tools.

    When to use: Before reading or writing a signal whose name or area is not
    already known. Filter with name_contains when the catalogue is large.

    Input: optional name filter, optional writable-only filter and a result
    limit.

    Behavior: Read-only. The catalogue comes from the vehicle at runtime; no
    signal names are hardcoded.

    Output: Matching signals with their areas and declared numeric values. The
    total and truncated fields show whether the limit cut the result.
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

    Purpose: Establish a precondition or verify a postcondition against what
    the car actually reports.

    When to use: Before a scenario that depends on the car state, and after an
    HMI action that should change a signal. Use list_vehicle_signals first when
    the name or area is unknown.

    Input: the signal name or numeric id, and an optional area id. Omit area to
    read every supported area.

    Behavior: Read-only. The value is parsed into a boolean, number or string,
    with its unit when the vehicle reports one.

    Output: One value per returned area, with the signal status.
    """

    with environment_errors():
        return environment().read_vehicle_signal(request.signal, request.area)


@model_tool(mcp)
def set_vehicle_signal(request: SetVehicleSignalRequest) -> VehicleSignalValue:
    """Change a vehicle signal to a new persistent value.

    Purpose: Set up a precondition such as gear position, cabin temperature or
    an initial speed.

    When to use: Before a scenario that depends on a specific car state. Use
    emit_vehicle_signal instead when the scenario tests a one-shot change
    rather than a new steady state.

    Input: the signal name or id, the area id (0 for global signals) and the
    new value.

    Behavior: Writes the value through the vehicle bus and reads it back. Only
    writable signals accept a change. The read-back value is what the HMI sees
    and what a postcondition should assert.

    Output: The applied value for the area that was written.
    """

    with environment_errors():
        return environment().set_vehicle_signal(
            request.signal, request.area, request.value
        )


@model_tool(mcp)
def emit_vehicle_signal(request: EmitVehicleSignalRequest) -> SignalOutcome:
    """Fire a transient vehicle event for one signal.

    Purpose: Exercise how the HMI reacts to a changing car signal without
    changing the stored value first.

    When to use: Scenarios about warnings, indicators or live values such as
    speed, gear or parking brake. Observe the screen after emitting.

    Input: the signal name or id, the area id (0 for global signals) and the
    event value.

    Behavior: Sends one event through the vehicle bus. The event is transient;
    it is not a persistent state change. Observe the HMI afterwards because a
    successful emit only means the event was delivered.

    Output: The emitted signal, area and value.
    """

    with environment_errors():
        environment().emit_vehicle_signal(request.signal, request.area, request.value)
    return SignalOutcome(
        signal=request.signal,
        area=request.area,
        value=request.value,
        message=(f"Emitted {request.signal}={request.value} for area {request.area}."),
    )
