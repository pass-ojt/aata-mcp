"""Adapter that drives the Android Studio emulated bench over adb.

The adapter owns every adb call, device classification, semantic ids and output
parsing. The rest of the project only sees the environment contract.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import struct
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Final

from pydantic import BaseModel, Field

from aata_mcp.adapters import adb
from aata_mcp.adapters.adb import AdbError
from aata_mcp.artifacts import artifact_path
from aata_mcp.contract.environment import Environment
from aata_mcp.contract.errors import (
    ActionFailed,
    DeviceNotFound,
    DeviceNotReady,
    UnsupportedCapability,
)
from aata_mcp.contract.models import (
    Capability,
    Connection,
    ConnectionStatus,
    Control,
    ControlKind,
    Device,
    DeviceKind,
    DeviceStatus,
    EnvironmentStatus,
    RebootResult,
    ResolvedScreen,
    RotateDirection,
    Scalar,
    Screen,
    ScreenCapture,
    ScreenRecording,
    ScreenRef,
    ScreenText,
    ScrollDirection,
    TextBlock,
    VehicleArea,
    VehicleSignal,
    VehicleSignalList,
    VehicleSignalValue,
    VehicleSignalValues,
    VehicleStatus,
)

# ---------------------------------------------------------------------------
# Bench configuration and static knowledge about device kinds
# ---------------------------------------------------------------------------

_PROPS: Final = (
    "ro.product.model",
    "ro.product.name",
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.characteristics",
    "sys.boot_completed",
)

_DEFAULT_EXTERNAL_DEVICES: Final = (
    {"id": "usb-1", "kind": "usb_storage", "label": "USB flash drive"},
    {"id": "ipod-1", "kind": "media_player", "label": "Portable media player"},
)

_CONTROL_KEYS: Final[dict[str, str]] = {
    "power": "KEYCODE_POWER",
    "home": "KEYCODE_HOME",
    "back": "KEYCODE_BACK",
    "volume_up": "KEYCODE_VOLUME_UP",
    "volume_down": "KEYCODE_VOLUME_DOWN",
    "mute": "KEYCODE_VOLUME_MUTE",
    "media_play_pause": "KEYCODE_MEDIA_PLAY_PAUSE",
    "media_next": "KEYCODE_MEDIA_NEXT",
    "media_previous": "KEYCODE_MEDIA_PREVIOUS",
}

_HEAD_UNIT_CONTROLS: Final = (
    Control(id="power", label="Power button", kind=ControlKind.BUTTON),
    Control(id="home", label="Home button", kind=ControlKind.BUTTON),
    Control(id="back", label="Back button", kind=ControlKind.BUTTON),
    Control(id="volume_up", label="Volume up", kind=ControlKind.BUTTON),
    Control(id="volume_down", label="Volume down", kind=ControlKind.BUTTON),
    Control(id="mute", label="Mute", kind=ControlKind.BUTTON),
    Control(
        id="media_play_pause", label="Play or pause media", kind=ControlKind.BUTTON
    ),
    Control(id="media_next", label="Next track", kind=ControlKind.BUTTON),
    Control(id="media_previous", label="Previous track", kind=ControlKind.BUTTON),
    Control(id="rotary", label="Rotary controller", kind=ControlKind.ROTARY),
)

_PHONE_CONTROLS: Final = (
    Control(id="power", label="Power button", kind=ControlKind.BUTTON),
    Control(id="home", label="Home button", kind=ControlKind.BUTTON),
    Control(id="back", label="Back button", kind=ControlKind.BUTTON),
    Control(id="volume_up", label="Volume up", kind=ControlKind.BUTTON),
    Control(id="volume_down", label="Volume down", kind=ControlKind.BUTTON),
    Control(id="mute", label="Mute", kind=ControlKind.BUTTON),
)

# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

_BOUNDS_RE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
_DISPLAY_LABEL_RE = re.compile(r'DisplayDeviceInfo\{"(?P<label>[^"]*)"')
_DISPLAY_SIZE_RE = re.compile(r"(?P<width>\d+) x (?P<height>\d+)")
_DISPLAY_ID_RE = re.compile(r"displayId (?P<display>\d+)")
_DISPLAY_ROTATION_RE = re.compile(r"rotation (-?\d+)")
_SCREEN_ID_RE = re.compile(r"display-(\d+)")
_SIGNAL_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
_SIGNAL_ID_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|\d+)$")
_SIGNAL_VALUE_RE = re.compile(
    r"HalPropValue\{Property ID: (?P<name>[A-Za-z0-9_]+)\((?P<id>0x[0-9a-fA-F]+)\), "
    r"Area ID: (?P<area>[A-Za-z0-9_]+)\((?P<area_id>0x[0-9a-fA-F]+|\d+)\), "
    r"ElapsedRealtimeNanos: (?P<timestamp>\d+), "
    r"Status: (?P<status>[A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\), "
    r"Value: (?P<value>.*)\}"
)
_UNIT_VALUE_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)\s+([A-Za-z0-9_/]+)")
_ENUM_VALUE_RE = re.compile(r"([A-Za-z0-9_]+)\((?:0x[0-9a-fA-F]+|-?\d+)\)")


def _parse_displays(output: str) -> list[Screen]:
    screens: list[Screen] = []
    seen: set[int] = set()

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line.startswith("DisplayDeviceInfo{") or "type VIRTUAL" in line:
            continue

        label_match = _DISPLAY_LABEL_RE.search(line)
        size_match = _DISPLAY_SIZE_RE.search(line)
        id_match = _DISPLAY_ID_RE.search(line)
        if size_match is None or id_match is None:
            continue

        display_id = int(id_match.group("display"))
        if display_id in seen:
            continue
        seen.add(display_id)

        rotation_match = _DISPLAY_ROTATION_RE.search(line)
        screens.append(
            Screen(
                id="main" if display_id == 0 else f"display-{display_id}",
                label=(
                    label_match.group("label")
                    if label_match and label_match.group("label")
                    else f"Display {display_id}"
                ),
                width=int(size_match.group("width")),
                height=int(size_match.group("height")),
                rotation=int(rotation_match.group(1)) if rotation_match else 0,
                primary=display_id == 0,
            )
        )

    screens.sort(key=lambda screen: (not screen.primary, screen.id))
    return screens


def _parse_text_blocks(root: ET.Element) -> list[TextBlock]:
    blocks: list[TextBlock] = []
    seen: set[tuple[str, int, int, int, int]] = set()

    for node in root.iter("node"):
        if node.get("displayed") == "false":
            continue

        match = _BOUNDS_RE.fullmatch((node.get("bounds") or "").strip())
        if match is None:
            continue
        x1, y1, x2, y2 = (int(value) for value in match.groups())
        if x2 <= x1 or y2 <= y1:
            continue

        labels: list[str] = []
        for attribute in ("text", "content-desc"):
            value = (node.get(attribute) or "").strip()
            if value and value not in labels:
                labels.append(value)

        for label in labels:
            key = (label, x1, y1, x2 - x1, y2 - y1)
            if key in seen:
                continue
            seen.add(key)
            blocks.append(
                TextBlock(
                    text=label,
                    x=x1,
                    y=y1,
                    width=x2 - x1,
                    height=y2 - y1,
                )
            )

    return blocks


@dataclass(slots=True)
class _SignalBuilder:
    """Mutable state while parsing one property block."""

    name: str
    identifier: int
    group: str = ""
    value_type: str = ""
    access: str = ""
    change_mode: str = ""
    areas: list[VehicleArea] = field(default_factory=list)
    allowed_values: list[int] = field(default_factory=list)

    def build(self) -> VehicleSignal:
        return VehicleSignal(
            name=self.name,
            id=self.identifier,
            group=self.group,
            value_type=self.value_type,
            access=self.access,
            change_mode=self.change_mode,
            areas=self.areas,
            allowed_values=self.allowed_values,
        )


def _parse_signal_configs(output: str) -> list[VehicleSignal]:
    signals: list[VehicleSignal] = []
    current: _SignalBuilder | None = None

    def finish() -> None:
        if current is not None:
            signals.append(current.build())

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("Property:"):
            finish()
            header = line.removeprefix("Property:").strip()
            match = re.match(
                r"([A-Za-z0-9_]+)\((0x[0-9a-fA-F]+)\)(?:,\s*(.*))?", header
            )
            if match is None:
                current = None
                continue

            name, identifier, rest = match.groups()
            fields = {
                key: value.split("(", 1)[0].strip()
                for key, value in re.findall(r"([A-Za-z0-9_]+):([^,]+)", rest or "")
            }
            header_config = re.search(r"configArray:\[([^\]]*)\]", header)
            current = _SignalBuilder(
                name=name,
                identifier=int(identifier, 16),
                group=fields.get("group", ""),
                value_type=fields.get("valueType", ""),
                access=fields.get("access", ""),
                change_mode=fields.get("changeMode", ""),
                allowed_values=[
                    int(item.strip())
                    for item in (header_config.group(1) if header_config else "").split(
                        ","
                    )
                    if re.fullmatch(r"-?\d+", item.strip())
                ],
            )
            continue

        if current is None:
            continue

        if line.startswith("access:"):
            access_match = re.search(r"access:([A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\)", line)
            change_match = re.search(
                r"changeMode:([A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\)", line
            )
            config_match = re.search(r"configArray:\[([^\]]*)\]", line)
            current.access = access_match.group(1) if access_match else ""
            current.change_mode = change_match.group(1) if change_match else ""
            current.allowed_values = [
                int(item.strip())
                for item in (config_match.group(1) if config_match else "").split(",")
                if re.fullmatch(r"-?\d+", item.strip())
            ]
            continue

        if line.startswith("areaId:"):
            area_match = re.match(
                r"areaId:([A-Za-z0-9_]+)\((0x[0-9a-fA-F]+|\d+)\), "
                r"access:([A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\)",
                line,
            )
            if area_match is not None:
                area_name, area_id, access = area_match.groups()
                current.areas.append(
                    VehicleArea(
                        id=int(area_id, 0),
                        name=area_name,
                        access=access,
                    )
                )

    finish()
    return signals


def _parse_signal_value(raw_value: str) -> tuple[Scalar, str | None]:
    raw = raw_value.strip()
    if not raw:
        return "", None

    if raw.upper() in {"TRUE", "FALSE"}:
        return raw.upper() == "TRUE", None

    unit_match = _UNIT_VALUE_RE.fullmatch(raw)
    if unit_match is not None:
        number, unit = unit_match.groups()
        value: Scalar = float(number) if "." in number else int(number)
        return value, unit

    if re.fullmatch(r"[+-]?\d+", raw):
        return int(raw), None
    if re.fullmatch(r"[+-]?\d+\.\d+", raw):
        return float(raw), None

    enum_match = _ENUM_VALUE_RE.fullmatch(raw)
    if enum_match is not None:
        return enum_match.group(1), None

    return raw, None


def _parse_signal_values(output: str) -> list[VehicleSignalValue]:
    values: list[VehicleSignalValue] = []
    for line in output.splitlines():
        match = _SIGNAL_VALUE_RE.search(line.strip())
        if match is None:
            continue

        value, unit = _parse_signal_value(match.group("value"))
        values.append(
            VehicleSignalValue(
                name=match.group("name"),
                id=int(match.group("id"), 16),
                area=int(match.group("area_id"), 0),
                area_name=match.group("area"),
                status=match.group("status"),
                value=value,
                unit=unit,
            )
        )
    return values


def _safe_signal(value: str) -> str:
    name = value.strip()
    if not (_SIGNAL_NAME_RE.fullmatch(name) or _SIGNAL_ID_RE.fullmatch(name)):
        raise ActionFailed(
            f"Invalid vehicle signal {value!r}. "
            "Use a SCREAMING_SNAKE_CASE name or a numeric id."
        )
    return name


def _format_scalar(value: Scalar) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _display_id(screen_id: str | None) -> int:
    if screen_id in (None, "", "main"):
        return 0

    match = _SCREEN_ID_RE.fullmatch(screen_id)
    if match is None:
        raise DeviceNotFound(
            f"Unknown screen id {screen_id!r}. Use inspect_environment to list "
            "the screen ids of the device."
        )
    return int(match.group(1))


def _input(display: int, command: str) -> str:
    prefix = f"input -d {display}" if display else "input"
    return f"{prefix} {command}"


def _failure(action: str, device_id: str | None = None) -> ActionFailed:
    """Build an agent-facing failure for a transport-level problem."""

    target = f" on '{device_id}'" if device_id else ""
    hint = (
        "Check that the device is still connected and try again."
        if device_id
        else "Check that the testing bench is running and try again."
    )
    return ActionFailed(f"Could not {action}{target}. {hint}")


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------


class ExternalDeviceConfig(BaseModel):
    """An external device declared in the bench inventory."""

    id: str = Field(min_length=1)
    kind: DeviceKind
    label: str = Field(min_length=1)
    connected_to: str | None = None
    port: str | None = None


def _load_external_devices() -> list[ExternalDeviceConfig]:
    raw = os.getenv("AATA_EXTERNAL_DEVICES")
    payload = _DEFAULT_EXTERNAL_DEVICES if raw is None else json.loads(raw or "[]")
    return [ExternalDeviceConfig.model_validate(item) for item in payload]


@dataclass(frozen=True, slots=True)
class _AndroidDevice:
    id: str
    serial: str
    kind: DeviceKind
    state: str
    boot_completed: bool
    model: str | None


class EmulatorEnvironment(Environment):
    """Environment contract implemented on top of Android Studio emulators."""

    def __init__(
        self, external_devices: list[ExternalDeviceConfig] | None = None
    ) -> None:
        self._external = (
            external_devices
            if external_devices is not None
            else _load_external_devices()
        )

    # -- discovery ---------------------------------------------------------

    def inspect(self) -> EnvironmentStatus:
        android_devices = self._android_devices()
        devices = [self._to_device(device) for device in android_devices]
        devices.extend(self._external_device(config) for config in self._external)

        head_unit = next(
            (
                device
                for device in android_devices
                if device.kind == DeviceKind.HEAD_UNIT
            ),
            None,
        )
        vehicle = self._vehicle_status(head_unit)
        return EnvironmentStatus(
            devices=devices,
            vehicle=vehicle,
            summary=self._summary(devices, vehicle),
        )

    # -- observation -------------------------------------------------------

    def capture_screen(self, ref: ScreenRef) -> ScreenCapture:
        device = self._resolve(ref.device_id, Capability.SCREEN)
        screen_id = self._screen_id(device, ref.screen_id)
        display = _display_id(screen_id)

        args = ["screencap", "-p"]
        if display:
            args.extend(["-d", str(display)])
        data = self._exec_out(device, args, "capture the screen", timeout=30)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ActionFailed(
                "The device returned an unreadable screen image. "
                "Try capture_screen again or reset the device."
            )

        width, height = _png_size(data)
        path = artifact_path("screenshots", f"{device.id}_{screen_id}", ".png")
        path.write_bytes(data)
        return ScreenCapture(
            device_id=device.id,
            screen_id=screen_id,
            width=width,
            height=height,
            path=str(path),
        )

    def read_screen_text(self, ref: ScreenRef) -> ScreenText:
        device = self._resolve(ref.device_id, Capability.SCREEN)
        screen_id = self._screen_id(device, ref.screen_id)
        if _display_id(screen_id) != 0:
            raise UnsupportedCapability(
                "This environment can only read text from the main screen. "
                "Capture the screen and read the image instead."
            )

        remote = f"/sdcard/aata_ui_{time.time_ns()}.xml"
        self._shell(device, f"uiautomator dump {remote}", "read the screen", timeout=30)
        try:
            xml_text = self._shell(
                device, f"cat {remote}", "read the screen", timeout=30
            )
        finally:
            try:
                adb.shell(device.serial, f"rm -f {remote}")
            except AdbError:
                pass

        if not xml_text.startswith("<?xml") and not xml_text.startswith("<hierarchy"):
            raise ActionFailed(
                "The device did not return readable screen content. "
                "Capture the screen instead."
            )

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise ActionFailed(
                "The device returned unreadable screen content. "
                "Capture the screen and read the image instead."
            ) from exc
        width, height = self._screen_size(device, screen_id)
        return ScreenText(
            device_id=device.id,
            screen_id=screen_id,
            width=width,
            height=height,
            blocks=_parse_text_blocks(root),
        )

    def record_screen(self, ref: ScreenRef, duration_s: int) -> ScreenRecording:
        device = self._resolve(ref.device_id, Capability.SCREEN_RECORDING)
        screen_id = self._screen_id(device, ref.screen_id)
        display = _display_id(screen_id)
        remote = f"/sdcard/aata_record_{time.time_ns()}.mp4"

        args = ["screenrecord", "--time-limit", str(duration_s)]
        if display:
            args.extend(["--display-id", str(display)])
        args.append(remote)

        self._shell(
            device,
            " ".join(args),
            "record the screen",
            timeout=duration_s + 30,
        )
        path = artifact_path("videos", f"{device.id}_{screen_id}", ".mp4")
        try:
            self._pull(device, remote, str(path), "save the screen recording")
        finally:
            try:
                adb.shell(device.serial, f"rm -f {remote}")
            except AdbError:
                pass

        return ScreenRecording(
            device_id=device.id,
            screen_id=screen_id,
            duration_s=duration_s,
            size_bytes=path.stat().st_size,
            path=str(path),
        )

    # -- touch input -------------------------------------------------------

    def tap(self, ref: ScreenRef, x: int, y: int) -> ResolvedScreen:
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen_id = self._screen_id(device, ref.screen_id)
        self._shell(
            device,
            _input(_display_id(screen_id), f"tap {x} {y}"),
            f"tap ({x}, {y})",
        )
        return ResolvedScreen(device.id, screen_id)

    def long_press(
        self, ref: ScreenRef, x: int, y: int, duration_ms: int
    ) -> ResolvedScreen:
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen_id = self._screen_id(device, ref.screen_id)
        self._shell(
            device,
            _input(
                _display_id(screen_id),
                f"swipe {x} {y} {x} {y} {duration_ms}",
            ),
            f"hold ({x}, {y})",
        )
        return ResolvedScreen(device.id, screen_id)

    def swipe(
        self,
        ref: ScreenRef,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        duration_ms: int,
    ) -> ResolvedScreen:
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen_id = self._screen_id(device, ref.screen_id)
        self._shell(
            device,
            _input(
                _display_id(screen_id),
                f"swipe {from_x} {from_y} {to_x} {to_y} {duration_ms}",
            ),
            "swipe the screen",
        )
        return ResolvedScreen(device.id, screen_id)

    def scroll(
        self,
        ref: ScreenRef,
        direction: ScrollDirection,
        distance: float,
        duration_ms: int,
    ) -> ResolvedScreen:
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen_id = self._screen_id(device, ref.screen_id)
        display = _display_id(screen_id)
        width, height = self._screen_size(device, screen_id)
        if width <= 0 or height <= 0:
            raise ActionFailed("The device did not report a usable screen size.")

        center_x, center_y = width // 2, height // 2
        span_x = max(1, int((width - 2 * width * 0.1) * distance / 2))
        span_y = max(1, int((height - 2 * height * 0.1) * distance / 2))

        if direction == ScrollDirection.UP:
            gesture = (center_x, center_y + span_y, center_x, center_y - span_y)
        elif direction == ScrollDirection.DOWN:
            gesture = (center_x, center_y - span_y, center_x, center_y + span_y)
        elif direction == ScrollDirection.LEFT:
            gesture = (center_x + span_x, center_y, center_x - span_x, center_y)
        else:
            gesture = (center_x - span_x, center_y, center_x + span_x, center_y)

        from_x, from_y, to_x, to_y = gesture
        self._shell(
            device,
            _input(
                display,
                f"swipe {from_x} {from_y} {to_x} {to_y} {duration_ms}",
            ),
            "scroll the screen",
        )
        return ResolvedScreen(device.id, screen_id)

    def type_text(self, ref: ScreenRef, text: str) -> ResolvedScreen:
        device = self._resolve(ref.device_id, Capability.TEXT_INPUT)
        screen_id = self._screen_id(device, ref.screen_id)
        if "\n" in text or "\r" in text:
            raise ActionFailed("Typing text does not support newlines.")
        encoded = text.replace(" ", "%s")
        self._shell(
            device,
            _input(_display_id(screen_id), f"text {shlex.quote(encoded)}"),
            "type the text",
        )
        return ResolvedScreen(device.id, screen_id)

    # -- physical controls -------------------------------------------------

    def press_control(
        self, device_id: str | None, control_id: str, hold: bool = False
    ) -> str:
        device = self._resolve(device_id, Capability.PHYSICAL_CONTROLS)
        control = self._control(device, control_id)

        if control.kind == ControlKind.ROTARY:
            key = "KEYCODE_DPAD_CENTER"
        else:
            mapped = _CONTROL_KEYS.get(control.id)
            if mapped is None:
                raise UnsupportedCapability(
                    f"The '{control.id}' control cannot be pressed in this environment."
                )
            key = mapped

        flag = "--longpress " if hold else ""
        self._shell(
            device, f"input keyevent {flag}{key}", f"press the '{control.id}' control"
        )
        return device.id

    def rotate_control(
        self,
        device_id: str | None,
        control_id: str,
        direction: RotateDirection,
        steps: int,
    ) -> str:
        device = self._resolve(device_id, Capability.ROTARY_CONTROL)
        control = self._control(device, control_id)
        if control.kind != ControlKind.ROTARY:
            raise UnsupportedCapability(
                f"The '{control.id}' control is a button, not a rotary control."
            )

        signed_steps = steps if direction == RotateDirection.NEXT else -steps
        self._shell(
            device,
            f"input scroll --axis SCROLL,{signed_steps}",
            f"turn the '{control.id}' control",
        )
        return device.id

    # -- lifecycle ---------------------------------------------------------

    def reset_device(self, device_id: str | None) -> str:
        device = self._resolve(device_id)
        self._shell(device, "input keyevent KEYCODE_WAKEUP", "wake the device")
        try:
            adb.shell(device.serial, "wm dismiss-keyguard")
        except AdbError:
            pass
        self._shell(
            device,
            "input keyevent KEYCODE_HOME",
            "return the device to its home screen",
        )
        return device.id

    def reboot_device(
        self, device_id: str | None, wait: bool, timeout_s: int
    ) -> RebootResult:
        device = self._resolve(device_id)
        self._run(device, ["reboot"], "restart the device", timeout=15)

        if not wait:
            return RebootResult(
                device_id=device.id,
                ready=False,
                waited_seconds=None,
                message="Restart requested; the tool did not wait for boot.",
            )

        waited = adb.wait_for_boot(device.serial, float(timeout_s), require_reboot=True)
        return RebootResult(
            device_id=device.id,
            ready=waited is not None,
            waited_seconds=waited,
            message=(
                "The device restarted and finished booting."
                if waited is not None
                else "The device did not finish booting before the timeout."
            ),
        )

    # -- physical connections ---------------------------------------------

    def connect_device(
        self, device_id: str, host_id: str | None, port: str | None
    ) -> Connection:
        self._external_config(device_id)
        raise UnsupportedCapability(
            f"Attaching '{device_id}' to a host is not emulated in this environment. "
            "The device is listed so scenarios can plan around it, but the physical "
            "connection cannot be changed yet."
        )

    def disconnect_device(self, device_id: str) -> Connection:
        self._external_config(device_id)
        raise UnsupportedCapability(
            f"Detaching '{device_id}' is not emulated in this environment. "
            "The physical connection cannot be changed yet."
        )

    # -- vehicle -----------------------------------------------------------

    def list_vehicle_signals(
        self, name_contains: str | None, writable_only: bool, limit: int
    ) -> VehicleSignalList:
        device = self._resolve(None)
        output = self._shell(
            device,
            "cmd car_service get-carpropertyconfig",
            "list the vehicle signals",
            timeout=30,
        )
        if "Property:" not in output:
            raise ActionFailed(
                "The vehicle did not report its signal catalogue. "
                "Check that CarService is running on the head unit."
            )

        needle = (name_contains or "").casefold()
        matched = [
            signal
            for signal in _parse_signal_configs(output)
            if (not needle or needle in signal.name.casefold())
            and (not writable_only or "WRITE" in signal.access)
        ]
        total = len(matched)
        return VehicleSignalList(
            signals=matched[:limit],
            total=total,
            truncated=total > limit,
        )

    def read_vehicle_signal(self, name: str, area: int | None) -> VehicleSignalValues:
        device = self._resolve(None)
        signal = _safe_signal(name)
        command = f"cmd car_service get-property-value {signal}"
        if area is not None:
            command += f" {area}"

        output = self._shell(device, command, f"read the {signal} signal")
        values = _parse_signal_values(output)
        if not values:
            raise ActionFailed(
                f"The vehicle did not report a value for {signal}. "
                "Use list_vehicle_signals to check the name and area."
            )
        return VehicleSignalValues(name=signal, values=values)

    def set_vehicle_signal(
        self, name: str, area: int, value: Scalar
    ) -> VehicleSignalValue:
        device = self._resolve(None)
        signal = _safe_signal(name)
        requested = _format_scalar(value)

        output = self._shell(
            device,
            "cmd car_service set-property-value "
            f"{signal} {area} {shlex.quote(requested)}",
            f"set the {signal} signal",
        )
        if "successfully" not in output.casefold():
            raise ActionFailed(
                f"The vehicle refused the new value for {signal}. "
                "Use list_vehicle_signals to check that it is writable and that "
                "the value is in range."
            )

        read_back = self._shell(
            device,
            f"cmd car_service get-property-value {signal} {area}",
            f"read back the {signal} signal",
        )
        applied = next(
            (item for item in _parse_signal_values(read_back) if item.area == area),
            None,
        )
        if applied is None:
            raise ActionFailed(
                f"{signal} was written but the value could not be read back."
            )
        return applied

    def emit_vehicle_signal(self, name: str, area: int, value: Scalar) -> None:
        device = self._resolve(None)
        signal = _safe_signal(name)
        self._shell(
            device,
            "cmd car_service inject-vhal-event "
            f"{signal} {area} {shlex.quote(_format_scalar(value))}",
            f"emit the {signal} signal",
        )

    # -- internals ---------------------------------------------------------

    @staticmethod
    def _shell(
        device: _AndroidDevice,
        command: str,
        action: str,
        *,
        timeout: float = adb.DEFAULT_TIMEOUT,
    ) -> str:
        """Run a device shell command, hiding transport details from the agent."""

        try:
            return adb.shell(device.serial, command, timeout=timeout)
        except AdbError as exc:
            raise _failure(action, device.id) from exc

    @staticmethod
    def _exec_out(
        device: _AndroidDevice,
        args: list[str],
        action: str,
        *,
        timeout: float = adb.DEFAULT_TIMEOUT,
    ) -> bytes:
        """Run an adb exec-out command, hiding transport details."""

        try:
            return adb.exec_out(device.serial, args, timeout=timeout)
        except AdbError as exc:
            raise _failure(action, device.id) from exc

    @staticmethod
    def _pull(
        device: _AndroidDevice,
        remote: str,
        local: str,
        action: str,
        *,
        timeout: float = adb.DEFAULT_TIMEOUT,
    ) -> None:
        """Copy a device file, hiding transport details."""

        try:
            adb.pull(device.serial, remote, local, timeout=timeout)
        except AdbError as exc:
            raise _failure(action, device.id) from exc

    @staticmethod
    def _run(
        device: _AndroidDevice,
        args: list[str],
        action: str,
        *,
        timeout: float = adb.DEFAULT_TIMEOUT,
    ) -> None:
        """Run a non-shell adb command, hiding transport details."""

        try:
            adb.run(args, serial=device.serial, timeout=timeout)
        except AdbError as exc:
            raise _failure(action, device.id) from exc

    def _android_devices(self) -> list[_AndroidDevice]:
        try:
            raw_devices = sorted(adb.list_devices(), key=lambda item: item.serial)
        except AdbError as exc:
            raise _failure("list the devices on the bench") from exc

        devices: list[_AndroidDevice] = []
        counters: dict[DeviceKind, int] = {}

        for raw in raw_devices:
            props = self._read_props(raw.serial) if raw.state == "device" else {}
            characteristics = {
                item.strip()
                for item in props.get("ro.build.characteristics", "").split(",")
                if item.strip()
            }
            if raw.state != "device":
                kind = DeviceKind.UNKNOWN
            elif "automotive" in characteristics:
                kind = DeviceKind.HEAD_UNIT
            else:
                kind = DeviceKind.SMARTPHONE

            counters[kind] = counters.get(kind, 0) + 1
            devices.append(
                _AndroidDevice(
                    id=self._device_id(kind, counters[kind]),
                    serial=raw.serial,
                    kind=kind,
                    state=raw.state,
                    boot_completed=props.get("sys.boot_completed") == "1",
                    model=props.get("ro.product.model") or None,
                )
            )

        return devices

    @staticmethod
    def _device_id(kind: DeviceKind, index: int) -> str:
        if kind == DeviceKind.HEAD_UNIT:
            return "head-unit" if index == 1 else f"head-unit-{index}"
        if kind == DeviceKind.SMARTPHONE:
            return f"phone-{index}"
        return f"android-{index}"

    @staticmethod
    def _read_props(serial: str) -> dict[str, str]:
        command = "; ".join(f'echo "{name}=$(getprop {name})"' for name in _PROPS)
        try:
            output = adb.shell(serial, command, timeout=15)
        except AdbError:
            return {}

        props: dict[str, str] = {}
        for line in output.splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            props[key.strip()] = value.strip()
        return props

    def _to_device(self, device: _AndroidDevice) -> Device:
        status = self._status(device)
        screens = self._screens(device) if status == DeviceStatus.READY else []
        controls = self._controls(device.kind)
        return Device(
            id=device.id,
            kind=device.kind,
            label=device.model or self._default_label(device.kind),
            status=status,
            capabilities=self._capabilities(device.kind),
            screens=screens,
            controls=controls,
        )

    @staticmethod
    def _status(device: _AndroidDevice) -> DeviceStatus:
        if device.state == "unauthorized":
            return DeviceStatus.UNAUTHORIZED
        if device.state != "device":
            return DeviceStatus.OFFLINE
        return DeviceStatus.READY if device.boot_completed else DeviceStatus.BOOTING

    @staticmethod
    def _default_label(kind: DeviceKind) -> str:
        if kind == DeviceKind.HEAD_UNIT:
            return "Head unit"
        if kind == DeviceKind.SMARTPHONE:
            return "Smartphone"
        return "Android device"

    @staticmethod
    def _controls(kind: DeviceKind) -> list[Control]:
        if kind == DeviceKind.HEAD_UNIT:
            return list(_HEAD_UNIT_CONTROLS)
        if kind == DeviceKind.SMARTPHONE:
            return list(_PHONE_CONTROLS)
        return []

    @staticmethod
    def _capabilities(kind: DeviceKind) -> list[Capability]:
        if kind in (DeviceKind.HEAD_UNIT, DeviceKind.SMARTPHONE):
            capabilities = [
                Capability.SCREEN,
                Capability.TOUCH,
                Capability.TEXT_INPUT,
                Capability.PHYSICAL_CONTROLS,
                Capability.SCREEN_RECORDING,
            ]
            if kind == DeviceKind.HEAD_UNIT:
                capabilities.append(Capability.ROTARY_CONTROL)
            return capabilities
        if kind in (DeviceKind.USB_STORAGE, DeviceKind.MEDIA_PLAYER):
            return [Capability.CONNECTION]
        return []

    def _screens(self, device: _AndroidDevice) -> list[Screen]:
        if device.kind == DeviceKind.HEAD_UNIT:
            try:
                screens = _parse_displays(
                    adb.shell(device.serial, "dumpsys display", timeout=15)
                )
                if screens:
                    return screens
            except AdbError:
                pass

        width, height = self._screen_size(device)
        if width <= 0 or height <= 0:
            return []
        return [
            Screen(
                id="main",
                label="Main display",
                width=width,
                height=height,
                primary=True,
            )
        ]

    def _screen_size(
        self, device: _AndroidDevice, screen_id: str = "main"
    ) -> tuple[int, int]:
        if screen_id != "main":
            screen = next(
                (item for item in self._screens(device) if item.id == screen_id),
                None,
            )
            if screen is not None:
                return screen.width, screen.height

        try:
            output = adb.shell(device.serial, "wm size", timeout=10)
        except AdbError:
            return 0, 0

        match = re.search(r"Override size:\s*(\d+)x(\d+)", output)
        if match is None:
            match = re.search(r"Physical size:\s*(\d+)x(\d+)", output)
        if match is None:
            return 0, 0
        return int(match.group(1)), int(match.group(2))

    def _resolve(
        self, device_id: str | None, capability: Capability | None = None
    ) -> _AndroidDevice:
        devices = self._android_devices()

        device: _AndroidDevice | None
        if device_id is None:
            candidates = [
                item
                for item in devices
                if item.kind == DeviceKind.HEAD_UNIT
                and self._status(item) == DeviceStatus.READY
            ]
            if not candidates:
                raise DeviceNotFound(
                    "No ready head unit is present in the environment. "
                    "Use inspect_environment and pass device_id explicitly."
                )
            device = candidates[0]
        else:
            device = next((item for item in devices if item.id == device_id), None)
            if device is None:
                external = next(
                    (item for item in self._external if item.id == device_id), None
                )
                if external is not None:
                    raise UnsupportedCapability(
                        f"'{device_id}' is an external {external.kind.value} with no "
                        "screen or controls. Use inspect_environment to see its "
                        "connections."
                    )
                known_ids = [item.id for item in devices]
                known_ids.extend(item.id for item in self._external)
                known = ", ".join(known_ids) or "none"
                raise DeviceNotFound(
                    f"Unknown device '{device_id}'. Known devices: {known}."
                )

        status = self._status(device)
        if status != DeviceStatus.READY:
            raise DeviceNotReady(
                f"Device '{device.id}' is {status.value}. Wait for it to become "
                "ready or use inspect_environment to review the bench."
            )

        if capability is not None and capability not in self._capabilities(device.kind):
            raise UnsupportedCapability(
                f"Device '{device.id}' does not support {capability.value}."
            )
        return device

    def _screen_id(self, device: _AndroidDevice, screen_id: str | None) -> str:
        display = _display_id(screen_id)
        if display == 0:
            return "main"

        screens = self._screens(device)
        match = next((screen for screen in screens if screen.id == screen_id), None)
        if match is None:
            available = ", ".join(screen.id for screen in screens) or "none"
            raise DeviceNotFound(
                f"Screen '{screen_id}' was not found on '{device.id}'. "
                f"Available screens: {available}."
            )
        return match.id

    def _control(self, device: _AndroidDevice, control_id: str) -> Control:
        controls = self._controls(device.kind)
        control = next((item for item in controls if item.id == control_id), None)
        if control is None:
            available = ", ".join(item.id for item in controls) or "none"
            raise DeviceNotFound(
                f"Device '{device.id}' has no '{control_id}' control. "
                f"Available controls: {available}."
            )
        return control

    def _external_config(self, device_id: str) -> ExternalDeviceConfig:
        config = next((item for item in self._external if item.id == device_id), None)
        if config is None:
            known = ", ".join(item.id for item in self._external) or "none"
            raise DeviceNotFound(
                f"Unknown external device '{device_id}'. Known external devices: {known}."
            )
        return config

    def _external_device(self, config: ExternalDeviceConfig) -> Device:
        connections: list[Connection] = []
        status = DeviceStatus.DISCONNECTED
        if config.connected_to is not None:
            connections.append(
                Connection(
                    host_id=config.connected_to,
                    port=config.port,
                    status=ConnectionStatus.CONNECTED,
                )
            )
            status = DeviceStatus.READY
        return Device(
            id=config.id,
            kind=config.kind,
            label=config.label,
            status=status,
            capabilities=[Capability.CONNECTION],
            connections=connections,
        )

    def _vehicle_status(self, head_unit: _AndroidDevice | None) -> VehicleStatus:
        if head_unit is None or self._status(head_unit) != DeviceStatus.READY:
            return VehicleStatus(
                available=False,
                description="unavailable because no ready head unit is present.",
            )

        try:
            output = adb.shell(
                head_unit.serial, "service check car_service", timeout=10
            )
        except AdbError:
            return VehicleStatus(
                available=False,
                description="unavailable because the head unit did not answer.",
            )

        if "not found" in output or "found" not in output:
            return VehicleStatus(
                available=False,
                description="unavailable because CarService is not running.",
            )
        return VehicleStatus(
            available=True,
            description="available through the head unit's vehicle bus.",
        )

    @staticmethod
    def _summary(devices: list[Device], vehicle: VehicleStatus) -> str:
        head = next(
            (device for device in devices if device.kind == DeviceKind.HEAD_UNIT),
            None,
        )
        if head is None:
            head_text = "No head unit is present."
        elif head.status == DeviceStatus.READY:
            screens = (
                ", ".join(
                    f"{screen.id} {screen.width}x{screen.height}"
                    for screen in head.screens
                )
                or "no screens"
            )
            head_text = f"Head unit '{head.id}' is ready with {screens}."
        else:
            head_text = f"Head unit '{head.id}' is {head.status.value}."

        phones = [
            device.id for device in devices if device.kind == DeviceKind.SMARTPHONE
        ]
        phone_text = (
            f"Smartphones: {', '.join(phones)}."
            if phones
            else "No smartphone is present."
        )

        external = [
            f"{device.id} ({device.status.value})"
            for device in devices
            if device.kind in (DeviceKind.USB_STORAGE, DeviceKind.MEDIA_PLAYER)
        ]
        external_text = f"External devices: {', '.join(external)}." if external else ""

        return " ".join(
            part
            for part in (
                head_text,
                phone_text,
                external_text,
                (
                    f"Vehicle signals are {vehicle.description}"
                    if vehicle.available or head is not None
                    else "Vehicle signals are unavailable."
                ),
            )
            if part
        )
