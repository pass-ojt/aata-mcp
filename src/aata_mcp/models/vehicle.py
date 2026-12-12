"""Models for vehicle properties and VHAL events."""

from pydantic import BaseModel, Field

from aata_mcp.models.common import ActionResult, DeviceRequest


class VehicleArea(BaseModel):
    """One area (zone) supported by a vehicle property."""

    area_id: int = Field(description="Numeric area id.")
    area_name: str = Field(description="Symbolic area name, for example 'ROW_1_LEFT'.")
    access: str = Field(description="Access mode, for example 'READ' or 'READ_WRITE'.")
    float_min: float | None = Field(default=None, description="Minimum float value.")
    float_max: float | None = Field(default=None, description="Maximum float value.")
    int_min: int | None = Field(default=None, description="Minimum int value.")
    int_max: int | None = Field(default=None, description="Maximum int value.")
    int64_min: int | None = Field(default=None, description="Minimum int64 value.")
    int64_max: int | None = Field(default=None, description="Maximum int64 value.")


class VehiclePropertyConfig(BaseModel):
    """CarPropertyConfig for one vehicle property."""

    name: str = Field(
        description="VHAL property name, for example 'HVAC_TEMPERATURE_SET'."
    )
    property_id: int = Field(description="Numeric VHAL property id.")
    group: str = Field(description="Property group, for example 'SYSTEM'.")
    area_type: str = Field(description="Area type, for example 'GLOBAL' or 'SEAT'.")
    value_type: str = Field(description="Value type, for example 'FLOAT' or 'BOOLEAN'.")
    access: str = Field(
        description="Property access, for example 'READ' or 'READ_WRITE'."
    )
    change_mode: str = Field(
        description="Change mode, for example 'ON_CHANGE' or 'CONTINUOUS'."
    )
    config_array: list[int] = Field(
        default_factory=list, description="Raw configArray values."
    )
    min_sample_rate_hz: float | None = Field(
        default=None, description="Minimum sample rate."
    )
    max_sample_rate_hz: float | None = Field(
        default=None, description="Maximum sample rate."
    )
    areas: list[VehicleArea] = Field(
        default_factory=list, description="Supported areas."
    )


class ListVehiclePropertiesRequest(DeviceRequest):
    """Filter the vehicle property catalogue."""

    name_contains: str | None = Field(
        default=None,
        description="Case-insensitive substring filter on the property name.",
    )
    writable_only: bool = Field(
        default=False,
        description="Only return properties whose access includes write access.",
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=1_000,
        description="Maximum number of properties to return.",
    )


class VehiclePropertyListResult(BaseModel):
    """Filtered vehicle property catalogue."""

    device_id: str = Field(description="ADB serial of the device.")
    properties: list[VehiclePropertyConfig] = Field(
        description="Matching property configs."
    )
    count: int = Field(description="Number of properties returned.")
    total: int = Field(
        description="Number of properties that matched before the limit was applied."
    )
    truncated: bool = Field(description="True when the limit cut the result short.")


class GetVehiclePropertyRequest(DeviceRequest):
    """Read one vehicle property."""

    property_name: str = Field(
        description="VHAL property name, for example 'HVAC_TEMPERATURE_SET' or a hex/decimal id."
    )
    area_id: int | None = Field(
        default=None,
        description="Optional area id. Omit to read every supported area.",
    )


class VehiclePropertyValue(BaseModel):
    """One value read from the VHAL."""

    name: str = Field(description="VHAL property name.")
    property_id: int = Field(description="Numeric VHAL property id.")
    area_id: int = Field(description="Numeric area id.")
    area_name: str = Field(description="Symbolic area name.")
    status: str = Field(description="VHAL status, for example 'AVAILABLE'.")
    value: bool | int | float | str = Field(description="Parsed value.")
    unit: str | None = Field(
        default=None, description="Optional unit parsed from the value."
    )
    raw_value: str = Field(description="Value text exactly as reported by car_service.")
    timestamp_ns: int = Field(description="ElapsedRealtimeNanos reported by the VHAL.")


class VehiclePropertyValueResult(BaseModel):
    """Values read for one vehicle property."""

    device_id: str = Field(description="ADB serial of the device.")
    property_name: str = Field(description="Property that was read.")
    values: list[VehiclePropertyValue] = Field(
        description="Values for each returned area."
    )
    count: int = Field(description="Number of values returned.")


class ListVehicleValuesRequest(DeviceRequest):
    """Read and filter a snapshot of all vehicle property values."""

    name_contains: str | None = Field(
        default=None,
        description="Case-insensitive substring filter on the property name.",
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=1_000,
        description="Maximum number of values to return.",
    )


class VehicleValueListResult(BaseModel):
    """Filtered snapshot of vehicle property values."""

    device_id: str = Field(description="ADB serial of the device.")
    values: list[VehiclePropertyValue] = Field(description="Matching values.")
    count: int = Field(description="Number of values returned.")
    total: int = Field(
        description="Number of values that matched before the limit was applied."
    )
    truncated: bool = Field(description="True when the limit cut the result short.")


class SetVehiclePropertyRequest(DeviceRequest):
    """Write one vehicle property through the VHAL."""

    property_name: str = Field(
        description="VHAL property name, for example 'HVAC_TEMPERATURE_SET' or a hex/decimal id."
    )
    area_id: int = Field(
        default=0, ge=0, description="Area id to write. Use 0 for GLOBAL properties."
    )
    value: bool | int | float | str = Field(
        description=(
            "New value. Booleans become true/false, numbers are passed as-is, "
            "and strings may contain a comma-separated list for multi-value properties."
        )
    )


class VehiclePropertyUpdateResult(BaseModel):
    """Result of writing one vehicle property."""

    success: bool = Field(description="True when car_service accepted the write.")
    device_id: str = Field(description="ADB serial of the device.")
    property_name: str = Field(description="Property that was written.")
    area_id: int = Field(description="Area id that was written.")
    requested_value: str = Field(description="Value sent to car_service.")
    applied_value: str | None = Field(
        default=None,
        description="Value read back after the write, formatted for display.",
    )
    message: str = Field(description="Short human-readable result.")


class InjectVehicleEventRequest(DeviceRequest):
    """Inject a synthetic VHAL event without changing the fake property store permanently."""

    property_name: str = Field(
        description="VHAL property name, for example 'PERF_VEHICLE_SPEED' or a hex/decimal id."
    )
    area_id: int = Field(
        default=0,
        ge=0,
        description="Area id for the event. Use 0 for GLOBAL properties.",
    )
    data: str = Field(
        description="Event data, passed to car_service (comma-separated for multiple values)."
    )
    delay_s: float = Field(
        default=0.0,
        ge=0.0,
        description="Optional timestamp offset in seconds.",
    )


class VehicleEventResult(ActionResult):
    """Result of injecting a vehicle event."""
