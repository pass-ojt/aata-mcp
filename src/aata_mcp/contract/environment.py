"""The protocol every testing environment must implement.

The tools only depend on this protocol. Adapters translate it to their own
technology: the current one drives Android Studio emulators over adb, but a
real bench or another simulator can implement the same methods.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from aata_mcp.contract.models import (
    Connection,
    EnvironmentStatus,
    RebootResult,
    ResolvedScreen,
    RotateDirection,
    Scalar,
    ScreenCapture,
    ScreenRecording,
    ScreenRef,
    ScreenText,
    ScrollDirection,
    VehicleSignalList,
    VehicleSignalValue,
    VehicleSignalValues,
)


@runtime_checkable
class Environment(Protocol):
    """Contract between tester tools and a testing environment.

    Device and screen ids are assigned by the environment and stay stable for
    the lifetime of the adapter. Omitting an id selects the environment
    default: the head unit for ``device_id`` and its primary screen for
    ``screen_id``.

    Every method raises a subclass of
    :class:`aata_mcp.contract.errors.EnvironmentError` with an agent-facing
    message when it cannot complete.
    """

    # -- discovery ---------------------------------------------------------

    def inspect(self) -> EnvironmentStatus:
        """Return devices, screens, controls and vehicle availability."""

    # -- observation -------------------------------------------------------

    def capture_screen(self, ref: ScreenRef) -> ScreenCapture:
        """Capture a screen as a PNG artifact."""

    def read_screen_text(self, ref: ScreenRef) -> ScreenText:
        """Read visible text and its pixel regions from a screen."""

    def record_screen(self, ref: ScreenRef, duration_s: int) -> ScreenRecording:
        """Record a screen for a number of seconds."""

    # -- touch input -------------------------------------------------------

    def tap(self, ref: ScreenRef, x: int, y: int) -> ResolvedScreen:
        """Touch one point on a screen and return the resolved screen."""

    def long_press(
        self, ref: ScreenRef, x: int, y: int, duration_ms: int
    ) -> ResolvedScreen:
        """Touch one point and hold it, and return the resolved screen."""

    def swipe(
        self,
        ref: ScreenRef,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        duration_ms: int,
    ) -> ResolvedScreen:
        """Drag across a screen from one point to another."""

    def scroll(
        self,
        ref: ScreenRef,
        direction: ScrollDirection,
        distance: float,
        duration_ms: int,
    ) -> ResolvedScreen:
        """Scroll a screen in a finger-travel direction."""

    def type_text(self, ref: ScreenRef, text: str) -> ResolvedScreen:
        """Type into the focused text field of a screen."""

    # -- physical controls -------------------------------------------------

    def press_control(
        self, device_id: str | None, control_id: str, hold: bool = False
    ) -> str:
        """Press a physical control and return the resolved device id."""

    def rotate_control(
        self,
        device_id: str | None,
        control_id: str,
        direction: RotateDirection,
        steps: int,
    ) -> str:
        """Rotate a physical rotary control and return the resolved device id."""

    # -- lifecycle ---------------------------------------------------------

    def reset_device(self, device_id: str | None) -> str:
        """Wake, unlock and return a device to its home screen."""

    def reboot_device(
        self, device_id: str | None, wait: bool, timeout_s: int
    ) -> RebootResult:
        """Restart a device, optionally waiting for boot completion."""

    # -- physical connections ---------------------------------------------

    def connect_device(
        self, device_id: str, host_id: str | None, port: str | None
    ) -> Connection:
        """Attach an external device to a host device."""

    def disconnect_device(self, device_id: str) -> Connection:
        """Detach an external device from its host device."""

    # -- vehicle -----------------------------------------------------------

    def list_vehicle_signals(
        self, name_contains: str | None, writable_only: bool, limit: int
    ) -> VehicleSignalList:
        """List the vehicle signal catalogue."""

    def read_vehicle_signal(self, name: str, area: int | None) -> VehicleSignalValues:
        """Read one vehicle signal, for one area or all areas."""

    def set_vehicle_signal(
        self, name: str, area: int, value: Scalar
    ) -> VehicleSignalValue:
        """Persist a vehicle signal value and return the applied value."""

    def emit_vehicle_signal(self, name: str, area: int, value: Scalar) -> None:
        """Fire a transient vehicle event without persisting it."""
