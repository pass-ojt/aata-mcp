"""Tools for seeing what is on a screen."""

from __future__ import annotations

from fastmcp.utilities.types import Image
from mcp.types import CallToolResult, TextContent

from aata_mcp.contract.models import (
    ScreenRecording,
    ScreenRef,
    ScreenText,
)
from aata_mcp.models.screen import (
    CaptureScreenRequest,
    ReadScreenTextRequest,
    RecordScreenRequest,
)
from aata_mcp.server import mcp
from aata_mcp.tools.common import environment, environment_errors
from aata_mcp.tools.registry import model_tool


@model_tool(mcp, output_schema=None)
def capture_screen(request: CaptureScreenRequest) -> CallToolResult:
    """Capture what is currently visible on a screen as an image.

    Purpose: Be the tester's eyes. The image shows layout, icons, colours and
    visual state that text cannot describe.

    When to use: Before and after an interaction to verify a visual
    post-condition, and whenever you need pixel coordinates to touch.

    Input: device_id (optional, defaults to the head unit) and screen_id
    (optional, defaults to the primary screen).

    Behavior: Read-only. The PNG is returned inline and also saved as an
    artifact for the test report.

    Output: The image, plus the device, screen and pixel size that were
    captured.
    """

    with environment_errors():
        capture = environment().capture_screen(
            ScreenRef(request.device_id, request.screen_id)
        )

    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=(
                    f"Captured {capture.screen_id} on {capture.device_id} "
                    f"({capture.width}x{capture.height} px). "
                    f"Saved to {capture.path}."
                ),
            ),
            Image(path=capture.path).to_image_content(),
        ],
        structuredContent=capture.model_dump(mode="json"),  # type: ignore[call-arg]
    )


@model_tool(mcp)
def read_screen_text(request: ReadScreenTextRequest) -> ScreenText:
    """Read the visible text of a screen, with the pixel region of each block.

    Purpose: Give the tester exact labels, values and menu items without
    guessing them from an image. This behaves like OCR: text and position only.

    When to use: When a post-condition is a text value or a label, or when you
    need to locate a text item before touching it. Prefer capture_screen for
    layout, icons and visual state.

    Input: device_id (optional, defaults to the head unit) and screen_id
    (optional, defaults to the primary screen).

    Behavior: Read-only. Only text visible in the current viewport is returned.
    The current emulation can read the main screen only; capture other screens
    as images instead.

    Output: Visible text blocks with their screen region. Touch the center of a
    block with tap_screen.
    """

    with environment_errors():
        return environment().read_screen_text(
            ScreenRef(request.device_id, request.screen_id)
        )


@model_tool(mcp)
def record_screen(request: RecordScreenRequest) -> ScreenRecording:
    """Record a short video of a screen.

    Purpose: Capture a transition that a single frame cannot prove, such as an
    animation, a dismissal or a sequence of touches.

    When to use: When a scenario's post-condition is about motion or timing.
    Capture still images before and after for what you need to verify yourself.

    Input: device_id, screen_id and the recording length.

    Behavior: Read-only. Records for a bounded number of seconds and saves the
    file for the test report. The recording is not returned inline.

    Output: The saved file path, its size and the requested duration.
    """

    with environment_errors():
        return environment().record_screen(
            ScreenRef(request.device_id, request.screen_id),
            request.duration_s,
        )
