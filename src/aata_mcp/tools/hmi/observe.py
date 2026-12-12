"""Tools for observing the HMI."""

from __future__ import annotations

from typing import Annotated

from mcp.types import CallToolResult

from aata_mcp import adb, android
from aata_mcp.adb import AdbError
from aata_mcp.main import mcp
from aata_mcp.models.common import DeviceRequest, DeviceRole
from aata_mcp.models.hmi import (
    CaptureScreenRequest,
    CaptureVideoRequest,
    VideoCaptureResult,
)
from aata_mcp.models.ui import (
    ApplicationStatus,
    ObserveUiRequest,
    ScreenshotResult,
    SystemStatus,
    UiHierarchyResult,
    VisibleTextResult,
)
from aata_mcp.tools.common import artifact_path, capture_screenshot


@mcp.tool()
def hmi_capture_screen(
    request: CaptureScreenRequest,
) -> Annotated[CallToolResult, ScreenshotResult]:
    """Capture the HMI screen and return the image to the agent.

    The PNG is also saved inside the testing environment. Use this when UI text
    alone is not enough to verify a visual post-condition.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    return capture_screenshot(device.serial, "HMI", request.display_id)


@mcp.tool()
def hmi_capture_video(request: CaptureVideoRequest) -> VideoCaptureResult:
    """Record a short MP4 video of the HMI screen.

    Use this for transitions that cannot be verified from a single frame, such as
    animations or a sequence of touch interactions. The result contains the local
    MP4 path.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    remote = "/sdcard/aata_screenrecord.mp4"
    path = artifact_path("videos", device.serial, ".mp4")

    adb.shell(
        device.serial,
        f"screenrecord --time-limit {request.duration_s} {remote}",
        timeout=request.duration_s + 30,
    )
    try:
        adb.pull(device.serial, remote, str(path), timeout=60)
    finally:
        try:
            adb.shell(device.serial, f"rm -f {remote}")
        except AdbError:
            pass

    return VideoCaptureResult(
        device_id=device.serial,
        path=str(path),
        duration_s=request.duration_s,
        size_bytes=path.stat().st_size,
    )


@mcp.tool()
def hmi_get_ui_elements(request: ObserveUiRequest) -> UiHierarchyResult:
    """Return the current HMI UI hierarchy as typed elements with pixel bounds.

    This is the main observation tool for finding what is on screen. Nodes without
    text, resource id or interaction flags are skipped unless include_layout is
    true. Tap returned bounds with hmi_tap_screen, or use hmi_tap_element to tap by
    text directly.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    return android.get_ui_hierarchy(
        device.serial,
        include_layout=request.include_layout,
        max_elements=request.max_elements,
    )


@mcp.tool()
def hmi_get_visible_text(request: ObserveUiRequest) -> VisibleTextResult:
    """Return unique visible text and accessibility descriptions on the HMI.

    Use this for fast content checks without downloading the full UI tree.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    return android.get_visible_text(device.serial, request.max_elements)


@mcp.tool()
def hmi_get_application_status(request: DeviceRequest) -> ApplicationStatus:
    """Report which application and activity is in front on each HMI display.

    Use this to verify that a tap launched the expected app, or that the HMI
    returned to the launcher.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    return android.get_foreground_application(device.serial)


@mcp.tool()
def hmi_get_system_status(request: DeviceRequest) -> SystemStatus:
    """Report compact HMI system state: boot, screen, battery, user and display size.

    Use this before interacting with the HMI to confirm the device is awake and
    fully booted, without reading raw Android dumps.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    return android.get_system_status(device.serial)
