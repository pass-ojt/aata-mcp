"""Environment-independent domain models.

These models are the vocabulary of the contract. They are also the structured
tool results returned to the agent, so every field has an agent-facing
description and every value is validated: an adapter cannot hand the agent a
screen with a negative size, a signal with an invented access mode, or a
capture with unknown dimensions.

Two honesty rules shape the optional fields:

* ``group`` / ``value_type`` / area ranges are ``None`` when the environment
  does not report them. Adapters must not guess them.
* Vehicle ``config_values`` are the raw integers the vehicle declares for a
  signal. Their meaning is signal-specific (enum candidates for some
  signals, encoded area/range data for others), so they are never renamed
  into a claim the vehicle did not make.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# A value carried by a vehicle signal.
type Scalar = bool | int | float | str

# Ids are assigned by the environment (see contract.environment). They must
# survive being copied through tool calls, so whitespace and emptiness are
# rejected at the boundary instead of inside an adapter.
type StableId = Annotated[str, Field(min_length=1, pattern=r"^\S+$")]


class _ContractModel(BaseModel):
    """Base for contract models: strict, immutable value objects."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class DeviceKind(StrEnum):
    """Kind of device in the testing environment."""

    HEAD_UNIT = "head_unit"
    SMARTPHONE = "smartphone"
    USB_STORAGE = "usb_storage"
    MEDIA_PLAYER = "media_player"
    UNKNOWN = "unknown"


class Capability(StrEnum):
    """An interaction a device can support."""

    SCREEN = "screen"
    TOUCH = "touch"
    TEXT_INPUT = "text_input"
    PHYSICAL_CONTROLS = "physical_controls"
    ROTARY_CONTROL = "rotary_control"
    SCREEN_RECORDING = "screen_recording"
    CONNECTION = "connection"


class DeviceStatus(StrEnum):
    """Current state of a device."""

    READY = "ready"
    BOOTING = "booting"
    OFFLINE = "offline"
    UNAUTHORIZED = "unauthorized"
    DISCONNECTED = "disconnected"


class ControlKind(StrEnum):
    """Type of physical control."""

    BUTTON = "button"
    ROTARY = "rotary"


class ConnectionStatus(StrEnum):
    """State of a physical link between two devices."""

    CONNECTED = "connected"
    DISCONNECTED = "disconnected"


class ScrollDirection(StrEnum):
    """Direction the finger travels across the screen."""

    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"


class RotateDirection(StrEnum):
    """Direction the rotary controller turns."""

    NEXT = "next"
    PREVIOUS = "previous"


class VehicleAccess(StrEnum):
    """Access mode of a vehicle signal, as declared by the vehicle."""

    READ = "read"
    WRITE = "write"
    READ_WRITE = "read_write"
    UNKNOWN = "unknown"


class VehicleChangeMode(StrEnum):
    """How changes of a vehicle signal are reported."""

    STATIC = "static"
    ON_CHANGE = "on_change"
    CONTINUOUS = "continuous"
    UNKNOWN = "unknown"


class VehicleAccessMode(StrEnum):
    """How far vehicle signals can be used in this environment.

    ``LIST_ONLY`` means the catalogue can be discovered but values cannot be
    read or written through this environment. ``UNAVAILABLE`` means there is
    no vehicle channel at all, usually because no ready head unit is present.
    """

    READ_WRITE = "read_write"
    LIST_ONLY = "list_only"
    UNAVAILABLE = "unavailable"


class Screen(_ContractModel):
    """One display of a device, as currently usable.

    Only screens an adapter probed on the device appear here. Width/height
    are the display's pixel size in its current orientation.
    """

    id: StableId = Field(
        description="Screen id used by every screen tool, for example 'main'."
    )
    label: str = Field(min_length=1, description="Human-readable screen name.")
    width: int = Field(ge=1, description="Screen width in pixels.")
    height: int = Field(ge=1, description="Screen height in pixels.")
    rotation_degrees: Literal[0, 90, 180, 270] = Field(
        default=0, description="Screen rotation in degrees (0, 90, 180 or 270)."
    )
    primary: bool = Field(
        default=False, description="True for the device's default screen."
    )


class Control(_ContractModel):
    """A physical control available on a device."""

    id: StableId = Field(
        description=(
            "Control id to pass to press_control or rotate_control, "
            "for example 'volume_up' or 'rotary'."
        )
    )
    label: str = Field(min_length=1, description="Human-readable control name.")
    kind: ControlKind = Field(description="Whether the control is pressed or rotated.")


class Connection(_ContractModel):
    """A physical link of an external device."""

    host_id: StableId = Field(
        description="Id of the device the external device is attached to."
    )
    port: str | None = Field(default=None, description="Physical port, when known.")
    status: ConnectionStatus = Field(description="Current link state.")


class Device(_ContractModel):
    """A device actually probed in the testing environment.

    Devices that are merely configured, expected or remembered from an
    earlier run are absent: a device in this list was found in the
    environment at probe time.
    """

    id: StableId = Field(description="Stable device id used by every device tool.")
    kind: DeviceKind = Field(description="Device kind.")
    label: str = Field(min_length=1, description="Human-readable device name.")
    status: DeviceStatus = Field(description="Current device state.")
    capabilities: list[Capability] = Field(
        description="Interactions this device supports once ready."
    )
    screens: list[Screen] = Field(
        default_factory=list, description="Screens in viewing order."
    )
    controls: list[Control] = Field(
        default_factory=list, description="Physical controls available on the device."
    )
    connections: list[Connection] = Field(
        default_factory=list,
        description="Physical links of an external device to a host device.",
    )

    @field_validator("capabilities", mode="after")
    @classmethod
    def _dedupe_capabilities(cls, value: list[Capability]) -> list[Capability]:
        return list(dict.fromkeys(value))


class VehicleStatus(_ContractModel):
    """Availability of the vehicle signal channel in this environment."""

    mode: VehicleAccessMode = Field(
        description=(
            "read_write: signals can be listed, read and written. "
            "list_only: only the catalogue can be listed. "
            "unavailable: no vehicle channel (no ready head unit)."
        )
    )
    description: str = Field(
        min_length=1, description="Short explanation of vehicle access."
    )


class EnvironmentStatus(_ContractModel):
    """Overview of the whole testing environment."""

    devices: list[Device] = Field(
        description="Devices present in the testing environment."
    )
    vehicle: VehicleStatus = Field(description="Vehicle signal access.")
    summary: str = Field(
        min_length=1, description="One-paragraph overview of the environment."
    )


class ScreenCapture(_ContractModel):
    """A saved screenshot of one screen."""

    device_id: StableId = Field(description="Device that was captured.")
    screen_id: StableId = Field(description="Screen that was captured.")
    width: int = Field(ge=1, description="Image width in pixels.")
    height: int = Field(ge=1, description="Image height in pixels.")
    path: str = Field(
        min_length=1, description="Path of the saved PNG in the artifact directory."
    )


class TextBlock(_ContractModel):
    """One run of visible text and the screen region it occupies."""

    text: str = Field(min_length=1, description="Visible text or accessibility label.")
    x: int = Field(description="Left edge of the text region in pixels.")
    y: int = Field(description="Top edge of the text region in pixels.")
    width: int = Field(ge=1, description="Width of the text region in pixels.")
    height: int = Field(ge=1, description="Height of the text region in pixels.")


class ScreenText(_ContractModel):
    """Visible text read from one screen."""

    device_id: StableId = Field(description="Device that was read.")
    screen_id: StableId = Field(description="Screen that was read.")
    width: int = Field(ge=1, description="Screen width in pixels.")
    height: int = Field(ge=1, description="Screen height in pixels.")
    blocks: list[TextBlock] = Field(
        description="Visible text blocks in the order the device reported them."
    )


class ScreenRecording(_ContractModel):
    """A saved screen recording."""

    device_id: StableId = Field(description="Device that was recorded.")
    screen_id: StableId = Field(description="Screen that was recorded.")
    duration_s: int = Field(ge=1, description="Requested recording length in seconds.")
    size_bytes: int = Field(ge=1, description="Size of the saved recording.")
    path: str = Field(
        min_length=1, description="Path of the saved file in the artifact directory."
    )


class RebootResult(_ContractModel):
    """Result of restarting a device."""

    device_id: StableId = Field(description="Device that was restarted.")
    ready: bool = Field(description="True when the device finished booting.")
    waited_seconds: float | None = Field(
        default=None,
        ge=0,
        description="Time spent waiting for boot, when waiting was requested.",
    )
    message: str = Field(min_length=1, description="Short human-readable result.")


class VehicleArea(_ContractModel):
    """One area (zone) a vehicle signal supports.

    ``name`` is the vehicle-reported name when the environment provides one
    (``GLOBAL`` for area 0); when only the numeric id is known, the name
    takes the ``AREA_<id>`` form. ``min_value`` /
    ``max_value`` are the declared range for this area when reported.
    """

    id: int = Field(ge=0, description="Numeric area id to pass to the vehicle tools.")
    name: str = Field(min_length=1, description="Area name, for example 'GLOBAL'.")
    access: VehicleAccess = Field(description="Access mode for this area.")
    min_value: float | None = Field(
        default=None, description="Declared minimum value for this area, when known."
    )
    max_value: float | None = Field(
        default=None, description="Declared maximum value for this area, when known."
    )


class VehicleSignal(_ContractModel):
    """One signal exposed by the vehicle.

    ``name`` is the vehicle-reported name; signals the vehicle leaves
    unnamed keep their hex id as the name (for example '0x11410a20') and can
    still be addressed by that id. ``group`` and ``value_type`` are ``None``
    when the environment does not report them.
    """

    name: str = Field(
        min_length=1, description="Signal name, for example 'HVAC_TEMPERATURE_SET'."
    )
    id: int = Field(ge=0, description="Numeric signal id.")
    group: str | None = Field(
        default=None, description="Signal group, when the vehicle reports one."
    )
    value_type: str | None = Field(
        default=None,
        description="Value type, when the vehicle reports one, for example 'FLOAT'.",
    )
    access: VehicleAccess = Field(description="Access mode, for example 'read_write'.")
    change_mode: VehicleChangeMode = Field(
        description="How changes are reported, for example 'on_change'."
    )
    areas: list[VehicleArea] = Field(
        default_factory=list, description="Areas the signal supports."
    )
    config_values: list[int] = Field(
        default_factory=list,
        description=(
            "Raw integer config values declared by the vehicle for this "
            "signal. Meaning is signal-specific (allowed enum values for "
            "some signals, encoded ranges for others); treat as data, not "
            "as a guaranteed list of legal values."
        ),
    )


class VehicleSignalList(_ContractModel):
    """Result of listing vehicle signals."""

    signals: list[VehicleSignal] = Field(description="Matching signals.")
    total: int = Field(
        ge=0, description="Number of signals that matched before the limit."
    )
    truncated: bool = Field(description="True when the limit cut the result short.")


class VehicleSignalValue(_ContractModel):
    """One value read from one area of a vehicle signal."""

    name: str = Field(min_length=1, description="Signal name.")
    id: int = Field(ge=0, description="Numeric signal id.")
    area: int = Field(ge=0, description="Area id the value belongs to.")
    area_name: str = Field(min_length=1, description="Area name the value belongs to.")
    status: str = Field(
        min_length=1, description="Signal status, for example 'AVAILABLE'."
    )
    value: Scalar = Field(description="Parsed value.")
    unit: str | None = Field(
        default=None,
        description="Unit carried by the value, when the vehicle reports one.",
    )


class VehicleSignalValues(_ContractModel):
    """Values read from one vehicle signal."""

    name: str = Field(min_length=1, description="Signal that was read.")
    values: list[VehicleSignalValue] = Field(
        min_length=1, description="One value per returned area."
    )


@dataclass(frozen=True, slots=True)
class ScreenRef:
    """Internal reference to a screen, resolved by the adapter.

    ``None`` means "the environment default": the head unit and its primary
    screen. The agent-facing tools expose this as optional ``device_id`` and
    ``screen_id`` fields.
    """

    device_id: str | None = None
    screen_id: str | None = None

    def __post_init__(self) -> None:
        for value in (self.device_id, self.screen_id):
            if value is not None and (not value or value != value.strip()):
                raise ValueError(
                    f"Invalid id {value!r}: ids are non-empty, trimmed text."
                )


@dataclass(frozen=True, slots=True)
class ResolvedScreen:
    """A screen after the adapter resolved the environment defaults."""

    device_id: str
    screen_id: str

    def __post_init__(self) -> None:
        if not self.device_id or not self.screen_id:
            raise ValueError("ResolvedScreen requires a device id and a screen id.")
