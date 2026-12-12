"""Models shared by all agent-facing tools."""

from enum import StrEnum

from pydantic import BaseModel, Field


class DeviceRole(StrEnum):
    """Role a connected ADB device plays in the testing environment."""

    HMI = "hmi"
    SMARTPHONE = "smartphone"
    ANY = "any"


class DeviceRequest(BaseModel):
    """Base request for tools that operate on one device."""

    device_id: str | None = Field(
        default=None,
        description=(
            "ADB serial of the target device (for example 'emulator-5554'). "
            "Omit it when exactly one connected device matches the tool's role; "
            "the server then selects that device automatically. "
            "Use env_list_devices to discover serials."
        ),
    )


class DeviceInfo(BaseModel):
    """A device attached to the local ADB server."""

    serial: str = Field(description="ADB serial, used as the -s argument.")
    state: str = Field(
        description="ADB state: 'device', 'offline', 'unauthorized', ..."
    )
    role: DeviceRole = Field(
        description="Classified role: 'hmi' for automotive builds, 'smartphone' otherwise."
    )
    is_automotive: bool = Field(
        description="True when the build declares the automotive characteristic."
    )
    product: str | None = Field(default=None, description="Android product name.")
    model: str | None = Field(default=None, description="Android model name.")
    device: str | None = Field(default=None, description="Android device codename.")
    transport_id: str | None = Field(default=None, description="ADB transport id.")
    android_release: str | None = Field(
        default=None, description="Android release, for example '15'."
    )
    sdk: int | None = Field(default=None, description="Android SDK level.")
    characteristics: list[str] = Field(
        default_factory=list,
        description="Values from ro.build.characteristics.",
    )
    description: str = Field(description="Short human-readable device description.")


class DeviceListResult(BaseModel):
    """Result of listing ADB devices."""

    devices: list[DeviceInfo] = Field(
        description="Connected devices, including offline ones."
    )
    count: int = Field(description="Number of devices in the result.")


class ActionResult(BaseModel):
    """Generic result for an action performed on a device."""

    success: bool = Field(
        description="True when the action completed without an error."
    )
    action: str = Field(description="Action that was performed.")
    device_id: str = Field(description="ADB serial of the device that was used.")
    message: str = Field(description="Short human-readable result.")


class ScreenBounds(BaseModel):
    """Pixel bounds of a UI element."""

    x1: int = Field(description="Left edge in pixels.")
    y1: int = Field(description="Top edge in pixels.")
    x2: int = Field(description="Right edge in pixels.")
    y2: int = Field(description="Bottom edge in pixels.")
    width: int = Field(description="Width in pixels.")
    height: int = Field(description="Height in pixels.")
