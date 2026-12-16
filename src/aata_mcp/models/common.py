"""Models shared by several tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DeviceTarget(BaseModel):
    """Selects one device in the testing environment."""

    device_id: str | None = Field(
        default=None,
        description=(
            "Id of the device to act on, as reported by inspect_environment "
            "(for example 'head-unit' or 'phone-1'). "
            "Defaults to the head unit when omitted."
        ),
    )


class ScreenTarget(DeviceTarget):
    """Selects one screen of one device."""

    screen_id: str | None = Field(
        default=None,
        description=(
            "Id of the screen to act on, as reported by inspect_environment "
            "(for example 'main' or 'display-2'). "
            "Defaults to the device's primary screen when omitted."
        ),
    )


class ActionOutcome(BaseModel):
    """Result of an interaction with a device."""

    action: str = Field(description="Action that was performed.")
    device_id: str = Field(description="Device that was acted on.")
    screen_id: str | None = Field(
        default=None,
        description="Screen that was acted on, when the action targets one.",
    )
    message: str = Field(description="Short human-readable result.")
