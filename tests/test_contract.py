"""Tests for contract validation and probe-only adapter configuration."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from aata_mcp.adapters.emulator import _load_external_devices
from aata_mcp.contract.models import (
    Capability,
    Device,
    DeviceKind,
    DeviceStatus,
    ResolvedScreen,
    Screen,
    VehicleSignal,
)


def test_screen_rejects_impossible_geometry() -> None:
    with pytest.raises(ValidationError):
        Screen(id="main", label="Main", width=0, height=720)
    with pytest.raises(ValidationError):
        Screen(id="main", label="Main", width=1280, height=720, rotation_degrees=45)  # type: ignore[arg-type]


def test_vehicle_signal_rejects_invented_access_mode() -> None:
    with pytest.raises(ValidationError):
        VehicleSignal(
            name="HVAC_FAN_SPEED",
            id=1,
            access="everything",  # type: ignore[arg-type]
            change_mode="on_change",
        )


def test_device_rejects_blank_id_and_dedupes_capabilities() -> None:
    with pytest.raises(ValidationError):
        Device(
            id="",
            kind=DeviceKind.HEAD_UNIT,
            label="Head unit",
            status=DeviceStatus.READY,
            capabilities=[Capability.SCREEN],
        )

    device = Device(
        id="head-unit",
        kind=DeviceKind.HEAD_UNIT,
        label="Head unit",
        status=DeviceStatus.READY,
        capabilities=[Capability.SCREEN, Capability.SCREEN, Capability.TOUCH],
    )
    assert device.capabilities == [Capability.SCREEN, Capability.TOUCH]


def test_resolved_screen_rejects_empty_ids() -> None:
    with pytest.raises(ValueError, match="requires a device id"):
        ResolvedScreen("", "main")


def test_no_external_devices_are_invented_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AATA_EXTERNAL_DEVICES", raising=False)
    assert _load_external_devices() == []
