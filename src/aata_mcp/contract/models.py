"""Environment-independent domain models.

These models are the vocabulary of the contract. They are also the structured
tool results returned to the agent, so every field has an agent-facing
description.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, Field

# A value carried by a vehicle signal.
type Scalar = bool | int | float | str


class DeviceKind(StrEnum):
    """Kind of device on the testing bench."""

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


class Screen(BaseModel):
    """One display of a device."""

    id: str = Field(
        description="Screen id used by every screen tool, for example 'main'."
    )
    label: str = Field(description="Human-readable screen name.")
    width: int = Field(description="Screen width in pixels.")
    height: int = Field(description="Screen height in pixels.")
    rotation: int = Field(default=0, description="Screen rotation in degrees.")
    primary: bool = Field(
        default=False, description="True for the device's default screen."
    )


class Control(BaseModel):
    """A physical control available on a device."""

    id: str = Field(
        description=(
            "Control id to pass to press_control or rotate_control, "
            "for example 'volume_up' or 'rotary'."
        )
    )
    label: str = Field(description="Human-readable control name.")
    kind: ControlKind = Field(description="Whether the control is pressed or rotated.")


class Connection(BaseModel):
    """A physical link of an external device."""

    host_id: str = Field(
        description="Id of the device the external device is attached to."
    )
    port: str | None = Field(default=None, description="Physical port, when known.")
    status: ConnectionStatus = Field(description="Current link state.")


class Device(BaseModel):
    """A device present on the testing bench."""

    id: str = Field(description="Stable device id used by every device tool.")
    kind: DeviceKind = Field(description="Device kind.")
    label: str = Field(description="Human-readable device name.")
    status: DeviceStatus = Field(description="Current device state.")
    capabilities: list[Capability] = Field(
        description="Interactions this device supports."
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


class VehicleStatus(BaseModel):
    """Availability of the vehicle signal channel."""

    available: bool = Field(
        description="True when vehicle signals can be read and written."
    )
    description: str = Field(description="Short explanation of vehicle access.")


class EnvironmentStatus(BaseModel):
    """Overview of the whole testing bench."""

    devices: list[Device] = Field(description="Devices present on the bench.")
    vehicle: VehicleStatus = Field(description="Vehicle signal access.")
    summary: str = Field(description="One-paragraph overview of the bench.")


class ScreenCapture(BaseModel):
    """A saved screenshot of one screen."""

    device_id: str = Field(description="Device that was captured.")
    screen_id: str = Field(description="Screen that was captured.")
    width: int = Field(description="Image width in pixels.")
    height: int = Field(description="Image height in pixels.")
    path: str = Field(description="Path of the saved PNG in the artifact directory.")


class TextBlock(BaseModel):
    """One run of visible text and the screen region it occupies."""

    text: str = Field(description="Visible text or accessibility label.")
    x: int = Field(description="Left edge of the text region in pixels.")
    y: int = Field(description="Top edge of the text region in pixels.")
    width: int = Field(description="Width of the text region in pixels.")
    height: int = Field(description="Height of the text region in pixels.")


class ScreenText(BaseModel):
    """Visible text read from one screen."""

    device_id: str = Field(description="Device that was read.")
    screen_id: str = Field(description="Screen that was read.")
    width: int = Field(description="Screen width in pixels.")
    height: int = Field(description="Screen height in pixels.")
    blocks: list[TextBlock] = Field(
        description="Visible text blocks in the order the device reported them."
    )


class ScreenRecording(BaseModel):
    """A saved screen recording."""

    device_id: str = Field(description="Device that was recorded.")
    screen_id: str = Field(description="Screen that was recorded.")
    duration_s: int = Field(description="Requested recording length in seconds.")
    size_bytes: int = Field(description="Size of the saved recording.")
    path: str = Field(description="Path of the saved file in the artifact directory.")


class RebootResult(BaseModel):
    """Result of restarting a device."""

    device_id: str = Field(description="Device that was restarted.")
    ready: bool = Field(description="True when the device finished booting.")
    waited_seconds: float | None = Field(
        default=None,
        description="Time spent waiting for boot, when waiting was requested.",
    )
    message: str = Field(description="Short human-readable result.")


class VehicleArea(BaseModel):
    """One area (zone) a vehicle signal supports."""

    id: int = Field(description="Numeric area id to pass to the vehicle tools.")
    name: str = Field(description="Area name, for example 'ROW_1_LEFT'.")
    access: str = Field(description="Access mode, for example 'READ' or 'READ_WRITE'.")


class VehicleSignal(BaseModel):
    """One signal exposed by the vehicle."""

    name: str = Field(description="Signal name, for example 'HVAC_TEMPERATURE_SET'.")
    id: int = Field(description="Numeric signal id.")
    group: str = Field(description="Signal group, for example 'HVAC'.")
    value_type: str = Field(description="Value type, for example 'FLOAT' or 'BOOLEAN'.")
    access: str = Field(description="Access mode, for example 'READ' or 'READ_WRITE'.")
    change_mode: str = Field(
        description="How changes are reported, for example 'ON_CHANGE' or 'CONTINUOUS'."
    )
    areas: list[VehicleArea] = Field(
        default_factory=list, description="Areas the signal supports."
    )
    allowed_values: list[int] = Field(
        default_factory=list,
        description="Numeric values declared by the vehicle, for enum-like signals.",
    )


class VehicleSignalList(BaseModel):
    """Result of listing vehicle signals."""

    signals: list[VehicleSignal] = Field(description="Matching signals.")
    total: int = Field(description="Number of signals that matched before the limit.")
    truncated: bool = Field(description="True when the limit cut the result short.")


class VehicleSignalValue(BaseModel):
    """One value read from one area of a vehicle signal."""

    name: str = Field(description="Signal name.")
    id: int = Field(description="Numeric signal id.")
    area: int = Field(description="Area id the value belongs to.")
    area_name: str = Field(description="Area name the value belongs to.")
    status: str = Field(description="Signal status, for example 'AVAILABLE'.")
    value: Scalar = Field(description="Parsed value.")
    unit: str | None = Field(
        default=None,
        description="Unit carried by the value, when the vehicle reports one.",
    )


class VehicleSignalValues(BaseModel):
    """Values read from one vehicle signal."""

    name: str = Field(description="Signal that was read.")
    values: list[VehicleSignalValue] = Field(description="One value per returned area.")


@dataclass(frozen=True, slots=True)
class ScreenRef:
    """Internal reference to a screen, resolved by the adapter.

    ``None`` means "the environment default": the head unit and its primary
    screen. The agent-facing tools expose this as optional ``device_id`` and
    ``screen_id`` fields.
    """

    device_id: str | None = None
    screen_id: str | None = None


@dataclass(frozen=True, slots=True)
class ResolvedScreen:
    """A screen after the adapter resolved the environment defaults."""

    device_id: str
    screen_id: str
