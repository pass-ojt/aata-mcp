"""UI observation and touch models shared by the HMI and smartphone tools."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, Field, model_validator

from aata_mcp.models.common import ActionResult, DeviceRequest, ScreenBounds


class ObserveUiRequest(DeviceRequest):
    """Options for reading a device's UI hierarchy."""

    include_layout: bool = Field(
        default=False,
        description="Include nodes that carry no text, resource id or interaction flags.",
    )
    max_elements: int = Field(
        default=200,
        ge=1,
        le=2_000,
        description="Maximum number of UI elements to return.",
    )


class UiElement(BaseModel):
    """One node from the Android UI hierarchy."""

    index: int = Field(description="Node index inside its parent.")
    text: str | None = Field(default=None, description="Visible text.")
    content_description: str | None = Field(
        default=None, description="Accessibility content description."
    )
    resource_id: str | None = Field(
        default=None, description="Android view resource id."
    )
    class_name: str = Field(description="Android view class.")
    package: str | None = Field(default=None, description="Package that owns the view.")
    clickable: bool = Field(
        default=False, description="Whether the node can be clicked."
    )
    long_clickable: bool = Field(
        default=False, description="Whether the node supports long click."
    )
    enabled: bool = Field(default=True, description="Whether the node is enabled.")
    focusable: bool = Field(
        default=False, description="Whether the node can take focus."
    )
    focused: bool = Field(
        default=False, description="Whether the node currently has focus."
    )
    scrollable: bool = Field(default=False, description="Whether the node can scroll.")
    selected: bool = Field(default=False, description="Whether the node is selected.")
    checked: bool = Field(default=False, description="Whether the node is checked.")
    checkable: bool = Field(
        default=False, description="Whether the node can be checked."
    )
    bounds: ScreenBounds | None = Field(
        default=None, description="Pixel bounds of the node."
    )


class UiHierarchyResult(BaseModel):
    """Processed UI hierarchy of a device."""

    device_id: str = Field(description="ADB serial of the device.")
    package: str | None = Field(default=None, description="Foreground package.")
    activity: str | None = Field(default=None, description="Foreground activity.")
    rotation: int = Field(
        default=0, description="Display rotation reported by uiautomator."
    )
    elements: list[UiElement] = Field(description="Meaningful UI elements.")
    element_count: int = Field(description="Number of elements returned.")
    truncated: bool = Field(description="True when max_elements cut the result short.")


class VisibleTextResult(BaseModel):
    """Unique visible text on a device."""

    device_id: str = Field(description="ADB serial of the device.")
    package: str | None = Field(default=None, description="Foreground package.")
    activity: str | None = Field(default=None, description="Foreground activity.")
    texts: list[str] = Field(
        description="Unique visible text and content descriptions, in tree order."
    )
    count: int = Field(description="Number of strings returned.")


class ScreenshotResult(BaseModel):
    """Saved screenshot of a device."""

    device_id: str = Field(description="ADB serial of the device.")
    path: str = Field(description="Absolute path of the saved PNG file.")
    width: int = Field(description="Screenshot width in pixels.")
    height: int = Field(description="Screenshot height in pixels.")
    size_bytes: int = Field(description="Size of the saved PNG file.")


class ResumedActivity(BaseModel):
    """An activity that is resumed on one display."""

    display_id: int = Field(description="Android display id.")
    package: str = Field(description="Application package.")
    activity: str = Field(description="Fully qualified activity name.")
    user_id: int | None = Field(default=None, description="Android user id.")
    task_id: int | None = Field(default=None, description="Android task id.")


class ApplicationStatus(BaseModel):
    """Foreground application state of a device."""

    device_id: str = Field(description="ADB serial of the device.")
    package: str | None = Field(
        default=None, description="Foreground package on the main display."
    )
    activity: str | None = Field(
        default=None, description="Foreground activity on the main display."
    )
    display_id: int = Field(default=0, description="Main display id.")
    resumed_activities: list[ResumedActivity] = Field(
        description="Top resumed activity for every active display."
    )


class SystemStatus(BaseModel):
    """System state of a device."""

    device_id: str = Field(description="ADB serial of the device.")
    model: str | None = Field(default=None, description="Android model name.")
    product: str | None = Field(default=None, description="Android product name.")
    android_release: str | None = Field(default=None, description="Android release.")
    sdk: int | None = Field(default=None, description="Android SDK level.")
    uptime_seconds: float | None = Field(
        default=None, description="Device uptime in seconds."
    )
    battery_level: int | None = Field(
        default=None, description="Battery level percentage."
    )
    battery_status: str | None = Field(default=None, description="Battery status name.")
    charging: bool = Field(
        default=False, description="True when any external power source is connected."
    )
    screen_on: bool = Field(default=False, description="True when the device is awake.")
    screen_width: int | None = Field(
        default=None, description="Physical screen width in pixels."
    )
    screen_height: int | None = Field(
        default=None, description="Physical screen height in pixels."
    )
    density: int | None = Field(default=None, description="Physical screen density.")
    current_user: int | None = Field(
        default=None, description="Current Android user id."
    )
    boot_completed: bool = Field(
        default=False, description="True when Android finished booting."
    )
    user_setup_complete: bool = Field(
        default=False, description="True when first-run setup is complete."
    )


class ScrollDirection(StrEnum):
    """Direction the finger moves across the screen."""

    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"


class SwipeRequest(DeviceRequest):
    """Swipe from one screen point to another."""

    from_x: int = Field(ge=0, description="Start X coordinate in pixels.")
    from_y: int = Field(ge=0, description="Start Y coordinate in pixels.")
    to_x: int = Field(ge=0, description="End X coordinate in pixels.")
    to_y: int = Field(ge=0, description="End Y coordinate in pixels.")
    duration_ms: int = Field(
        default=300,
        ge=50,
        le=10_000,
        description="Swipe duration in milliseconds. Longer is slower.",
    )


class ScrollRequest(DeviceRequest):
    """Scroll by swiping across the middle of the screen."""

    direction: ScrollDirection = Field(
        description=(
            "Finger travel direction. 'up' reveals content below (scrolls down), "
            "'down' reveals content above, 'left' advances, 'right' goes back."
        )
    )
    distance: float = Field(
        default=0.6,
        ge=0.05,
        le=0.95,
        description="Travel distance as a fraction of the screen dimension.",
    )
    duration_ms: int = Field(
        default=300,
        ge=50,
        le=10_000,
        description="Swipe duration in milliseconds. Longer is slower.",
    )


class TapElementRequest(DeviceRequest):
    """Find a UI element by text or id, then tap its center."""

    text: str | None = Field(
        default=None,
        description="Exact visible text to match, case-sensitive.",
    )
    text_contains: str | None = Field(
        default=None,
        description="Case-insensitive substring of the visible text.",
    )
    content_description: str | None = Field(
        default=None,
        description="Case-insensitive substring of the accessibility description.",
    )
    resource_id: str | None = Field(
        default=None,
        description="Case-insensitive substring of the Android resource id.",
    )
    occurrence: int = Field(
        default=0,
        ge=0,
        description="Zero-based index among matching elements, in tree order.",
    )

    @model_validator(mode="after")
    def _require_selector(self) -> Self:
        if not any(
            (self.text, self.text_contains, self.content_description, self.resource_id)
        ):
            raise ValueError(
                "Provide at least one of text, text_contains, content_description "
                "or resource_id."
            )
        return self


class TapElementResult(ActionResult):
    """Result of tapping a UI element found by selector."""

    matched: UiElement = Field(description="Element that was selected.")
    x: int = Field(description="X coordinate that was tapped.")
    y: int = Field(description="Y coordinate that was tapped.")


class StatusBarAction(StrEnum):
    """System UI panel commands supported by the statusbar service."""

    EXPAND_NOTIFICATIONS = "expand_notifications"
    EXPAND_SETTINGS = "expand_settings"
    COLLAPSE = "collapse"


class StatusBarRequest(DeviceRequest):
    """Open or close the notification shade / quick settings."""

    action: StatusBarAction = Field(description="Panel action to perform.")
