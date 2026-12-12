"""Tools for interacting with the HMI."""

from aata_mcp import adb, android
from aata_mcp.main import mcp
from aata_mcp.models.common import DeviceRole
from aata_mcp.models.hmi import (
    EnterTextRequest,
    HmiActionResult,
    LongPressRequest,
    OpenAppRequest,
    OpenAppResult,
    PressButtonRequest,
    PressControllerRequest,
    PressKeyRequest,
    RotateControllerRequest,
    RotateDirection,
    ScrollScreenRequest,
    SwipeScreenRequest,
    TapScreenRequest,
)
from aata_mcp.models.ui import (
    StatusBarRequest,
    TapElementRequest,
    TapElementResult,
)


def _result(serial: str, action: str, message: str) -> HmiActionResult:
    return HmiActionResult(
        success=True,
        action=action,
        device_id=serial,
        message=message,
    )


@mcp.tool()
def hmi_tap_screen(request: TapScreenRequest) -> HmiActionResult:
    """Tap one point on the HMI screen using pixel coordinates.

    Get coordinates from hmi_get_ui_elements bounds. This is the normal way to
    activate buttons, list items and on-screen keyboard keys.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.tap(device.serial, request.x, request.y, request.display_id)
    return _result(device.serial, "tap_screen", f"Tapped ({request.x}, {request.y}).")


@mcp.tool()
def hmi_tap_element(request: TapElementRequest) -> TapElementResult:
    """Tap a UI element found by text, content description or resource id.

    This avoids manual bounds calculations and is less brittle than coordinates
    when the layout moves. Provide at least one selector; all provided selectors
    must match the same element. Use occurrence to choose among duplicates, or
    hmi_tap_screen when you already know the pixel position.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    element, x, y = android.tap_element(device.serial, request)
    label = (
        element.text
        or element.content_description
        or element.resource_id
        or element.class_name
    )
    return TapElementResult(
        success=True,
        action="tap_element",
        device_id=device.serial,
        message=f"Tapped {label!r} at ({x}, {y}).",
        matched=element,
        x=x,
        y=y,
    )


@mcp.tool()
def hmi_swipe_screen(request: SwipeScreenRequest) -> HmiActionResult:
    """Swipe from one HMI screen point to another.

    Use this for custom gestures such as drag-and-drop, dismissals or carousels.
    For plain list or map scrolling prefer hmi_scroll, which works from the
    screen center and handles the geometry for you.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.swipe(
        device.serial,
        request.from_x,
        request.from_y,
        request.to_x,
        request.to_y,
        request.duration_ms,
        request.display_id,
    )
    return _result(
        device.serial,
        "swipe_screen",
        (
            f"Swiped from ({request.from_x}, {request.from_y}) "
            f"to ({request.to_x}, {request.to_y})."
        ),
    )


@mcp.tool()
def hmi_scroll(request: ScrollScreenRequest) -> HmiActionResult:
    """Scroll the HMI with a directional swipe through the screen center.

    Directions describe finger travel: 'up' reveals content below (scrolls down),
    'down' reveals content above, 'left' advances, 'right' goes back. Increase
    distance for a faster, longer scroll. Use hmi_swipe_screen for arbitrary points.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.scroll(
        device.serial,
        request.direction,
        request.distance,
        request.duration_ms,
        request.display_id,
    )
    return _result(
        device.serial,
        "scroll",
        (
            f"Scrolled {request.direction.value} by "
            f"{request.distance:.0%} of the screen."
        ),
    )


@mcp.tool()
def hmi_open_app(request: OpenAppRequest) -> OpenAppResult:
    """Launch an application on the HMI by package name.

    This is the reliable shortcut for setting up a test scenario instead of
    tapping the launcher. The launcher activity is resolved automatically when
    activity is omitted.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    component = android.start_app(device.serial, request.package, request.activity)
    return OpenAppResult(
        success=True,
        action="open_app",
        device_id=device.serial,
        message=f"Started {component}.",
        component=component,
    )


@mcp.tool()
def hmi_control_status_bar(request: StatusBarRequest) -> HmiActionResult:
    """Open the notification shade or quick settings on the HMI, or close it.

    This uses the system statusbar service, so it works without locating or
    swiping the status bar itself.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.control_status_bar(device.serial, request.action)
    return _result(
        device.serial,
        "control_status_bar",
        f"Status bar action '{request.action.value}' completed.",
    )


@mcp.tool()
def hmi_long_press(request: LongPressRequest) -> HmiActionResult:
    """Press and hold one point on the HMI screen.

    Use this for context menus, drag handles or controls that distinguish long
    press from a normal tap.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.long_press(
        device.serial,
        request.x,
        request.y,
        request.duration_ms,
        request.display_id,
    )
    return _result(
        device.serial,
        "long_press",
        f"Held ({request.x}, {request.y}) for {request.duration_ms} ms.",
    )


@mcp.tool()
def hmi_press_button(request: PressButtonRequest) -> HmiActionResult:
    """Press a named HMI system, media or directional button.

    Use this for home, back, volume, media transport and D-pad actions. For an
    arbitrary keyboard key use hmi_press_key instead.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.press_button(device.serial, request.button.value, request.display_id)
    return _result(
        device.serial, "press_button", f"Pressed the {request.button.value} button."
    )


@mcp.tool()
def hmi_rotate_controller(request: RotateControllerRequest) -> HmiActionResult:
    """Rotate the car's rotary controller to move focus or scroll.

    'next' moves forward (clockwise/down) and 'previous' moves backward. Use this
    to test controller-driven navigation without touching the screen.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    steps = (
        request.steps if request.direction == RotateDirection.NEXT else -request.steps
    )
    android.rotate_controller(device.serial, steps)
    return _result(
        device.serial,
        "rotate_controller",
        f"Rotated {request.direction.value} by {request.steps} step(s).",
    )


@mcp.tool()
def hmi_press_controller(request: PressControllerRequest) -> HmiActionResult:
    """Press the car's rotary controller to activate the focused item.

    This sends a D-pad center event, matching a rotary controller click.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.press_controller(device.serial, request.long_press)
    action = "long press" if request.long_press else "press"
    return _result(device.serial, "press_controller", f"Controller {action} sent.")


@mcp.tool()
def hmi_enter_text(request: EnterTextRequest) -> HmiActionResult:
    """Type text into the currently focused HMI input field.

    Tap the field first. Spaces are supported; newlines are rejected.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.enter_text(device.serial, request.text, request.display_id)
    return _result(
        device.serial,
        "enter_text",
        f"Entered {len(request.text)} character(s).",
    )


@mcp.tool()
def hmi_press_key(request: PressKeyRequest) -> HmiActionResult:
    """Press one arbitrary Android key by name or numeric key code.

    Examples: 'ENTER', 'TAB', 'A', '66'. This is useful for keyboard shortcuts
    and keys that are not part of hmi_press_button.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    android.press_key(
        device.serial,
        request.key,
        long_press=request.long_press,
        display_id=request.display_id,
    )
    return _result(device.serial, "press_key", f"Pressed key {request.key!r}.")
