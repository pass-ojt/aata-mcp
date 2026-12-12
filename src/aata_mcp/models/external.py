"""Models for external devices, currently the smartphone."""

from enum import StrEnum

from pydantic import BaseModel, Field

from aata_mcp.models.common import ActionResult, DeviceRequest


class SmartphoneStatus(BaseModel):
    """State of the simulated smartphone."""

    device_id: str = Field(description="ADB serial of the device.")
    model: str | None = Field(default=None, description="Android model name.")
    android_release: str | None = Field(default=None, description="Android release.")
    sdk: int | None = Field(default=None, description="Android SDK level.")
    battery_level: int | None = Field(
        default=None, description="Battery level percentage."
    )
    battery_status: str | None = Field(default=None, description="Battery status name.")
    charging: bool = Field(
        default=False, description="True when an external power source is connected."
    )
    screen_on: bool = Field(default=False, description="True when the phone is awake.")
    screen_width: int | None = Field(
        default=None, description="Physical screen width in pixels."
    )
    screen_height: int | None = Field(
        default=None, description="Physical screen height in pixels."
    )
    keyguard_showing: bool | None = Field(
        default=None,
        description="True when the lock screen is showing, when it can be determined.",
    )
    bluetooth_enabled: bool = Field(
        default=False, description="True when Bluetooth is enabled."
    )
    foreground_package: str | None = Field(
        default=None, description="Foreground package."
    )
    foreground_activity: str | None = Field(
        default=None, description="Foreground activity."
    )


class OpenSmartphoneAppRequest(DeviceRequest):
    """Launch an application on the smartphone."""

    package: str = Field(min_length=1, description="Application package name.")
    activity: str | None = Field(
        default=None,
        description=(
            "Optional activity class or package/activity component. Omit it to "
            "resolve the package's launcher activity automatically."
        ),
    )


class SmartphoneKeyRequest(DeviceRequest):
    """Press one Android key on the smartphone."""

    key: str = Field(
        min_length=1,
        description="Key code name such as 'HOME' or 'ENTER', or a numeric key code.",
    )
    long_press: bool = Field(
        default=False, description="Hold the key instead of a normal press."
    )


class SendSmartphoneNotificationRequest(DeviceRequest):
    """Post a notification on the smartphone."""

    title: str = Field(min_length=1, description="Notification title.")
    text: str = Field(min_length=1, description="Notification body text.")
    tag: str = Field(
        default="aata-test",
        min_length=1,
        description="Notification tag used to group or replace notifications.",
    )


class EnterSmartphoneTextRequest(DeviceRequest):
    """Type text into the focused smartphone input field."""

    text: str = Field(
        min_length=1, description="Text to type. Newlines are not supported."
    )


class SmartphoneTapRequest(DeviceRequest):
    """Tap one point on the smartphone screen."""

    x: int = Field(ge=0, description="X coordinate in pixels.")
    y: int = Field(ge=0, description="Y coordinate in pixels.")


class SmartphoneLongPressRequest(SmartphoneTapRequest):
    """Press and hold one point on the smartphone screen."""

    duration_ms: int = Field(
        default=800,
        ge=100,
        le=10_000,
        description="How long to hold the touch, in milliseconds.",
    )


class UnlockSmartphoneRequest(DeviceRequest):
    """Wake the smartphone and dismiss the lock screen."""

    swipe_up: bool = Field(
        default=True,
        description="Swipe up after dismissing the keyguard, for lock screens that need it.",
    )


class SmartphoneSettingsPage(StrEnum):
    """Settings screens that can be opened directly."""

    HOME = "home"
    NETWORK = "network"
    BLUETOOTH = "bluetooth"
    WIFI = "wifi"
    DISPLAY = "display"
    SOUND = "sound"
    BATTERY = "battery"
    APPS = "apps"
    STORAGE = "storage"
    LOCATION = "location"
    DEVELOPER = "developer"


class OpenSmartphoneSettingsRequest(DeviceRequest):
    """Open one settings screen on the smartphone."""

    page: SmartphoneSettingsPage = Field(
        default=SmartphoneSettingsPage.HOME,
        description="Settings screen to open.",
    )


class SetSmartphoneBluetoothRequest(DeviceRequest):
    """Turn the smartphone's Bluetooth adapter on or off."""

    enabled: bool = Field(description="True to enable Bluetooth, false to disable it.")


class SmartphoneActionResult(ActionResult):
    """Result of an action performed on the smartphone."""


class OpenSmartphoneSettingsResult(SmartphoneActionResult):
    """Result of opening a smartphone settings screen."""

    page: SmartphoneSettingsPage = Field(description="Settings screen that was opened.")


class UnlockSmartphoneResult(SmartphoneActionResult):
    """Result of waking and unlocking the smartphone."""

    screen_on: bool = Field(description="True when the screen is awake afterwards.")
    keyguard_showing: bool | None = Field(
        default=None, description="Lock screen state afterwards, when detectable."
    )


class SetSmartphoneBluetoothResult(SmartphoneActionResult):
    """Result of changing the smartphone's Bluetooth state."""

    enabled: bool = Field(description="Bluetooth state read back after the change.")
