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

    Description: Returns the screen's current visual state as a PNG image,
    including layout, icons, colours and state that text cannot describe.
    The image is returned inline and also saved as an artifact whose path is
    reported. Image dimensions are the captured pixels, in the same pixel
    space that the touch tools accept and read_screen_text reports.
    Read-only: the device state is unchanged.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen).

    Output: The PNG image plus device, screen and pixel size.

    Errors: DeviceNotFound for an unknown device or screen (the error lists
    the available ids); DeviceNotReady for a device that is not ready;
    UnsupportedCapability when the screen cannot be captured in the
    connected environment; ActionFailed for an unreadable image.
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


# @model_tool(mcp)
def read_screen_text(request: ReadScreenTextRequest) -> ScreenText:
    """Read the visible text of a screen, with the pixel region of each block.

    Description: Returns the exact labels, values and menu items visible in
    the screen's current viewport, each with the pixel region it occupies.
    Text and position only, without layout, icons or visual styling. Pixel
    regions are in the same space accepted by the touch tools, so a block's
    centre is a valid touch coordinate. Availability is environment- and
    screen-dependent. Read-only.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen).

    Output: ScreenText with device, screen, size and text blocks.

    Errors: UnsupportedCapability when text reading is unavailable for the
    screen in the connected environment; DeviceNotFound for an unknown
    device or screen; DeviceNotReady for a device that is not ready;
    ActionFailed when the device returns unreadable content.
    """

    with environment_errors():
        return environment().read_screen_text(
            ScreenRef(request.device_id, request.screen_id)
        )


@model_tool(mcp)
def record_screen(request: RecordScreenRequest) -> ScreenRecording:
    """Record a short video of a screen.

    Description: Records the screen for the requested number of seconds and
    saves the file as an artifact. Unlike a still image, the recording
    covers transitions, animation and timing across the whole interval.
    The recording is not returned inline; only its path, size and requested
    duration are reported. Read-only: the device state is unchanged apart
    from the recording itself.

    Input: device_id (optional; default: the head unit), screen_id
    (optional; default: the device's primary screen), duration_s (1-30).

    Output: ScreenRecording with device, screen, duration, size and path.

    Errors: UnsupportedCapability when recording is unavailable for the
    screen; DeviceNotFound for an unknown device or screen;
    DeviceNotReady for a device that is not ready; ActionFailed when the
    recording file is empty.
    """

    with environment_errors():
        return environment().record_screen(
            ScreenRef(request.device_id, request.screen_id),
            request.duration_s,
        )
