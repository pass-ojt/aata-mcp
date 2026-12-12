"""Models for inspecting and managing the testing environment."""

from pydantic import BaseModel, Field

from aata_mcp.models.common import ActionResult, DeviceInfo, DeviceRequest, DeviceRole
from aata_mcp.models.ui import ApplicationStatus, SystemStatus


class ListDevicesRequest(BaseModel):
    """Filter the devices attached to ADB."""

    role: DeviceRole | None = Field(
        default=None,
        description="Optional role filter: 'hmi' or 'smartphone'. Omit to list every device.",
    )


class EnvironmentStatus(BaseModel):
    """Overview of the whole simulated testing environment."""

    devices: list[DeviceInfo] = Field(description="All devices known to ADB.")
    hmi: DeviceInfo | None = Field(
        default=None, description="First automotive device, if any."
    )
    smartphones: list[DeviceInfo] = Field(
        description="Connected non-automotive devices."
    )
    other_devices: list[DeviceInfo] = Field(
        description="Offline or otherwise unusable devices."
    )
    hmi_system: SystemStatus | None = Field(
        default=None, description="System state of the HMI."
    )
    hmi_application: ApplicationStatus | None = Field(
        default=None,
        description="Foreground application on the HMI.",
    )
    vehicle_hal_ready: bool = Field(
        default=False,
        description="True when CarService can answer VHAL property queries.",
    )
    summary: str = Field(description="Short human-readable summary of the environment.")


class ResetHmiRequest(DeviceRequest):
    """Reset the HMI to a neutral state."""

    stop_foreground_app: bool = Field(
        default=False,
        description="Also force-stop the foreground app before returning to the launcher.",
    )


class ResetHmiResult(ActionResult):
    """Result of resetting the HMI."""

    foreground_package: str | None = Field(
        default=None,
        description="Foreground package before the reset, when it could be determined.",
    )


class RebootHmiRequest(DeviceRequest):
    """Reboot the HMI device."""

    wait: bool = Field(
        default=True,
        description="Wait until Android reports boot_completed before returning.",
    )
    timeout_s: int = Field(
        default=180,
        ge=10,
        le=600,
        description="Maximum time to wait for the reboot when wait is true.",
    )


class RebootHmiResult(ActionResult):
    """Result of rebooting the HMI."""

    ready: bool = Field(
        description="True when the device was reachable and boot completed."
    )
    waited_seconds: float | None = Field(
        default=None,
        description="Time spent waiting for boot_completed, or null when wait was false.",
    )
