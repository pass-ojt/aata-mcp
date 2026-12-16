"""Tools for touching screens and pressing physical controls."""

from __future__ import annotations

from aata_mcp.contract.models import ScreenRef
from aata_mcp.models.common import ActionOutcome
from aata_mcp.models.input import (
    LongPressScreenRequest,
    PressControlRequest,
    RotateControlRequest,
    ScrollScreenRequest,
    SwipeScreenRequest,
    TapScreenRequest,
    TypeTextRequest,
)
from aata_mcp.server import mcp
from aata_mcp.tools.common import environment, environment_errors, outcome
from aata_mcp.tools.registry import model_tool


@model_tool(mcp)
def tap_screen(request: TapScreenRequest) -> ActionOutcome:
    """Touch one point on a screen.

    Description: Delivers one short touch at pixel (x, y) in the target
    screen's coordinate space (origin top-left, size as reported by
    inspect_environment, capture_screen and read_screen_text). The touch
    activates whatever element is at that point, such as a button, list
    item, tab, keyboard key or text field. The result reports the delivered
    touch only: the tool does not wait for the interface to settle and does
    not report the resulting screen state.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen), x and y in pixels.

    Output: ActionOutcome with the resolved device and screen.

    Errors: InvalidRequest when (x, y) lies outside the screen (the error
    states the screen size); DeviceNotFound for an unknown device or screen;
    DeviceNotReady for a device that is not ready; UnsupportedCapability
    when touch is unavailable on the device.
    """

    with environment_errors():
        resolved = environment().tap(
            ScreenRef(request.device_id, request.screen_id), request.x, request.y
        )
    return outcome(
        "tap_screen",
        f"Tapped ({request.x}, {request.y}) on {resolved.screen_id}.",
        device_id=resolved.device_id,
        screen_id=resolved.screen_id,
    )


@model_tool(mcp)
def long_press_screen(request: LongPressScreenRequest) -> ActionOutcome:
    """Touch one point on a screen and hold it.

    Description: Delivers one touch at pixel (x, y) and keeps it down for
    duration_ms, which interfaces distinguish from a tap (for example
    context menus or press-and-hold controls). Coordinates use the target
    screen's pixel space. The result reports the delivered gesture only,
    not any resulting screen state.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen), x and y in pixels,
    duration_ms.

    Output: ActionOutcome with the resolved device and screen.

    Errors: InvalidRequest for a point outside the screen or a negative
    duration; DeviceNotFound for an unknown device or screen;
    DeviceNotReady for a device that is not ready; UnsupportedCapability
    when touch is unavailable on the device.
    """

    with environment_errors():
        resolved = environment().long_press(
            ScreenRef(request.device_id, request.screen_id),
            request.x,
            request.y,
            request.duration_ms,
        )
    return outcome(
        "long_press_screen",
        (
            f"Held ({request.x}, {request.y}) on {resolved.screen_id} "
            f"for {request.duration_ms} ms."
        ),
        device_id=resolved.device_id,
        screen_id=resolved.screen_id,
    )


@model_tool(mcp)
def swipe_screen(request: SwipeScreenRequest) -> ActionOutcome:
    """Drag a finger across a screen from one point to another.

    Description: Delivers a touch that travels from (from_x, from_y) to
    (to_x, to_y) over duration_ms, in the target screen's pixel space.
    Covers drag-and-drop, dismissals, drawers and sliders, and any other
    gesture defined by its endpoints rather than by scroll_screen's
    centred swipe. The result reports the delivered gesture only.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen), start and end pixel
    coordinates, duration_ms.

    Output: ActionOutcome with the resolved device and screen.

    Errors: InvalidRequest when either endpoint lies outside the screen or
    the duration is negative; DeviceNotFound for an unknown device or
    screen; DeviceNotReady for a device that is not ready;
    UnsupportedCapability when touch is unavailable on the device.
    """

    with environment_errors():
        resolved = environment().swipe(
            ScreenRef(request.device_id, request.screen_id),
            request.from_x,
            request.from_y,
            request.to_x,
            request.to_y,
            request.duration_ms,
        )
    return outcome(
        "swipe_screen",
        (
            f"Swiped from ({request.from_x}, {request.from_y}) "
            f"to ({request.to_x}, {request.to_y}) on {resolved.screen_id}."
        ),
        device_id=resolved.device_id,
        screen_id=resolved.screen_id,
    )


@model_tool(mcp)
def scroll_screen(request: ScrollScreenRequest) -> ActionOutcome:
    """Scroll a screen with a directional swipe through its center.

    Description: Delivers a swipe through the centre of the screen whose
    length is distance times the relevant screen dimension. Direction is
    finger travel: 'up' reveals content below (scrolls down), 'down'
    reveals content above, 'left' advances and 'right' goes back. The
    result reports the delivered gesture only, not the scrolled content.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen), direction, distance
    (fraction of the screen dimension, 0.05-0.95), duration_ms.

    Output: ActionOutcome with the resolved device and screen.

    Errors: InvalidRequest for an out-of-range distance or duration;
    DeviceNotFound for an unknown device or screen; DeviceNotReady for a
    device that is not ready; UnsupportedCapability when touch is
    unavailable on the device.
    """

    with environment_errors():
        resolved = environment().scroll(
            ScreenRef(request.device_id, request.screen_id),
            request.direction,
            request.distance,
            request.duration_ms,
        )
    return outcome(
        "scroll_screen",
        (
            f"Scrolled {request.direction.value} by "
            f"{request.distance:.0%} of {resolved.screen_id}."
        ),
        device_id=resolved.device_id,
        screen_id=resolved.screen_id,
    )


@model_tool(mcp)
def type_text(request: TypeTextRequest) -> ActionOutcome:
    """Type text into the focused text field of a screen.

    Description: Sends text as keyboard input to the field that currently
    has focus on the target screen. Field selection is outside this action:
    with no field focused, the input goes wherever focus currently is and
    the result still only reports delivery. Newlines and control characters
    are rejected, since they have no representation as typed field content.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen), text.

    Output: ActionOutcome with the resolved device, screen and character
    count.

    Errors: InvalidRequest for newlines or control characters;
    DeviceNotFound for an unknown device or screen; DeviceNotReady for a
    device that is not ready; UnsupportedCapability when text input is
    unavailable on the device.
    """

    with environment_errors():
        resolved = environment().type_text(
            ScreenRef(request.device_id, request.screen_id), request.text
        )
    return outcome(
        "type_text",
        f"Typed {len(request.text)} character(s) into {resolved.screen_id}.",
        device_id=resolved.device_id,
        screen_id=resolved.screen_id,
    )


@model_tool(mcp)
def press_control(request: PressControlRequest) -> ActionOutcome:
    """Press a physical control on a device.

    Description: Delivers a press of a named physical control (power, home,
    back, volume, media transport, or the rotary knob's click) to the
    device, independent of the app in front. hold=true delivers a long
    press instead of a normal press. Control ids and their kinds come from
    inspect_environment.

    Input: device_id (optional; default: the head unit), control id, hold.

    Output: ActionOutcome with the device that was acted on.

    Errors: DeviceNotFound for an unknown device, or for a control the
    device does not have (the error lists the available controls);
    DeviceNotReady for a device that is not ready; UnsupportedCapability
    when physical controls, or the named control's action, are unavailable
    in the connected environment.
    """

    with environment_errors():
        device_id = environment().press_control(
            request.device_id, request.control, request.hold
        )
    verb = "Held" if request.hold else "Pressed"
    return outcome(
        "press_control",
        f"{verb} the '{request.control}' control.",
        device_id=device_id,
    )


@model_tool(mcp)
def rotate_control(request: RotateControlRequest) -> ActionOutcome:
    """Turn a rotary control on a device.

    Description: Turns a rotary control by the given number of detents.
    'next' turns forward, conventionally moving focus forward or down;
    'previous' turns backward. The focused item after turning depends on
    the foreground interface, and the result reports the delivered rotation
    only, not the resulting focus.

    Input: device_id (optional; default: the head unit), rotary control id
    (default: 'rotary'), direction, steps (detents, 1-20).

    Output: ActionOutcome with the device that was acted on.

    Errors: InvalidRequest for an out-of-range step count; DeviceNotFound
    for an unknown device or control (the error lists the available
    controls); DeviceNotReady for a device that is not ready;
    UnsupportedCapability when the named control is not a rotary control or
    rotary input is unavailable in the connected environment.
    """

    with environment_errors():
        device_id = environment().rotate_control(
            request.device_id,
            request.control,
            request.direction,
            request.steps,
        )
    return outcome(
        "rotate_control",
        (
            f"Turned '{request.control}' {request.direction.value} "
            f"by {request.steps} detent(s)."
        ),
        device_id=device_id,
    )
