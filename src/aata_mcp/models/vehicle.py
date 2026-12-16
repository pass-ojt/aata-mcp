"""Inputs and outputs for vehicle signal tools."""

from __future__ import annotations

from pydantic import BaseModel, Field

from aata_mcp.contract.models import Scalar


class ListVehicleSignalsRequest(BaseModel):
    """Filter the vehicle signal catalogue."""

    name_contains: str | None = Field(
        default=None,
        description=(
            "Case-insensitive substring filter on the signal name, "
            "for example 'HVAC', 'DOOR' or 'SPEED'."
        ),
    )
    writable_only: bool = Field(
        default=False,
        description="Only return signals that can be changed with set_vehicle_signal.",
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=1_000,
        description="Maximum number of signals to return.",
    )


class ReadVehicleSignalRequest(BaseModel):
    """Read one vehicle signal."""

    signal: str = Field(
        min_length=1,
        description=(
            "Signal name from list_vehicle_signals, for example "
            "'HVAC_TEMPERATURE_SET', or its numeric id."
        ),
    )
    area: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Area id to read. When omitted, every area the signal supports is read."
        ),
    )


class SetVehicleSignalRequest(BaseModel):
    """Persist a new value for one vehicle signal."""

    signal: str = Field(
        min_length=1,
        description="Signal name from list_vehicle_signals or its numeric id.",
    )
    area: int = Field(
        default=0,
        ge=0,
        description="Area id to write; 0 denotes a global signal.",
    )
    value: Scalar = Field(
        description=(
            "New value, of the kind the signal declares: boolean for "
            "switches, number for numeric signals, string for textual ones."
        )
    )


class EmitVehicleSignalRequest(BaseModel):
    """Fire a transient vehicle event."""

    signal: str = Field(
        min_length=1,
        description="Signal name from list_vehicle_signals or its numeric id.",
    )
    area: int = Field(
        default=0,
        ge=0,
        description="Area id for the event; 0 denotes a global signal.",
    )
    value: Scalar = Field(
        description=(
            "Value carried by the event, representing a sensor reading or a "
            "state change at one moment; the stored signal value is unchanged."
        )
    )


class SignalOutcome(BaseModel):
    """Result of emitting a vehicle event."""

    signal: str = Field(description="Signal that was emitted.")
    area: int = Field(description="Area the event was emitted for.")
    value: Scalar = Field(description="Value carried by the event.")
    message: str = Field(description="Short human-readable result.")
