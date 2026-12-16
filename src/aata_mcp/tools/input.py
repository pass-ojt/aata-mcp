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

    Purpose: Activate what is at a pixel position: a button, a list item, a
    tab, an on-screen keyboard key or a text field.

    When to use: The normal way to operate the HMI. Get coordinates from
    capture_screen or from the region reported by read_screen_text.

    Input: device_id (optional, defaults to the head unit), screen_id
    (optional, defaults to the primary screen), and x/y pixel coordinates.

    Behavior: Sends one short touch. It does not wait for the UI to settle;
    observe the screen afterwards to verify the result.

    Output: The screen and point that were touched.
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

    Purpose: Open a context menu, start a drag or trigger a control that
    distinguishes a long press from a tap.

    When to use: When a tap is documented to do something else, or when the
    scenario says "press and hold".

    Input: device_id, screen_id, x/y pixel coordinates and the hold duration.

    Behavior: Sends one touch that stays down for the requested time. Observe
    the screen afterwards.

    Output: The screen, point and duration that were used.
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

    Purpose: Perform a gesture that is not a straight scroll: drag and drop,
    dismiss a card, open a drawer or move a slider.

    When to use: When the scenario describes a drag or a custom gesture. For a
    plain list or page scroll, scroll_screen is simpler.

    Input: device_id, screen_id, start and end pixel coordinates, and gesture
    duration.

    Behavior: The finger travels from the start point to the end point over the
    requested duration. Observe the screen afterwards.

    Output: The screen and gesture that were used.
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

    Purpose: Move through a list, a map or a page without aiming at a specific
    item.

    When to use: When content continues beyond the viewport. Use swipe_screen
    when the scenario needs an arbitrary start and end point.

    Input: device_id, screen_id, finger travel direction, distance as a
    fraction of the screen and gesture duration.

    Behavior: The direction describes finger travel. 'up' reveals content below
    (scrolls down); 'down' reveals content above; 'left' advances and 'right'
    goes back. Observe the screen afterwards.

    Output: The screen and scroll that were performed.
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

    Purpose: Enter a search term, a name, a number or a message.

    When to use: After tapping a text field makes it focused. This tool types
    into the field that already has focus; it does not choose the field.

    Input: device_id, screen_id and the text to enter. Newlines are rejected.

    Behavior: Sends the text as keyboard input. Observe the screen afterwards
    to confirm the field contains the expected value.

    Output: The screen and number of characters that were typed.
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

    Purpose: Use the hardware the tester can reach: power, home, back, volume,
    media transport or the rotary knob's click.

    When to use: When the scenario names a physical button, or when the screen
    is off and must be woken.

    Input: device_id (optional, defaults to the head unit) and a control id from
    inspect_environment. Set hold for a long press.

    Behavior: Sends the button press to the device, independently of which app
    is in front. A control that the device does not have is rejected with the
    list of available controls.

    Output: The device and control that were used.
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

    Purpose: Move focus or scroll with the car's rotary controller instead of
    touching the screen.

    When to use: Scenarios that test controller-driven navigation, or when the
    target screen is not touch-enabled.

    Input: device_id (optional, defaults to the head unit), the rotary control
    id, direction and number of detents.

    Behavior: 'next' turns forward and moves the focus forward; 'previous'
    turns backward. The screen must be observed afterwards because the focused
    item may change.

    Output: The device, direction and number of detents.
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
