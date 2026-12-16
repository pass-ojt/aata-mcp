"""Adapter that drives Android devices over adb.

The adapter owns every adb call, device classification, semantic ids and
output parsing. The rest of the project only sees the environment contract.

Everything here was verified against a real device (Android Studio AAOS
emulator, ``emulator-5554``, Android 13, production/user build) rather than
assumed. The facts that shape this implementation:

* **Probe-only discovery.** ``adb devices`` is the inventory. Nothing is
  listed because it was configured or expected; the only exception is
  bench inventory an operator declares explicitly via ``AATA_EXTERNAL_DEVICES``
  for hardware with no digital presence (default: none). Probes are cached
  briefly (``AATA_PROBE_TTL_S``, default 2s) and semantic ids are sticky per
  serial, but every ``inspect`` re-probes.
* **Two display id spaces.** Android logical display ids (what ``input -d``
  and ``uiautomator`` use) are *not* the ids ``screencap -d`` /
  ``screenrecord --display-id`` accept: those want SurfaceFlinger ids
  (``dumpsys SurfaceFlinger --display-id``), which are the numeric part of
  the ``local:<id>`` unique id in ``dumpsys display``. Passing a logical id
  there silently produces an empty file on this device.
* **``dumpsys display`` has no ``displayId`` in ``DisplayDeviceInfo``.** The
  logical id lives in the ``DisplayViewport`` list; the two are joined on
  ``uniqueId``. Rotation there is an enum (0-3), converted to degrees here.
* **``uiautomator dump`` ignores display selection on this build** (even
  ``-d 999`` dumps the default display), so text is only read from the
  primary screen and the dump's root bounds are verified against it.
* **Rotary has no ``input scroll`` command** on this build (it prints
  ``Unknown command`` and exits 0). Rotary detents are sent as DPAD key
  events, which is also what AAOS rotary controllers drive.
* **Vehicle on a user build.** ``cmd car_service`` requires a non-user
  build, so read/set/emit raise ``UnsupportedCapability`` there; the
  catalogue is parsed from ``dumpsys car_service`` (``VehiclePropConfig``
  entries joined with the ``PropertyHalService`` name list), which works on
  every build. On userdebug/eng builds ``cmd car_service`` is used for
  values and emits.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import struct
import threading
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
    EnvironmentError,
    InvalidRequest,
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
    VehicleAccess,
    VehicleAccessMode,
    VehicleArea,
    VehicleChangeMode,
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

_VEHICLE_ACCESS_BY_INT: Final[dict[int, VehicleAccess]] = {
    1: VehicleAccess.READ,
    2: VehicleAccess.WRITE,
    3: VehicleAccess.READ_WRITE,
}
_VEHICLE_CHANGE_MODE_BY_INT: Final[dict[int, VehicleChangeMode]] = {
    0: VehicleChangeMode.STATIC,
    1: VehicleChangeMode.ON_CHANGE,
    2: VehicleChangeMode.CONTINUOUS,
}
_VEHICLE_ACCESS_BY_NAME: Final[dict[str, VehicleAccess]] = {
    "READ": VehicleAccess.READ,
    "WRITE": VehicleAccess.WRITE,
    "READ_WRITE": VehicleAccess.READ_WRITE,
}

_VEHICLE_BLOCKED = "requires non-user build"
_VEHICLE_BLOCKED_MESSAGE = (
    "Reading and writing vehicle signals is not available in this "
    "environment: the device image is a production (user) build that blocks "
    "the vehicle shell commands. list_vehicle_signals still works. Use a "
    "userdebug/eng bench image, or a bench adapter with a direct vehicle "
    "channel, to read, set or emit vehicle signals."
)

# ---------------------------------------------------------------------------
# Parsing helpers (formats verified against a real device; see module docstring)
# ---------------------------------------------------------------------------

_BOUNDS_RE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
_VIEWPORT_RE = re.compile(
    r"DisplayViewport\{type=(?P<type>[A-Z_]+),.*?displayId=(?P<display>\d+), "
    r"uniqueId='(?P<unique>[^']+)'.*?"
    r"deviceWidth=(?P<width>\d+), deviceHeight=(?P<height>\d+)\}"
)
_DEVICE_INFO_RE = re.compile(
    r'DisplayDeviceInfo\{"(?P<label>[^"]*)": uniqueId="(?P<unique>[^"]+)", '
    r"(?P<width>\d+) x (?P<height>\d+), .*?rotation (?P<rotation>\d+), "
    r"type (?P<type>[A-Z_]+), .*?state (?P<state>[A-Z_]+),"
)
_WINDOW_DISPLAY_RE = re.compile(
    r"Display: mDisplayId=(?P<display>\d+)[^\n]*\n\s+init=(?P<width>\d+)x(?P<height>\d+)"
)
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
_PROP_LINE_RE = re.compile(
    r"Property:(?P<id>0x[0-9a-fA-F]+), Property name:(?P<name>[^,]+), "
    r"access:(?P<access>0x[0-9a-fA-F]+), changeMode:(?P<change>0x[0-9a-fA-F]+), "
    r"config:\[(?P<config>[^\]]*)\]"
)
_PROP_AREA_LINE_RE = re.compile(
    r"areaId:(?P<area>0x[0-9a-fA-F]+), f min:(?P<fmin>-?[\d.]+), f max:(?P<fmax>-?[\d.]+), "
    r"i min:(?P<imin>-?\d+), i max:(?P<imax>-?\d+)"
)
_PROP_CONFIG_RE = re.compile(
    r"VehiclePropConfig\{prop: (?P<prop>\d+), access: (?P<access>\d+), "
    r"changeMode: (?P<change>\d+), areaConfigs: \[(?P<areas>.*?)\], "
    r"configArray: \[(?P<config>[^\]]*)\]"
)
_AREA_CONFIG_RE = re.compile(
    r"VehicleAreaConfig\{areaId: (?P<area>\d+), "
    r"minInt32Value: (?P<imin>-?\d+), maxInt32Value: (?P<imax>-?\d+), "
    r"minInt64Value: -?\d+, maxInt64Value: -?\d+, "
    r"minFloatValue: (?P<fmin>-?[\d.]+), maxFloatValue: (?P<fmax>-?[\d.]+)\}"
)


@dataclass(frozen=True, slots=True)
class _ParsedDisplay:
    """A probed display: contract screen plus adapter-internal id spaces."""

    screen: Screen
    logical_id: int
    # SurfaceFlinger display id for screencap/screenrecord, when the device
    # reported one (the numeric part of a "local:<id>" unique id).
    sf_id: str | None


def _sf_id(unique_id: str) -> str | None:
    prefix, separator, rest = unique_id.partition(":")
    if prefix == "local" and separator and rest.isdigit():
        return rest
    return None


def _screen_id_for(logical_id: int) -> str:
    return "main" if logical_id == 0 else f"display-{logical_id}"


def _make_display(
    *,
    logical_id: int,
    label: str,
    width: int,
    height: int,
    rotation: int,
    sf_id: str | None,
) -> _ParsedDisplay:
    return _ParsedDisplay(
        screen=Screen(
            id=_screen_id_for(logical_id),
            label=label or f"Display {logical_id}",
            width=width,
            height=height,
            rotation_degrees=(rotation % 4) * 90,  # type: ignore[arg-type]
            primary=logical_id == 0,
        ),
        logical_id=logical_id,
        sf_id=sf_id,
    )


def _ensure_primary(displays: list[_ParsedDisplay]) -> list[_ParsedDisplay]:
    """Guarantee exactly one primary screen when any screen exists."""

    if displays and not any(item.screen.primary for item in displays):
        first = displays[0]
        displays[0] = _ParsedDisplay(
            screen=first.screen.model_copy(update={"primary": True}),
            logical_id=first.logical_id,
            sf_id=first.sf_id,
        )
    displays.sort(key=lambda item: (not item.screen.primary, item.logical_id))
    return displays


def _parse_displays(output: str) -> list[_ParsedDisplay]:
    """Parse ``dumpsys display`` (verified Android 13 format).

    ``DisplayDeviceInfo`` lines carry label/size/rotation/type/state and a
    ``uniqueId`` but no logical display id; ``DisplayViewport`` entries
    carry the logical id and the same unique id. Join on unique id. Virtual
    (mirror/cast) and OFF displays are not test targets and are skipped.
    """

    infos: dict[str, re.Match[str]] = {}
    for line in output.splitlines():
        match = _DEVICE_INFO_RE.search(line.strip())
        if match is not None:
            infos[match.group("unique")] = match

    displays: list[_ParsedDisplay] = []
    seen_logical: set[int] = set()

    for match in _VIEWPORT_RE.finditer(output):
        if match.group("type") == "VIRTUAL":
            continue
        logical_id = int(match.group("display"))
        if logical_id in seen_logical:
            continue
        info = infos.get(match.group("unique"))
        if info is not None and (
            info.group("type") == "VIRTUAL" or info.group("state") == "OFF"
        ):
            continue
        seen_logical.add(logical_id)
        if info is not None:
            width, height = int(info.group("width")), int(info.group("height"))
            rotation = int(info.group("rotation"))
            label = info.group("label")
        else:
            width = int(match.group("width"))
            height = int(match.group("height"))
            rotation = 0
            label = ""
        displays.append(
            _make_display(
                logical_id=logical_id,
                label=label,
                width=width,
                height=height,
                rotation=rotation,
                sf_id=_sf_id(match.group("unique")),
            )
        )

    if not displays:
        # Format drift fallback: DisplayDeviceInfo alone, assigning logical
        # ids in order (the default-display flagged device first as 0).
        flagged_first = sorted(
            infos.values(),
            key=lambda item: "FLAG_ALLOWED_TO_BE_DEFAULT_DISPLAY" not in item.string,
        )
        next_logical = 0
        for info in flagged_first:
            if info.group("type") == "VIRTUAL" or info.group("state") == "OFF":
                continue
            displays.append(
                _make_display(
                    logical_id=next_logical,
                    label=info.group("label"),
                    width=int(info.group("width")),
                    height=int(info.group("height")),
                    rotation=int(info.group("rotation")),
                    sf_id=_sf_id(info.group("unique")),
                )
            )
            next_logical += 1

    return _ensure_primary(displays)


def _parse_window_displays(output: str) -> list[_ParsedDisplay]:
    """Fallback parse of ``dumpsys window displays`` (no rotation/SF ids)."""

    displays = [
        _make_display(
            logical_id=int(match.group("display")),
            label="Main display"
            if int(match.group("display")) == 0
            else f"Display {match.group('display')}",
            width=int(match.group("width")),
            height=int(match.group("height")),
            rotation=0,
            sf_id=None,
        )
        for match in _WINDOW_DISPLAY_RE.finditer(output)
    ]
    return _ensure_primary(displays)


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


def _root_bounds(root: ET.Element) -> tuple[int, int] | None:
    """Size of the outermost node in a uiautomator dump, when readable."""

    for node in root.iter("node"):
        match = _BOUNDS_RE.fullmatch((node.get("bounds") or "").strip())
        if match is not None:
            x1, y1, x2, y2 = (int(value) for value in match.groups())
            if x2 > x1 and y2 > y1:
                return x2 - x1, y2 - y1
        break
    return None


def _parse_int_list(raw: str) -> list[int]:
    return [
        int(item.strip())
        for item in raw.split(",")
        if re.fullmatch(r"-?\d+", item.strip())
    ]


def _area_name(area_id: int) -> str:
    # Only GLOBAL is unambiguous across all vehicle area types; other ids
    # mean seat/door/wheel/... depending on the property, so don't invent.
    return "GLOBAL" if area_id == 0 else f"AREA_{area_id}"


def _area_range(
    *, fmin: float, fmax: float, imin: int, imax: int
) -> tuple[float | None, float | None]:
    if (fmin, fmax) != (0.0, 0.0):
        return fmin, fmax
    if (imin, imax) != (0, 0):
        return float(imin), float(imax)
    return None, None


@dataclass(slots=True)
class _SignalBuilder:
    """Mutable state while merging dump representations of one property."""

    identifier: int
    name: str | None = None
    group: str | None = None
    value_type: str | None = None
    access: VehicleAccess = VehicleAccess.UNKNOWN
    change_mode: VehicleChangeMode = VehicleChangeMode.UNKNOWN
    areas: list[VehicleArea] = field(default_factory=list)
    config_values: list[int] = field(default_factory=list)

    def build(self) -> VehicleSignal:
        areas = self.areas or [
            VehicleArea(
                id=0,
                name="GLOBAL",
                access=self.access,
            )
        ]
        return VehicleSignal(
            name=self.name or f"0x{self.identifier:x}",
            id=self.identifier,
            group=self.group,
            value_type=self.value_type,
            access=self.access,
            change_mode=self.change_mode,
            areas=areas,
            config_values=self.config_values,
        )


def _parse_vehicle_catalogue(output: str) -> list[VehicleSignal]:
    """Parse ``dumpsys car_service`` (verified format, works on user builds).

    Joins the ``VehiclePropConfig`` entries (numeric id, access, areas,
    config array) with the ``PropertyHalService`` property list (name for
    the same id). Area ``min/max`` come from the per-area configs.
    """

    builders: dict[int, _SignalBuilder] = {}
    order: list[int] = []

    def builder(identifier: int) -> _SignalBuilder:
        if identifier not in builders:
            builders[identifier] = _SignalBuilder(identifier=identifier)
            order.append(identifier)
        return builders[identifier]

    for match in _PROP_CONFIG_RE.finditer(output):
        item = builder(int(match.group("prop")))
        item.access = _VEHICLE_ACCESS_BY_INT.get(
            int(match.group("access")), VehicleAccess.UNKNOWN
        )
        item.change_mode = _VEHICLE_CHANGE_MODE_BY_INT.get(
            int(match.group("change")), VehicleChangeMode.UNKNOWN
        )
        item.config_values = _parse_int_list(match.group("config"))
        areas: list[VehicleArea] = []
        for area_match in _AREA_CONFIG_RE.finditer(match.group("areas")):
            area_id = int(area_match.group("area"))
            low, high = _area_range(
                fmin=float(area_match.group("fmin")),
                fmax=float(area_match.group("fmax")),
                imin=int(area_match.group("imin")),
                imax=int(area_match.group("imax")),
            )
            areas.append(
                VehicleArea(
                    id=area_id,
                    name=_area_name(area_id),
                    access=item.access,
                    min_value=low,
                    max_value=high,
                )
            )
        if areas:
            item.areas = areas

    last: _SignalBuilder | None = None
    pending_areas: list[tuple[int, float | None, float | None]] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        prop_match = _PROP_LINE_RE.match(line)
        if prop_match is not None:
            identifier = int(prop_match.group("id"), 16)
            item = builder(identifier)
            item.name = prop_match.group("name").strip()
            item.access = _VEHICLE_ACCESS_BY_INT.get(
                int(prop_match.group("access"), 16), VehicleAccess.UNKNOWN
            )
            item.change_mode = _VEHICLE_CHANGE_MODE_BY_INT.get(
                int(prop_match.group("change"), 16), VehicleChangeMode.UNKNOWN
            )
            if not item.config_values:
                item.config_values = _parse_int_list(prop_match.group("config"))
            last = item
            pending_areas = []
            continue
        prop_area_match = _PROP_AREA_LINE_RE.match(line)
        if prop_area_match is not None and last is not None:
            low, high = _area_range(
                fmin=float(prop_area_match.group("fmin")),
                fmax=float(prop_area_match.group("fmax")),
                imin=int(prop_area_match.group("imin")),
                imax=int(prop_area_match.group("imax")),
            )
            pending_areas.append((int(prop_area_match.group("area"), 16), low, high))
            if not last.areas:
                last.areas = [
                    VehicleArea(
                        id=area_id,
                        name=_area_name(area_id),
                        access=last.access,
                        min_value=low,
                        max_value=high,
                    )
                    for area_id, low, high in pending_areas
                ]

    return [builders[identifier].build() for identifier in order]


def _parse_carservice_configs(output: str) -> list[VehicleSignal]:
    """Lenient fallback parser for ``cmd car_service get-carpropertyconfig``.

    Only reached on builds where ``dumpsys`` yielded no catalogue. Fields
    the output does not carry stay ``None``/default instead of being guessed.
    """

    builders: list[_SignalBuilder] = []

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.startswith("Property:"):
            header = line.removeprefix("Property:").strip()
            match = re.match(
                r"([A-Za-z0-9_]+)\((0x[0-9a-fA-F]+)\)(?:,\s*(.*))?", header
            )
            if match is None:
                continue
            fields = {
                key: value.split("(", 1)[0].strip()
                for key, value in re.findall(
                    r"([A-Za-z0-9_]+):([^,]+)", match.group(3) or ""
                )
            }
            config_match = re.search(r"configArray:\[([^\]]*)\]", header)
            builders.append(
                _SignalBuilder(
                    identifier=int(match.group(2), 16),
                    name=match.group(1),
                    group=fields.get("group") or None,
                    value_type=fields.get("valueType") or None,
                    access=_VEHICLE_ACCESS_BY_NAME.get(
                        fields.get("access", ""), VehicleAccess.UNKNOWN
                    ),
                    change_mode=VehicleChangeMode.UNKNOWN,
                    config_values=_parse_int_list(
                        config_match.group(1) if config_match else ""
                    ),
                )
            )
            continue

        if not builders:
            continue
        current = builders[-1]
        if line.startswith("access:"):
            access_match = re.search(
                r"access:([A-Za-z0-9_]+)(?:\(0x[0-9a-fA-F]+\))?", line
            )
            change_match = re.search(
                r"changeMode:([A-Za-z0-9_]+)(?:\(0x[0-9a-fA-F]+\))?", line
            )
            config_match = re.search(r"configArray:\[([^\]]*)\]", line)
            if access_match is not None:
                current.access = _VEHICLE_ACCESS_BY_NAME.get(
                    access_match.group(1), VehicleAccess.UNKNOWN
                )
            if change_match is not None:
                name = change_match.group(1).upper()
                current.change_mode = {
                    "STATIC": VehicleChangeMode.STATIC,
                    "ON_CHANGE": VehicleChangeMode.ON_CHANGE,
                    "CONTINUOUS": VehicleChangeMode.CONTINUOUS,
                }.get(name, VehicleChangeMode.UNKNOWN)
            if config_match is not None:
                current.config_values = _parse_int_list(config_match.group(1))
            continue

        if line.startswith("areaId:"):
            area_match = re.match(
                r"areaId:([A-Za-z0-9_]+)\((0x[0-9a-fA-F]+|\d+)\)(?:, "
                r"access:([A-Za-z0-9_]+)(?:\(0x[0-9a-fA-F]+\))?)?",
                line,
            )
            if area_match is not None:
                area_name, area_id, access = area_match.groups()
                range_match = re.search(r"f min:(-?[\d.]+), f max:(-?[\d.]+)", line)
                low = high = None
                if range_match is not None:
                    low, high = float(range_match.group(1)), float(range_match.group(2))
                    if (low, high) == (0.0, 0.0):
                        low = high = None
                current.areas.append(
                    VehicleArea(
                        id=int(area_id, 0),
                        name=area_name,
                        access=_VEHICLE_ACCESS_BY_NAME.get(
                            access or "", VehicleAccess.UNKNOWN
                        ),
                        min_value=low,
                        max_value=high,
                    )
                )

    return [item.build() for item in builders]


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
        raise InvalidRequest(
            f"Invalid vehicle signal {value!r}. "
            "Use a signal name from list_vehicle_signals or a numeric id."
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
    """An external device explicitly declared in the bench inventory.

    Declaration is opt-in (``AATA_EXTERNAL_DEVICES``); there are no default
    external devices, because the adapter must only report devices it
    probed or that the operator declared for this bench.
    """

    id: str = Field(min_length=1, pattern=r"^\S+$")
    kind: DeviceKind
    label: str = Field(min_length=1)
    connected_to: str | None = None
    port: str | None = None


def _load_external_devices() -> list[ExternalDeviceConfig]:
    raw = os.getenv("AATA_EXTERNAL_DEVICES")
    if raw is None or not raw.strip():
        return []
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ActionFailed(
            "Invalid AATA_EXTERNAL_DEVICES configuration: not valid JSON. "
            "Leave it unset for a probe-only bench."
        ) from exc
    if not isinstance(payload, list):
        raise ActionFailed(
            "Invalid AATA_EXTERNAL_DEVICES configuration: expected a JSON list."
        )
    return [ExternalDeviceConfig.model_validate(item) for item in payload]


@dataclass(frozen=True, slots=True)
class _AndroidDevice:
    id: str
    serial: str
    kind: DeviceKind
    state: str
    boot_completed: bool
    model: str | None
    screens: tuple[_ParsedDisplay, ...] = ()


class EmulatorEnvironment(Environment):
    """Environment contract implemented on top of Android devices over adb."""

    def __init__(
        self,
        external_devices: list[ExternalDeviceConfig] | None = None,
        probe_ttl_s: float = 2.0,
    ) -> None:
        if not 0.0 <= probe_ttl_s <= 60.0:
            raise InvalidRequest("probe_ttl_s must be between 0 and 60 seconds.")
        self._external = (
            external_devices
            if external_devices is not None
            else _load_external_devices()
        )
        self._probe_ttl_s = probe_ttl_s
        self._lock = threading.Lock()
        self._probe_cache: tuple[_AndroidDevice, ...] | None = None
        self._probe_at = 0.0
        self._serial_ids: dict[str, str] = {}
        self._counters: dict[DeviceKind, int] = {}
        self._vehicle_mode_cache: tuple[str, VehicleAccessMode, float] | None = None
        self._catalogue_cache: tuple[str, float, list[VehicleSignal]] | None = None

    # -- discovery ---------------------------------------------------------

    def inspect(self) -> EnvironmentStatus:
        android_devices = self._probe(force=True)
        android_ids = {device.id for device in android_devices}
        known_ids = android_ids | {config.id for config in self._external}
        devices = [self._to_device(device) for device in android_devices]
        devices.extend(
            self._external_device(config, known_ids) for config in self._external
        )

        head_unit = next(
            (
                device
                for device in android_devices
                if device.kind == DeviceKind.HEAD_UNIT
                and self._status(device) == DeviceStatus.READY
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

    def _capture_args(self, screen: _ParsedDisplay) -> list[str]:
        args = ["screencap", "-p"]
        if screen.sf_id is not None:
            args.extend(["-d", screen.sf_id])
        elif screen.logical_id != 0:
            raise UnsupportedCapability(
                f"Screen '{screen.screen.id}' cannot be captured: the device "
                "did not report a capturable display id for it. "
                "Use inspect_environment to see the available screens."
            )
        return args

    def capture_screen(self, ref: ScreenRef) -> ScreenCapture:
        device = self._resolve(ref.device_id, Capability.SCREEN)
        screen = self._resolve_screen(device, ref.screen_id)

        data = self._exec_out(
            device, self._capture_args(screen), "capture the screen", timeout=30
        )
        width, height = _png_size(data)
        if width < 1 or height < 1:
            raise ActionFailed(
                f"The device returned an unreadable image for screen "
                f"'{screen.screen.id}'. Try capture_screen again or "
                "reset the device."
            )

        path = artifact_path("screenshots", f"{device.id}_{screen.screen.id}", ".png")
        path.write_bytes(data)
        return ScreenCapture(
            device_id=device.id,
            screen_id=screen.screen.id,
            width=width,
            height=height,
            path=str(path),
        )

    def read_screen_text(self, ref: ScreenRef) -> ScreenText:
        device = self._resolve(ref.device_id, Capability.SCREEN)
        screen = self._resolve_screen(device, ref.screen_id)
        if not screen.screen.primary:
            primary = next(
                (item.screen.id for item in device.screens if item.screen.primary),
                "main",
            )
            raise UnsupportedCapability(
                "Text can only be read from the primary screen "
                f"('{primary}') in this environment; screen "
                f"'{screen.screen.id}' can be captured as an image with "
                "capture_screen instead."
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

        # uiautomator ignores display selection on some builds and always
        # dumps the default display. Verify the dump really belongs to this
        # screen (allowing the swapped orientation) before trusting it.
        probed = (screen.screen.width, screen.screen.height)
        dumped = _root_bounds(root)
        if dumped is not None and dumped not in (probed, probed[::-1]):
            raise ActionFailed(
                "The device returned text for a display of a different size "
                f"({dumped[0]}x{dumped[1]}) than screen '{screen.screen.id}' "
                f"({probed[0]}x{probed[1]}). Capture the screen instead."
            )

        return ScreenText(
            device_id=device.id,
            screen_id=screen.screen.id,
            width=probed[0],
            height=probed[1],
            blocks=_parse_text_blocks(root),
        )

    def record_screen(self, ref: ScreenRef, duration_s: int) -> ScreenRecording:
        if duration_s < 1:
            raise InvalidRequest("Recording duration must be at least 1 second.")
        device = self._resolve(ref.device_id, Capability.SCREEN_RECORDING)
        screen = self._resolve_screen(device, ref.screen_id)
        remote = f"/sdcard/aata_record_{time.time_ns()}.mp4"

        args = ["screenrecord", "--time-limit", str(duration_s)]
        if screen.sf_id is not None:
            args.extend(["--display-id", screen.sf_id])
        elif screen.logical_id != 0:
            raise UnsupportedCapability(
                f"Screen '{screen.screen.id}' cannot be recorded: the device "
                "did not report a capturable display id for it."
            )
        args.append(remote)

        # screenrecord may print a codec-size fallback warning yet still
        # produce a valid file, so success is judged by the pulled file.
        self._shell(
            device,
            " ".join(args),
            "record the screen",
            timeout=duration_s + 30,
        )
        path = artifact_path("videos", f"{device.id}_{screen.screen.id}", ".mp4")
        try:
            self._pull(device, remote, str(path), "save the screen recording")
        finally:
            try:
                adb.shell(device.serial, f"rm -f {remote}")
            except AdbError:
                pass

        size = path.stat().st_size if path.exists() else 0
        if size < 1:
            raise ActionFailed(
                f"The device produced an empty recording of screen "
                f"'{screen.screen.id}'. Try record_screen again."
            )
        return ScreenRecording(
            device_id=device.id,
            screen_id=screen.screen.id,
            duration_s=duration_s,
            size_bytes=size,
            path=str(path),
        )

    # -- touch input -------------------------------------------------------

    @staticmethod
    def _input_command(screen: _ParsedDisplay, command: str) -> str:
        # `input -d` takes the *logical* display id (verified on device).
        return f"input -d {screen.logical_id} {command}"

    @staticmethod
    def _check_point(screen: _ParsedDisplay, x: int, y: int) -> None:
        width, height = screen.screen.width, screen.screen.height
        if not (0 <= x < width and 0 <= y < height):
            raise InvalidRequest(
                f"Point ({x}, {y}) is outside screen '{screen.screen.id}' "
                f"({width}x{height}). Pass 0 <= x < {width} and "
                f"0 <= y < {height}."
            )

    @staticmethod
    def _check_duration(duration_ms: int) -> None:
        if duration_ms < 0:
            raise InvalidRequest("Gesture duration must not be negative.")

    def tap(self, ref: ScreenRef, x: int, y: int) -> ResolvedScreen:
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen = self._resolve_screen(device, ref.screen_id)
        self._check_point(screen, x, y)
        self._shell(
            device,
            self._input_command(screen, f"tap {x} {y}"),
            f"tap ({x}, {y})",
            checked=True,
        )
        return ResolvedScreen(device.id, screen.screen.id)

    def long_press(
        self, ref: ScreenRef, x: int, y: int, duration_ms: int
    ) -> ResolvedScreen:
        self._check_duration(duration_ms)
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen = self._resolve_screen(device, ref.screen_id)
        self._check_point(screen, x, y)
        self._shell(
            device,
            self._input_command(screen, f"swipe {x} {y} {x} {y} {duration_ms}"),
            f"hold ({x}, {y})",
            checked=True,
        )
        return ResolvedScreen(device.id, screen.screen.id)

    def swipe(
        self,
        ref: ScreenRef,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        duration_ms: int,
    ) -> ResolvedScreen:
        self._check_duration(duration_ms)
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen = self._resolve_screen(device, ref.screen_id)
        self._check_point(screen, from_x, from_y)
        self._check_point(screen, to_x, to_y)
        self._shell(
            device,
            self._input_command(
                screen, f"swipe {from_x} {from_y} {to_x} {to_y} {duration_ms}"
            ),
            "swipe the screen",
            checked=True,
        )
        return ResolvedScreen(device.id, screen.screen.id)

    def scroll(
        self,
        ref: ScreenRef,
        direction: ScrollDirection,
        distance: float,
        duration_ms: int,
    ) -> ResolvedScreen:
        self._check_duration(duration_ms)
        if not 0.0 < distance <= 1.0:
            raise InvalidRequest(
                "Scroll distance must be a fraction of the screen between 0 and 1."
            )
        device = self._resolve(ref.device_id, Capability.TOUCH)
        screen = self._resolve_screen(device, ref.screen_id)
        width, height = screen.screen.width, screen.screen.height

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
            self._input_command(
                screen, f"swipe {from_x} {from_y} {to_x} {to_y} {duration_ms}"
            ),
            "scroll the screen",
            checked=True,
        )
        return ResolvedScreen(device.id, screen.screen.id)

    def type_text(self, ref: ScreenRef, text: str) -> ResolvedScreen:
        if "\n" in text or "\r" in text or any(ord(char) < 32 for char in text):
            raise InvalidRequest(
                "Typing text does not support newlines or control characters."
            )
        device = self._resolve(ref.device_id, Capability.TEXT_INPUT)
        screen = self._resolve_screen(device, ref.screen_id)
        # `input text` encodes a space as %s; a literal % cannot be typed
        # this way and non-ASCII text needs a real IME channel in other
        # adapters. Everything else is passed as one quoted shell word.
        encoded = text.replace(" ", "%s")
        self._shell(
            device,
            self._input_command(screen, f"text {shlex.quote(encoded)}"),
            "type the text",
            checked=True,
        )
        return ResolvedScreen(device.id, screen.screen.id)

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
            device,
            f"input keyevent {flag}{key}",
            f"press the '{control.id}' control",
            checked=True,
        )
        return device.id

    def rotate_control(
        self,
        device_id: str | None,
        control_id: str,
        direction: RotateDirection,
        steps: int,
    ) -> str:
        if not 1 <= steps <= 100:
            raise InvalidRequest("Rotary steps must be between 1 and 100.")
        device = self._resolve(device_id, Capability.ROTARY_CONTROL)
        control = self._control(device, control_id)
        if control.kind != ControlKind.ROTARY:
            raise UnsupportedCapability(
                f"The '{control.id}' control is a button, not a rotary control."
            )

        # This bench has no `input scroll` command (it fails silently with
        # exit 0); rotary detents drive focus like a car's rotary
        # controller, i.e. DPAD down/up one key event per detent.
        key = (
            "KEYCODE_DPAD_DOWN"
            if direction == RotateDirection.NEXT
            else "KEYCODE_DPAD_UP"
        )
        self._shell(
            device,
            f"input keyevent {' '.join([key] * steps)}",
            f"turn the '{control.id}' control",
            checked=True,
        )
        return device.id

    # -- lifecycle ---------------------------------------------------------

    def reset_device(self, device_id: str | None) -> str:
        device = self._resolve(device_id)
        self._shell(
            device, "input keyevent KEYCODE_WAKEUP", "wake the device", checked=True
        )
        try:
            adb.shell(device.serial, "wm dismiss-keyguard")
        except AdbError:
            pass
        self._shell(
            device,
            "input keyevent KEYCODE_HOME",
            "return the device to its home screen",
            checked=True,
        )
        return device.id

    def reboot_device(
        self, device_id: str | None, wait: bool, timeout_s: int
    ) -> RebootResult:
        device = self._resolve(device_id)
        self._run(device, ["reboot"], "restart the device", timeout=15)
        self._invalidate_probe()

        if not wait:
            return RebootResult(
                device_id=device.id,
                ready=False,
                waited_seconds=None,
                message="Restart requested; the tool did not wait for boot.",
            )

        waited = adb.wait_for_boot(device.serial, float(timeout_s), require_reboot=True)
        self._invalidate_probe()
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

    def _invalidate_probe(self) -> None:
        with self._lock:
            self._probe_cache = None
            self._probe_at = 0.0

    # -- physical connections ----------------------------------------------

    def connect_device(
        self, device_id: str, host_id: str | None, port: str | None
    ) -> Connection:
        self._external_config(device_id)
        host = self._resolve_host(host_id)
        raise UnsupportedCapability(
            f"Attaching '{device_id}' to '{host.id}' is not emulated in this "
            "environment. The device is listed so scenarios can plan around "
            "it, but the physical connection cannot be changed yet."
        )

    def disconnect_device(self, device_id: str) -> Connection:
        config = self._external_config(device_id)
        if config.connected_to is None:
            raise InvalidRequest(
                f"External device '{device_id}' is not connected to any host "
                "in this environment, so there is nothing to detach."
            )
        raise UnsupportedCapability(
            f"Detaching '{device_id}' is not emulated in this environment. "
            "The physical connection cannot be changed yet."
        )

    def _resolve_host(self, host_id: str | None) -> _AndroidDevice:
        return self._resolve(host_id)

    # -- vehicle -----------------------------------------------------------

    def _vehicle_mode(self, head_unit: _AndroidDevice) -> VehicleAccessMode:
        now = time.monotonic()
        cached = self._vehicle_mode_cache
        if (
            cached is not None
            and cached[0] == head_unit.serial
            and now - cached[2] < 30.0
        ):
            return cached[1]

        try:
            output = self._shell(
                head_unit,
                "cmd car_service get-carpropertyconfig",
                "check vehicle access",
                timeout=15,
            )
        except EnvironmentError:
            mode = VehicleAccessMode.LIST_ONLY
        else:
            lowered = output.lower()
            if _VEHICLE_BLOCKED in lowered or "securityexception" in lowered:
                mode = VehicleAccessMode.LIST_ONLY
            elif "property" in lowered:
                mode = VehicleAccessMode.READ_WRITE
            else:
                mode = VehicleAccessMode.LIST_ONLY

        with self._lock:
            self._vehicle_mode_cache = (head_unit.serial, mode, now)
        return mode

    def _require_vehicle_io(self) -> _AndroidDevice:
        head_unit = self._resolve(None)
        if self._vehicle_mode(head_unit) == VehicleAccessMode.LIST_ONLY:
            raise UnsupportedCapability(_VEHICLE_BLOCKED_MESSAGE)
        return head_unit

    def _catalogue(self, head_unit: _AndroidDevice) -> list[VehicleSignal]:
        now = time.monotonic()
        cached = self._catalogue_cache
        if (
            cached is not None
            and cached[0] == head_unit.serial
            and now - cached[1] < 30.0
        ):
            return cached[2]

        output = self._shell(
            head_unit,
            "dumpsys car_service",
            "list the vehicle signals",
            timeout=60,
        )
        signals = _parse_vehicle_catalogue(output)
        if not signals:
            try:
                cmd_output = self._shell(
                    head_unit,
                    "cmd car_service get-carpropertyconfig",
                    "list the vehicle signals",
                    timeout=30,
                )
            except EnvironmentError:
                cmd_output = ""
            signals = _parse_carservice_configs(cmd_output)
        if not signals:
            raise ActionFailed(
                "The vehicle did not report its signal catalogue. "
                "Check that CarService is running on the head unit."
            )

        with self._lock:
            self._catalogue_cache = (head_unit.serial, now, signals)
        return signals

    def list_vehicle_signals(
        self, name_contains: str | None, writable_only: bool, limit: int
    ) -> VehicleSignalList:
        if limit < 1:
            raise InvalidRequest("Signal list limit must be at least 1.")
        head_unit = self._resolve(None)
        catalogue = self._catalogue(head_unit)

        needle = (name_contains or "").casefold()
        matched = [
            signal
            for signal in catalogue
            if (not needle or needle in signal.name.casefold())
            and (
                not writable_only
                or signal.access in (VehicleAccess.WRITE, VehicleAccess.READ_WRITE)
            )
        ]
        total = len(matched)
        return VehicleSignalList(
            signals=matched[:limit],
            total=total,
            truncated=total > limit,
        )

    def _read_signal_values(
        self, head_unit: _AndroidDevice, signal: str, area: int | None
    ) -> list[VehicleSignalValue]:
        command = f"cmd car_service get-property-value {signal}"
        if area is not None:
            command += f" {area}"
        output = self._shell(
            head_unit, command, f"read the {signal} signal", timeout=30
        )
        if _VEHICLE_BLOCKED in output.lower():
            raise UnsupportedCapability(_VEHICLE_BLOCKED_MESSAGE)
        return _parse_signal_values(output)

    def read_vehicle_signal(self, name: str, area: int | None) -> VehicleSignalValues:
        if area is not None and area < 0:
            raise InvalidRequest("Vehicle signal area must not be negative.")
        head_unit = self._require_vehicle_io()
        signal = _safe_signal(name)
        values = self._read_signal_values(head_unit, signal, area)
        if not values:
            raise ActionFailed(
                f"The vehicle did not report a value for {signal}. "
                "Use list_vehicle_signals to check the name and area."
            )
        return VehicleSignalValues(name=signal, values=values)

    def set_vehicle_signal(
        self, name: str, area: int, value: Scalar
    ) -> VehicleSignalValue:
        if area < 0:
            raise InvalidRequest("Vehicle signal area must not be negative.")
        head_unit = self._require_vehicle_io()
        signal = _safe_signal(name)

        output = self._shell(
            head_unit,
            "cmd car_service set-property-value "
            f"{signal} {area} {shlex.quote(_format_scalar(value))}",
            f"set the {signal} signal",
            timeout=30,
        )
        if _VEHICLE_BLOCKED in output.lower():
            raise UnsupportedCapability(_VEHICLE_BLOCKED_MESSAGE)
        if "successfully" not in output.casefold():
            raise ActionFailed(
                f"The vehicle refused the new value for {signal}. "
                "Use list_vehicle_signals to check that it is writable and "
                "that the value is in range."
            )

        applied = next(
            (
                item
                for item in self._read_signal_values(head_unit, signal, area)
                if item.area == area
            ),
            None,
        )
        if applied is None:
            raise ActionFailed(
                f"{signal} was written but the value could not be read back."
            )
        return applied

    def emit_vehicle_signal(self, name: str, area: int, value: Scalar) -> None:
        if area < 0:
            raise InvalidRequest("Vehicle signal area must not be negative.")
        head_unit = self._require_vehicle_io()
        signal = _safe_signal(name)
        output = self._shell(
            head_unit,
            "cmd car_service inject-vhal-event "
            f"{signal} {area} {shlex.quote(_format_scalar(value))}",
            f"emit the {signal} signal",
            timeout=30,
        )
        if _VEHICLE_BLOCKED in output.lower():
            raise UnsupportedCapability(_VEHICLE_BLOCKED_MESSAGE)

    # -- internals: transport ----------------------------------------------

    @staticmethod
    def _shell(
        device: _AndroidDevice,
        command: str,
        action: str,
        *,
        checked: bool = False,
        timeout: float = adb.DEFAULT_TIMEOUT,
    ) -> str:
        """Run a device shell command, hiding transport details from the agent.

        With ``checked``, device-reported failures that adb masks with exit
        code 0 (``Unknown command``, Java exceptions) also become failures.
        """

        try:
            if checked:
                return adb.shell_checked(device.serial, command, timeout=timeout)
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

    # -- internals: probing --------------------------------------------------

    def _probe(self, *, force: bool = False) -> tuple[_AndroidDevice, ...]:
        with self._lock:
            now = time.monotonic()
            if (
                not force
                and self._probe_cache is not None
                and now - self._probe_at < self._probe_ttl_s
            ):
                return self._probe_cache

            try:
                raw_devices = sorted(adb.list_devices(), key=lambda item: item.serial)
            except AdbError as exc:
                raise _failure("list the devices on the bench") from exc

            devices: list[_AndroidDevice] = []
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

                boot_completed = props.get("sys.boot_completed") == "1"
                screens: tuple[_ParsedDisplay, ...] = ()
                if raw.state == "device" and boot_completed:
                    screens = self._screens_for(raw.serial)

                devices.append(
                    _AndroidDevice(
                        id=self._assign_id(raw.serial, kind),
                        serial=raw.serial,
                        kind=kind,
                        state=raw.state,
                        boot_completed=boot_completed,
                        model=props.get("ro.product.model") or None,
                        screens=screens,
                    )
                )

            result = tuple(devices)
            self._probe_cache = result
            self._probe_at = now
            return result

    def _assign_id(self, serial: str, kind: DeviceKind) -> str:
        """Sticky semantic id per serial; provisional id while kind is unknown."""

        known = self._serial_ids.get(serial)
        if known is not None:
            return known
        if kind == DeviceKind.UNKNOWN:
            # Not probed far enough to classify (offline/unauthorized). Use
            # the serial itself so the id is stable and obviously provisional;
            # a semantic id is assigned once the device can be classified.
            return re.sub(r"[^A-Za-z0-9_-]+", "-", serial).strip("-") or "android"
        index = self._counters.get(kind, 0) + 1
        self._counters[kind] = index
        identifier = self._semantic_id(kind, index)
        self._serial_ids[serial] = identifier
        return identifier

    @staticmethod
    def _semantic_id(kind: DeviceKind, index: int) -> str:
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

    def _screens_for(self, serial: str) -> tuple[_ParsedDisplay, ...]:
        """Probe usable displays: dumpsys display, then window, then wm size."""

        try:
            parsed = _parse_displays(adb.shell(serial, "dumpsys display", timeout=20))
            if parsed:
                return tuple(parsed)
        except AdbError:
            pass

        try:
            parsed = _parse_window_displays(
                adb.shell(serial, "dumpsys window displays", timeout=20)
            )
            if parsed:
                return tuple(parsed)
        except AdbError:
            pass

        try:
            output = adb.shell(serial, "wm size", timeout=10)
        except AdbError:
            return ()
        match = re.search(r"Override size:\s*(\d+)x(\d+)", output) or re.search(
            r"Physical size:\s*(\d+)x(\d+)", output
        )
        if match is None:
            return ()
        return (
            _make_display(
                logical_id=0,
                label="Main display",
                width=int(match.group(1)),
                height=int(match.group(2)),
                rotation=0,
                sf_id=None,
            ),
        )

    # -- internals: device/screen resolution --------------------------------

    def _to_device(self, device: _AndroidDevice) -> Device:
        status = self._status(device)
        screens = (
            [parsed.screen for parsed in device.screens]
            if status == DeviceStatus.READY
            else []
        )
        return Device(
            id=device.id,
            kind=device.kind,
            label=device.model or self._default_label(device.kind),
            status=status,
            capabilities=self._capabilities(device.kind),
            screens=screens,
            controls=self._controls(device.kind),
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

    def _resolve(
        self, device_id: str | None, capability: Capability | None = None
    ) -> _AndroidDevice:
        devices = self._probe()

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

    def _resolve_screen(
        self, device: _AndroidDevice, screen_id: str | None
    ) -> _ParsedDisplay:
        if not device.screens:
            raise DeviceNotReady(
                f"Device '{device.id}' does not currently report any screens. "
                "Use inspect_environment to review the bench."
            )
        if screen_id in (None, ""):
            primary = next(
                (item for item in device.screens if item.screen.primary),
                device.screens[0],
            )
            return primary
        match = next(
            (item for item in device.screens if item.screen.id == screen_id), None
        )
        if match is None:
            available = ", ".join(item.screen.id for item in device.screens)
            raise DeviceNotFound(
                f"Screen '{screen_id}' was not found on '{device.id}'. "
                f"Available screens: {available}."
            )
        return match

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
                f"Unknown external device '{device_id}'. "
                f"Known external devices: {known}."
            )
        return config

    def _external_device(
        self, config: ExternalDeviceConfig, known_ids: set[str]
    ) -> Device:
        connections: list[Connection] = []
        status = DeviceStatus.DISCONNECTED
        if config.connected_to is not None and config.connected_to in known_ids:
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
        if head_unit is None:
            return VehicleStatus(
                mode=VehicleAccessMode.UNAVAILABLE,
                description="unavailable because no ready head unit is present.",
            )

        try:
            output = adb.shell(
                head_unit.serial, "service check car_service", timeout=10
            )
        except AdbError:
            return VehicleStatus(
                mode=VehicleAccessMode.UNAVAILABLE,
                description="unavailable because the head unit did not answer.",
            )

        if "not found" in output or "found" not in output:
            return VehicleStatus(
                mode=VehicleAccessMode.UNAVAILABLE,
                description="unavailable because CarService is not running.",
            )

        mode = self._vehicle_mode(head_unit)
        if mode == VehicleAccessMode.READ_WRITE:
            description = (
                "available: vehicle signals can be listed, read and written "
                "through the head unit."
            )
        else:
            description = (
                "list only: the vehicle signal catalogue can be listed, but "
                "this production (user) build blocks reading and writing "
                "vehicle signals from the shell."
            )
        return VehicleStatus(mode=mode, description=description)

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

        vehicle_text = (
            "Vehicle signals are available."
            if vehicle.mode == VehicleAccessMode.READ_WRITE
            else "Vehicle signals can only be listed; reading and writing are unavailable."
            if vehicle.mode == VehicleAccessMode.LIST_ONLY
            else "Vehicle signals are unavailable."
        )

        return " ".join(
            part
            for part in (head_text, phone_text, external_text, vehicle_text)
            if part
        )
