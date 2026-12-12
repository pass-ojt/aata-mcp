"""Environment discovery and lifecycle tools."""

from aata_mcp import adb, android
from aata_mcp.adb import AdbError
from aata_mcp.main import mcp
from aata_mcp.models.common import DeviceInfo, DeviceListResult, DeviceRole
from aata_mcp.models.env import (
    EnvironmentStatus,
    ListDevicesRequest,
    RebootHmiRequest,
    RebootHmiResult,
    ResetHmiRequest,
    ResetHmiResult,
)


@mcp.tool()
def env_list_devices(request: ListDevicesRequest) -> DeviceListResult:
    """List devices attached to ADB and classify each one as HMI or smartphone.

    The HMI is an automotive Android build; other ready devices are treated as
    smartphones. Every device-targeting tool accepts an optional device_id, so use
    the serial returned here whenever more than one device is attached.
    """

    devices = adb.list_devices()
    if request.role is not None and request.role != DeviceRole.ANY:
        devices = [device for device in devices if device.role == request.role]
    return DeviceListResult(devices=devices, count=len(devices))


@mcp.tool()
def env_get_environment_status() -> EnvironmentStatus:
    """Show the complete testing environment: devices, HMI state and VHAL readiness.

    Call this first when starting a test scenario. It reports which device is the
    HMI, which are smartphones, the current foreground app, system state, and
    whether CarService can answer vehicle property queries.
    """

    devices = adb.list_devices()
    ready = [device for device in devices if device.state == "device"]
    hmi_devices = [device for device in ready if device.role == DeviceRole.HMI]
    smartphones = [device for device in ready if device.role == DeviceRole.SMARTPHONE]
    other_devices = [device for device in devices if device not in ready] + hmi_devices[
        1:
    ]

    hmi: DeviceInfo | None = hmi_devices[0] if hmi_devices else None
    hmi_system = None
    hmi_application = None
    vehicle_hal_ready = False

    if hmi is not None:
        hmi_system = android.get_system_status(hmi.serial)
        hmi_application = android.get_foreground_application(hmi.serial)
        try:
            vehicle_hal_ready = "Property:" in adb.shell(
                hmi.serial,
                "cmd car_service get-carpropertyconfig",
            )
        except AdbError:
            vehicle_hal_ready = False

    if hmi is None:
        summary = f"No HMI detected. {len(smartphones)} smartphone(s) attached."
    else:
        summary = (
            f"HMI {hmi.serial} is running {hmi_application.package or 'an unknown app'}; "
            f"{len(smartphones)} smartphone(s) attached; "
            f"VHAL {'ready' if vehicle_hal_ready else 'unavailable'}."
        )

    return EnvironmentStatus(
        devices=devices,
        hmi=hmi,
        smartphones=smartphones,
        other_devices=other_devices,
        hmi_system=hmi_system,
        hmi_application=hmi_application,
        vehicle_hal_ready=vehicle_hal_ready,
        summary=summary,
    )


@mcp.tool()
def env_reset_hmi(request: ResetHmiRequest) -> ResetHmiResult:
    """Wake the HMI, dismiss the keyguard and return to the launcher.

    Use this between test scenarios to get a clean starting screen. Set
    stop_foreground_app to true when the app under test must be restarted rather
    than merely backgrounded.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    foreground_package = android.get_foreground_application(device.serial).package

    android.reset_to_home(
        device.serial,
        stop_package=foreground_package if request.stop_foreground_app else None,
    )

    return ResetHmiResult(
        success=True,
        action="reset_hmi",
        device_id=device.serial,
        message="HMI returned to the launcher.",
        foreground_package=foreground_package,
    )


@mcp.tool()
def env_reboot_hmi(request: RebootHmiRequest) -> RebootHmiResult:
    """Reboot the HMI and optionally wait until Android finishes booting.

    The wait uses sys.boot_completed, so a successful result means the device is
    ready for the next tool call rather than merely reattached to ADB.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    adb.run(["reboot"], serial=device.serial, timeout=15)

    if not request.wait:
        return RebootHmiResult(
            success=True,
            action="reboot_hmi",
            device_id=device.serial,
            message="Reboot command sent; wait was disabled.",
            ready=False,
            waited_seconds=None,
        )

    waited = adb.wait_for_boot(
        device.serial,
        request.timeout_s,
        require_reboot=True,
    )
    return RebootHmiResult(
        success=waited is not None,
        action="reboot_hmi",
        device_id=device.serial,
        message=(
            "HMI rebooted and Android finished booting."
            if waited is not None
            else "HMI did not finish booting before the timeout."
        ),
        ready=waited is not None,
        waited_seconds=waited,
    )
