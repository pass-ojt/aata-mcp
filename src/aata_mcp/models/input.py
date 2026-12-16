"""Inputs for screen and physical-control interactions."""

from __future__ import annotations

from pydantic import Field

from aata_mcp.contract.models import RotateDirection, ScrollDirection
from aata_mcp.models.common import DeviceTarget, ScreenTarget


class TapScreenRequest(ScreenTarget):
    """Touch one point on a screen."""

    x: int = Field(ge=0, description="Horizontal pixel coordinate on the screen.")
    y: int = Field(ge=0, description="Vertical pixel coordinate on the screen.")


class LongPressScreenRequest(TapScreenRequest):
    """Touch one point and hold it."""

    duration_ms: int = Field(
        default=800,
        ge=100,
        le=10_000,
        description="How long to hold the touch, in milliseconds.",
    )


class SwipeScreenRequest(ScreenTarget):
    """Drag across a screen from one point to another."""

    from_x: int = Field(ge=0, description="Start horizontal pixel coordinate.")
    from_y: int = Field(ge=0, description="Start vertical pixel coordinate.")
    to_x: int = Field(ge=0, description="End horizontal pixel coordinate.")
    to_y: int = Field(ge=0, description="End vertical pixel coordinate.")
    duration_ms: int = Field(
        default=300,
        ge=50,
        le=10_000,
        description="Gesture duration in milliseconds. Longer is slower.",
    )


class ScrollScreenRequest(ScreenTarget):
    """Scroll a screen with a directional swipe."""

    direction: ScrollDirection = Field(
        description=(
            "Finger travel direction. 'up' moves content up and reveals content "
            "below (scrolls down), 'down' reveals content above, 'left' advances, "
            "'right' goes back."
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
        description="Gesture duration in milliseconds. Longer is slower.",
    )


class TypeTextRequest(ScreenTarget):
    """Type into the focused text field of a screen."""

    text: str = Field(
        min_length=1,
        description=(
            "Text sent to the currently focused field. Newlines and control "
            "characters are rejected; field selection is outside this action."
        ),
    )


class PressControlRequest(DeviceTarget):
    """Press a physical control on a device."""

    control: str = Field(
        min_length=1,
        description=(
            "Id of the physical control, as reported by inspect_environment "
            "(for example 'home', 'volume_up', 'power' or 'rotary')."
        ),
    )
    hold: bool = Field(
        default=False,
        description="Hold the control instead of a normal press.",
    )


class RotateControlRequest(DeviceTarget):
    """Turn a rotary control on a device."""

    control: str = Field(
        default="rotary",
        min_length=1,
        description=(
            "Id of the rotary control, as reported by inspect_environment. "
            "Defaults to 'rotary'."
        ),
    )
    direction: RotateDirection = Field(
        default=RotateDirection.NEXT,
        description=(
            "'next' turns forward (clockwise or down) and moves the focus "
            "forward; 'previous' turns backward."
        ),
    )
    steps: int = Field(
        default=1,
        ge=1,
        le=20,
        description="Number of rotary detents to move.",
    )
