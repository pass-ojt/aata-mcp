"""Inputs for environment and device-lifecycle tools."""

from __future__ import annotations

from pydantic import BaseModel, Field

from aata_mcp.models.common import DeviceTarget


class ResetDeviceRequest(DeviceTarget):
    """Return a device to a neutral starting state."""


class RebootDeviceRequest(DeviceTarget):
    """Restart a device."""

    wait: bool = Field(
        default=True,
        description=(
            "Wait until the device finishes booting before returning. "
            "Disable only when the next step does not need the device."
        ),
    )
    timeout_s: int = Field(
        default=180,
        ge=10,
        le=600,
        description="Maximum time to wait for boot when wait is true.",
    )


class ConnectDeviceRequest(BaseModel):
    """Attach an external device to a host device."""

    device_id: str = Field(
        min_length=1,
        description=(
            "Id of the external device to attach, as reported by "
            "inspect_environment (for example 'usb-1')."
        ),
    )
    host_id: str | None = Field(
        default=None,
        description=("Id of the device to attach it to. Omit to use the head unit."),
    )
    port: str | None = Field(
        default=None,
        description=(
            "Physical port to use, when the host reports named ports. "
            "Omit to let the environment choose."
        ),
    )


class DisconnectDeviceRequest(BaseModel):
    """Detach an external device from its host."""

    device_id: str = Field(
        min_length=1,
        description=(
            "Id of the external device to detach, as reported by inspect_environment."
        ),
    )
