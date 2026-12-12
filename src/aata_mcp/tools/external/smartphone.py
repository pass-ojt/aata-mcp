"""Tools for the simulated external smartphone."""

from __future__ import annotations

from typing import Annotated

from mcp.types import CallToolResult

from aata_mcp import adb, android
from aata_mcp.main import mcp
from aata_mcp.models.common import DeviceInfo, DeviceRequest, DeviceRole
from aata_mcp.models.external import (
    EnterSmartphoneTextRequest,
    OpenSmartphoneAppRequest,
    OpenSmartphoneSettingsRequest,
    OpenSmartphoneSettingsResult,
    SendSmartphoneNotificationRequest,
    SetSmartphoneBluetoothRequest,
    SetSmartphoneBluetoothResult,
    SmartphoneActionResult,
    SmartphoneKeyRequest,
    SmartphoneLongPressRequest,
    SmartphoneSettingsPage,
    SmartphoneStatus,
    SmartphoneTapRequest,
    UnlockSmartphoneRequest,
    UnlockSmartphoneResult,
)
from aata_mcp.models.ui import (
    ObserveUiRequest,
    ScreenshotResult,
    ScrollRequest,
    StatusBarRequest,
    SwipeRequest,
    TapElementRequest,
    TapElementResult,
    UiHierarchyResult,
    VisibleTextResult,
)
from aata_mcp.tools.common import capture_screenshot

_SETTINGS_ACTIONS = {
    SmartphoneSettingsPage.HOME: "android.settings.SETTINGS",
    SmartphoneSettingsPage.NETWORK: "android.settings.WIRELESS_SETTINGS",
    SmartphoneSettingsPage.BLUETOOTH: "android.settings.BLUETOOTH_SETTINGS",
    SmartphoneSettingsPage.WIFI: "android.settings.WIFI_SETTINGS",
    SmartphoneSettingsPage.DISPLAY: "android.settings.DISPLAY_SETTINGS",
    SmartphoneSettingsPage.SOUND: "android.settings.SOUND_SETTINGS",
    SmartphoneSettingsPage.BATTERY: "android.settings.BATTERY_SAVER_SETTINGS",
    SmartphoneSettingsPage.APPS: "android.settings.APPLICATION_SETTINGS",
    SmartphoneSettingsPage.STORAGE: "android.settings.INTERNAL_STORAGE_SETTINGS",
    SmartphoneSettingsPage.LOCATION: "android.settings.LOCATION_SOURCE_SETTINGS",
    SmartphoneSettingsPage.DEVELOPER: "android.settings.APPLICATION_DEVELOPMENT_SETTINGS",
}


def _resolve(request: DeviceRequest) -> DeviceInfo:
    return adb.resolve_device(request.device_id, DeviceRole.SMARTPHONE)


def _result(serial: str, action: str, message: str) -> SmartphoneActionResult:
    return SmartphoneActionResult(
        success=True,
        action=action,
        device_id=serial,
        message=message,
    )


@mcp.tool()
def external_get_smartphone_status(request: DeviceRequest) -> SmartphoneStatus:
    """Report the simulated smartphone's state.

    The smartphone is any ready non-automotive ADB device. Use this to confirm it
    is awake, unlocked and has Bluetooth on before testing phone-to-HMI
    interactions.
    """

    device = _resolve(request)
    system = android.get_system_status(device.serial)
    application = android.get_foreground_application(device.serial)

    return SmartphoneStatus(
        device_id=device.serial,
        model=system.model,
        android_release=system.android_release,
        sdk=system.sdk,
        battery_level=system.battery_level,
        battery_status=system.battery_status,
        charging=system.charging,
        screen_on=system.screen_on,
        screen_width=system.screen_width,
        screen_height=system.screen_height,
        keyguard_showing=android.get_keyguard_showing(device.serial),
        bluetooth_enabled=android.get_bluetooth_enabled(device.serial),
        foreground_package=application.package,
        foreground_activity=application.activity,
    )


@mcp.tool()
def external_capture_smartphone_screen(
    request: DeviceRequest,
) -> Annotated[CallToolResult, ScreenshotResult]:
    """Capture the smartphone screen and return the image to the agent.

    The PNG is also saved inside the testing environment. Use this to verify
    phone-side UI state or to compare it with mirrored content on the HMI.
    """

    device = _resolve(request)
    return capture_screenshot(device.serial, "Smartphone")


@mcp.tool()
def external_get_smartphone_ui_elements(
    request: ObserveUiRequest,
) -> UiHierarchyResult:
    """Return the smartphone UI hierarchy as typed elements with pixel bounds.

    Use this to find what is on the phone screen and where to tap. Prefer
    external_tap_smartphone_element when an element has text or a resource id.
    """

    device = _resolve(request)
    return android.get_ui_hierarchy(
        device.serial,
        include_layout=request.include_layout,
        max_elements=request.max_elements,
    )


@mcp.tool()
def external_get_smartphone_visible_text(
    request: ObserveUiRequest,
) -> VisibleTextResult:
    """Return unique visible text and accessibility descriptions on the phone.

    Use this for fast checks of what the phone currently shows.
    """

    device = _resolve(request)
    return android.get_visible_text(device.serial, request.max_elements)


@mcp.tool()
def external_tap_smartphone(request: SmartphoneTapRequest) -> SmartphoneActionResult:
    """Tap one point on the smartphone screen using pixel coordinates.

    Get coordinates from external_get_smartphone_ui_elements. Prefer
    external_tap_smartphone_element when the target has text or a resource id.
    """

    device = _resolve(request)
    android.tap(device.serial, request.x, request.y)
    return _result(
        device.serial,
        "tap_smartphone",
        f"Tapped ({request.x}, {request.y}).",
    )


@mcp.tool()
def external_tap_smartphone_element(
    request: TapElementRequest,
) -> TapElementResult:
    """Tap a smartphone UI element found by text, description or resource id.

    This avoids manual bounds calculations and is less brittle than coordinates.
    Provide at least one selector; all provided selectors must match the same
    element. Use occurrence to choose among duplicates.
    """

    device = _resolve(request)
    element, x, y = android.tap_element(device.serial, request)
    label = (
        element.text
        or element.content_description
        or element.resource_id
        or element.class_name
    )
    return TapElementResult(
        success=True,
        action="tap_smartphone_element",
        device_id=device.serial,
        message=f"Tapped {label!r} at ({x}, {y}).",
        matched=element,
        x=x,
        y=y,
    )


@mcp.tool()
def external_long_press_smartphone(
    request: SmartphoneLongPressRequest,
) -> SmartphoneActionResult:
    """Press and hold one point on the smartphone screen.

    Use this for context menus and drag handles that distinguish long press from
    a normal tap.
    """

    device = _resolve(request)
    android.long_press(device.serial, request.x, request.y, request.duration_ms)
    return _result(
        device.serial,
        "long_press_smartphone",
        f"Held ({request.x}, {request.y}) for {request.duration_ms} ms.",
    )


@mcp.tool()
def external_swipe_smartphone(request: SwipeRequest) -> SmartphoneActionResult:
    """Swipe from one smartphone screen point to another.

    Use this for lock-screen gestures, dismissals and drag-and-drop. For plain
    scrolling prefer external_scroll_smartphone.
    """

    device = _resolve(request)
    android.swipe(
        device.serial,
        request.from_x,
        request.from_y,
        request.to_x,
        request.to_y,
        request.duration_ms,
    )
    return _result(
        device.serial,
        "swipe_smartphone",
        (
            f"Swiped from ({request.from_x}, {request.from_y}) "
            f"to ({request.to_x}, {request.to_y})."
        ),
    )


@mcp.tool()
def external_scroll_smartphone(request: ScrollRequest) -> SmartphoneActionResult:
    """Scroll the smartphone with a directional swipe through the screen center.

    Directions describe finger travel: 'up' reveals content below (scrolls down),
    'down' reveals content above, 'left' advances, 'right' goes back.
    """

    device = _resolve(request)
    android.scroll(
        device.serial,
        request.direction,
        request.distance,
        request.duration_ms,
    )
    return _result(
        device.serial,
        "scroll_smartphone",
        (
            f"Scrolled {request.direction.value} by "
            f"{request.distance:.0%} of the screen."
        ),
    )


@mcp.tool()
def external_enter_smartphone_text(
    request: EnterSmartphoneTextRequest,
) -> SmartphoneActionResult:
    """Type text into the focused smartphone input field.

    Tap the field first. Spaces are supported; newlines are rejected.
    """

    device = _resolve(request)
    android.enter_text(device.serial, request.text)
    return _result(
        device.serial,
        "enter_smartphone_text",
        f"Entered {len(request.text)} character(s).",
    )


@mcp.tool()
def external_unlock_smartphone(
    request: UnlockSmartphoneRequest,
) -> UnlockSmartphoneResult:
    """Wake the smartphone and dismiss its lock screen.

    Use this before phone-side interactions if the screen may have slept. The
    result reports whether the keyguard is still showing.
    """

    device = _resolve(request)
    keyguard = android.wake_and_unlock(device.serial, swipe_up=request.swipe_up)
    system = android.get_system_status(device.serial)
    return UnlockSmartphoneResult(
        success=True,
        action="unlock_smartphone",
        device_id=device.serial,
        message=(
            "Smartphone is awake and the keyguard is dismissed."
            if keyguard is False
            else "Smartphone was woken; the lock screen may still be showing."
        ),
        screen_on=system.screen_on,
        keyguard_showing=keyguard,
    )


@mcp.tool()
def external_open_smartphone_app(
    request: OpenSmartphoneAppRequest,
) -> SmartphoneActionResult:
    """Launch an application on the simulated smartphone.

    When activity is omitted the package's launcher activity is resolved
    automatically. Use this to set up phone-side actions before checking the HMI.
    """

    device = _resolve(request)
    component = android.start_app(device.serial, request.package, request.activity)
    return _result(
        device.serial,
        "open_smartphone_app",
        f"Started {component}.",
    )


@mcp.tool()
def external_open_smartphone_settings(
    request: OpenSmartphoneSettingsRequest,
) -> OpenSmartphoneSettingsResult:
    """Open a specific Android Settings screen on the smartphone.

    This is the reliable shortcut for preparing phone settings such as Bluetooth,
    Wi-Fi or display options without navigating the Settings app by hand.
    """

    device = _resolve(request)
    android.start_intent_action(
        device.serial,
        _SETTINGS_ACTIONS[request.page],
    )
    return OpenSmartphoneSettingsResult(
        success=True,
        action="open_smartphone_settings",
        device_id=device.serial,
        message=f"Opened the {request.page.value} settings screen.",
        page=request.page,
    )


@mcp.tool()
def external_set_smartphone_bluetooth(
    request: SetSmartphoneBluetoothRequest,
) -> SetSmartphoneBluetoothResult:
    """Turn the smartphone's Bluetooth adapter on or off and verify the state.

    Use this to test HMI features that depend on a paired or discoverable phone.
    """

    device = _resolve(request)
    reached = android.set_bluetooth_enabled(device.serial, request.enabled)
    actual = android.get_bluetooth_enabled(device.serial)
    return SetSmartphoneBluetoothResult(
        success=reached and actual == request.enabled,
        action="set_smartphone_bluetooth",
        device_id=device.serial,
        message=(
            f"Bluetooth is {'on' if actual else 'off'}."
            if actual == request.enabled
            else f"Bluetooth did not reach the requested state; it is {'on' if actual else 'off'}."
        ),
        enabled=actual,
    )


@mcp.tool()
def external_press_smartphone_key(
    request: SmartphoneKeyRequest,
) -> SmartphoneActionResult:
    """Press one Android key on the simulated smartphone.

    Examples: 'HOME', 'BACK', 'ENTER', 'MEDIA_PLAY_PAUSE' or a numeric key code.
    This lets the agent drive phone-side UI that may affect the HMI.
    """

    device = _resolve(request)
    android.press_key(device.serial, request.key, long_press=request.long_press)
    return _result(
        device.serial,
        "press_smartphone_key",
        f"Pressed key {request.key!r} on the smartphone.",
    )


@mcp.tool()
def external_control_smartphone_panel(
    request: StatusBarRequest,
) -> SmartphoneActionResult:
    """Open the phone's notification shade or quick settings, or close it.

    Use this to trigger or dismiss phone notifications instead of swiping from the
    status bar by hand.
    """

    device = _resolve(request)
    android.control_status_bar(device.serial, request.action)
    return _result(
        device.serial,
        "control_smartphone_panel",
        f"Panel action '{request.action.value}' completed.",
    )


@mcp.tool()
def external_send_smartphone_notification(
    request: SendSmartphoneNotificationRequest,
) -> SmartphoneActionResult:
    """Post a notification on the simulated smartphone.

    Use this to test notification mirroring or HMI alerts driven by the phone.
    """

    device = _resolve(request)
    android.send_notification(device.serial, request.title, request.text, request.tag)
    return _result(
        device.serial,
        "send_smartphone_notification",
        f"Posted notification {request.tag!r}.",
    )
