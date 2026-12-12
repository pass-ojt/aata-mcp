"""Models for interacting with the HMI."""

from enum import StrEnum

from pydantic import BaseModel, Field

from aata_mcp.models.common import ActionResult, DeviceRequest
from aata_mcp.models.ui import ScrollRequest, SwipeRequest


class TapScreenRequest(DeviceRequest):
    """Tap one point on the HMI display."""

    x: int = Field(ge=0, description="X coordinate in pixels.")
    y: int = Field(ge=0, description="Y coordinate in pixels.")
    display_id: int | None = Field(
        default=None,
        description="Optional Android display id (0 is the main display).",
    )


class LongPressRequest(TapScreenRequest):
    """Press and hold one point on the HMI display."""

    duration_ms: int = Field(
        default=800,
        ge=100,
        le=10_000,
        description="How long to hold the touch, in milliseconds.",
    )


class SwipeScreenRequest(SwipeRequest):
    """Swipe across the HMI display."""

    display_id: int | None = Field(
        default=None,
        description="Optional Android display id (0 is the main display).",
    )


class ScrollScreenRequest(ScrollRequest):
    """Scroll the HMI display with a directional swipe."""

    display_id: int | None = Field(
        default=None,
        description="Optional Android display id (0 is the main display).",
    )


class HmiButton(StrEnum):
    """Common system buttons exposed by Android's key event API."""

    HOME = "home"
    BACK = "back"
    MENU = "menu"
    APP_SWITCH = "app_switch"
    POWER = "power"
    WAKEUP = "wakeup"
    SLEEP = "sleep"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "volume_mute"
    MEDIA_PLAY_PAUSE = "media_play_pause"
    MEDIA_NEXT = "media_next"
    MEDIA_PREVIOUS = "media_previous"
    ENTER = "enter"
    DPAD_UP = "dpad_up"
    DPAD_DOWN = "dpad_down"
    DPAD_LEFT = "dpad_left"
    DPAD_RIGHT = "dpad_right"


class PressButtonRequest(DeviceRequest):
    """Press a named system or media button."""

    button: HmiButton = Field(description="Button to press.")
    display_id: int | None = Field(
        default=None,
        description="Optional Android display id for the key event.",
    )


class RotateDirection(StrEnum):
    """Direction to rotate the rotary controller."""

    NEXT = "next"
    PREVIOUS = "previous"


class RotateControllerRequest(DeviceRequest):
    """Rotate the car's rotary controller."""

    direction: RotateDirection = Field(
        default=RotateDirection.NEXT,
        description="'next' moves forward (clockwise/down), 'previous' moves backward.",
    )
    steps: int = Field(
        default=1,
        ge=1,
        le=20,
        description="Number of rotary detents to move.",
    )


class PressControllerRequest(DeviceRequest):
    """Press the car's rotary controller."""

    long_press: bool = Field(
        default=False,
        description="Hold the controller button instead of a normal click.",
    )


class EnterTextRequest(DeviceRequest):
    """Type text into the focused HMI input field."""

    text: str = Field(
        min_length=1, description="Text to type. Newlines are not supported."
    )
    display_id: int | None = Field(
        default=None,
        description="Optional Android display id for the text event.",
    )


class PressKeyRequest(DeviceRequest):
    """Press one Android key by name or numeric key code."""

    key: str = Field(
        min_length=1,
        description=(
            "Key code name such as 'ENTER', 'TAB', 'A' or a numeric code such as '66'. "
            "The KEYCODE_ prefix is optional."
        ),
    )
    long_press: bool = Field(
        default=False, description="Hold the key instead of a normal press."
    )
    display_id: int | None = Field(
        default=None,
        description="Optional Android display id for the key event.",
    )


class OpenAppRequest(DeviceRequest):
    """Launch an application on the HMI."""

    package: str = Field(min_length=1, description="Application package name.")
    activity: str | None = Field(
        default=None,
        description=(
            "Optional activity class or package/activity component. Omit it to "
            "resolve the package's launcher activity automatically."
        ),
    )


class HmiActionResult(ActionResult):
    """Result of an HMI interaction."""


class OpenAppResult(HmiActionResult):
    """Result of launching an application on the HMI."""

    component: str = Field(description="Component that was started.")


class CaptureScreenRequest(DeviceRequest):
    """Capture a PNG screenshot of the HMI."""

    display_id: int | None = Field(
        default=None,
        description="Optional Android display id. The default captures the main display.",
    )


class CaptureVideoRequest(DeviceRequest):
    """Record a short MP4 video of the HMI."""

    duration_s: int = Field(
        default=5,
        ge=1,
        le=30,
        description="Recording duration in seconds.",
    )


class VideoCaptureResult(BaseModel):
    """Saved screen recording of the HMI."""

    device_id: str = Field(description="ADB serial of the device.")
    path: str = Field(description="Absolute path of the saved MP4 file.")
    duration_s: int = Field(description="Requested recording duration in seconds.")
    size_bytes: int = Field(description="Size of the saved MP4 file.")
