"""Tools for observing and controlling vehicle properties through CarService."""

from __future__ import annotations

import re
import shlex

from aata_mcp import adb
from aata_mcp.adb import AdbError
from aata_mcp.main import mcp
from aata_mcp.models.common import DeviceRole
from aata_mcp.models.vehicle import (
    GetVehiclePropertyRequest,
    InjectVehicleEventRequest,
    ListVehiclePropertiesRequest,
    ListVehicleValuesRequest,
    SetVehiclePropertyRequest,
    VehicleArea,
    VehicleEventResult,
    VehiclePropertyConfig,
    VehiclePropertyListResult,
    VehiclePropertyUpdateResult,
    VehiclePropertyValue,
    VehiclePropertyValueResult,
    VehicleValueListResult,
)

_PROPERTY_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
_PROPERTY_ID_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|\d+)$")
_VALUE_RE = re.compile(
    r"HalPropValue\{Property ID: (?P<name>[A-Za-z0-9_]+)\((?P<id>0x[0-9a-fA-F]+)\), "
    r"Area ID: (?P<area>[A-Za-z0-9_]+)\((?P<area_id>0x[0-9a-fA-F]+|\d+)\), "
    r"ElapsedRealtimeNanos: (?P<timestamp>\d+), "
    r"Status: (?P<status>[A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\), "
    r"Value: (?P<value>.*)\}"
)


def _safe_property(property_name: str) -> str:
    value = property_name.strip()
    if not (_PROPERTY_NAME_RE.fullmatch(value) or _PROPERTY_ID_RE.fullmatch(value)):
        raise AdbError(
            f"Invalid vehicle property {property_name!r}. "
            "Use a SCREAMING_SNAKE_CASE name or a hex/decimal id."
        )
    return value


def _float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def _int(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def _enum_name(value: str) -> str:
    return value.split("(", 1)[0].strip()


def _parse_configs(output: str) -> list[VehiclePropertyConfig]:
    configs: list[VehiclePropertyConfig] = []
    current: dict | None = None

    def finish() -> None:
        if current is not None and current.get("name"):
            configs.append(
                VehiclePropertyConfig(
                    name=current["name"],
                    property_id=current["property_id"],
                    group=current.get("group", ""),
                    area_type=current.get("area_type", ""),
                    value_type=current.get("value_type", ""),
                    access=current.get("access", ""),
                    change_mode=current.get("change_mode", ""),
                    config_array=current.get("config_array", []),
                    min_sample_rate_hz=current.get("min_sample_rate_hz"),
                    max_sample_rate_hz=current.get("max_sample_rate_hz"),
                    areas=current.get("areas", []),
                )
            )

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("Property:"):
            finish()
            header = line.removeprefix("Property:")
            match = re.match(
                r"([A-Za-z0-9_]+)\((0x[0-9a-fA-F]+)\)(?:,\s*(.*))?", header
            )
            if match is None:
                current = None
                continue

            name, identifier, rest = match.groups()
            fields = {
                key: _enum_name(value)
                for key, value in re.findall(r"([A-Za-z0-9_]+):([^,]+)", rest or "")
            }
            current = {
                "name": name,
                "property_id": int(identifier, 16),
                "group": fields.get("group", ""),
                "area_type": fields.get("areaType", ""),
                "value_type": fields.get("valueType", ""),
                "access": None,
                "change_mode": None,
                "config_array": [],
                "min_sample_rate_hz": None,
                "max_sample_rate_hz": None,
                "areas": [],
            }
            continue

        if current is None:
            continue

        if line.startswith("access:") and current.get("access") is None:
            access_match = re.search(r"access:([A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\)", line)
            change_match = re.search(
                r"changeMode:([A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\)", line
            )
            config_match = re.search(r"configArray:\[([^\]]*)\]", line)
            sample_match = re.search(
                r"minSampleRateHz:([0-9.]+), maxSampleRateHz:([0-9.]+)",
                line,
            )
            current["access"] = access_match.group(1) if access_match else ""
            current["change_mode"] = change_match.group(1) if change_match else ""
            current["config_array"] = [
                int(item.strip())
                for item in (config_match.group(1) if config_match else "").split(",")
                if re.fullmatch(r"-?\d+", item.strip())
            ]
            if sample_match:
                current["min_sample_rate_hz"] = _float(sample_match.group(1))
                current["max_sample_rate_hz"] = _float(sample_match.group(2))
            continue

        if line.startswith("areaId:"):
            area_match = re.match(
                r"areaId:([A-Za-z0-9_]+)\((0x[0-9a-fA-F]+|\d+)\), "
                r"access:([A-Za-z0-9_]+)\(0x[0-9a-fA-F]+\), "
                r"f min:([-0-9.]+), f max:([-0-9.]+), "
                r"i min:(-?\d+), i max:(-?\d+), "
                r"i64 min:(-?\d+), i64 max:(-?\d+)",
                line,
            )
            if area_match is not None:
                (
                    area_name,
                    area_id,
                    access,
                    float_min,
                    float_max,
                    int_min,
                    int_max,
                    int64_min,
                    int64_max,
                ) = area_match.groups()
                current["areas"].append(
                    VehicleArea(
                        area_id=int(area_id, 0),
                        area_name=area_name,
                        access=access,
                        float_min=_float(float_min),
                        float_max=_float(float_max),
                        int_min=_int(int_min),
                        int_max=_int(int_max),
                        int64_min=_int(int64_min),
                        int64_max=_int(int64_max),
                    )
                )

    finish()
    return configs


def _parse_number(value: str) -> int | float:
    return float(value) if "." in value else int(value)


def _parse_value(raw_value: str) -> tuple[bool | int | float | str, str | None]:
    raw = raw_value.strip()
    if not raw:
        return "", None

    if raw.upper() in {"TRUE", "FALSE"}:
        return raw.upper() == "TRUE", None

    number_with_unit = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s+([A-Za-z0-9_/]+)", raw)
    if number_with_unit is not None:
        return _parse_number(number_with_unit.group(1)), number_with_unit.group(2)

    if re.fullmatch(r"[+-]?\d+", raw):
        return int(raw), None
    if re.fullmatch(r"[+-]?\d+\.\d+", raw):
        return float(raw), None

    enum_value = re.fullmatch(r"([A-Za-z0-9_]+)\((?:0x[0-9a-fA-F]+|-?\d+)\)", raw)
    if enum_value is not None:
        return enum_value.group(1), None

    return raw, None


def _parse_values(output: str) -> list[VehiclePropertyValue]:
    values: list[VehiclePropertyValue] = []
    for line in output.splitlines():
        match = _VALUE_RE.search(line.strip())
        if match is None:
            continue

        raw_value = match.group("value")
        value, unit = _parse_value(raw_value)
        values.append(
            VehiclePropertyValue(
                name=match.group("name"),
                property_id=int(match.group("id"), 16),
                area_id=int(match.group("area_id"), 0),
                area_name=match.group("area"),
                status=match.group("status"),
                value=value,
                unit=unit,
                raw_value=raw_value,
                timestamp_ns=int(match.group("timestamp")),
            )
        )
    return values


def _format_value(value: VehiclePropertyValue) -> str:
    return f"{value.value} {value.unit}" if value.unit else str(value.value)


def _format_requested(value: bool | float | str) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _read_values(serial: str, property_name: str, area_id: int | None = None) -> str:
    command = f"cmd car_service get-property-value {_safe_property(property_name)}"
    if area_id is not None:
        command += f" {area_id}"
    return adb.shell(serial, command)


@mcp.tool()
def vehicle_list_properties(
    request: ListVehiclePropertiesRequest,
) -> VehiclePropertyListResult:
    """List the vehicle property catalogue reported by the fake VHAL.

    Use name_contains to find a property family such as 'HVAC', 'DOOR' or 'SPEED'.
    Set writable_only to see values that can be changed with
    vehicle_set_property. Results are capped by limit.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    configs = _parse_configs(
        adb.shell(device.serial, "cmd car_service get-carpropertyconfig")
    )

    needle = (request.name_contains or "").lower()
    matched = [
        config
        for config in configs
        if (not needle or needle in config.name.lower())
        and (not request.writable_only or "WRITE" in config.access)
    ]
    total = len(matched)
    limited = matched[: request.limit]

    return VehiclePropertyListResult(
        device_id=device.serial,
        properties=limited,
        count=len(limited),
        total=total,
        truncated=total > len(limited),
    )


@mcp.tool()
def vehicle_get_property(
    request: GetVehiclePropertyRequest,
) -> VehiclePropertyValueResult:
    """Read one vehicle property from the fake VHAL.

    Omit area_id to read every supported area, which is useful for properties
    such as HVAC_TEMPERATURE_SET. Values are parsed into numbers, booleans or
    enum names instead of raw HalPropValue text.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    output = _read_values(device.serial, request.property_name, request.area_id)
    values = _parse_values(output)
    if not values:
        detail = output.splitlines()[0] if output else "no value returned"
        raise AdbError(f"Could not read {request.property_name}: {detail}")

    return VehiclePropertyValueResult(
        device_id=device.serial,
        property_name=request.property_name,
        values=values,
        count=len(values),
    )


@mcp.tool()
def vehicle_list_values(request: ListVehicleValuesRequest) -> VehicleValueListResult:
    """Read a filtered snapshot of all current vehicle property values.

    Use this to verify several signals at once. Filter with name_contains to keep
    the result short, for example 'HVAC' or 'DOOR'. Results are capped by limit.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    values = _parse_values(
        adb.shell(device.serial, "cmd car_service get-property-value")
    )

    needle = (request.name_contains or "").lower()
    matched = [value for value in values if not needle or needle in value.name.lower()]
    total = len(matched)
    limited = matched[: request.limit]

    return VehicleValueListResult(
        device_id=device.serial,
        values=limited,
        count=len(limited),
        total=total,
        truncated=total > len(limited),
    )


@mcp.tool()
def vehicle_set_property(
    request: SetVehiclePropertyRequest,
) -> VehiclePropertyUpdateResult:
    """Write one vehicle property through CarService and read it back.

    The write goes to FakeVehicleHardware's in-memory store, so the change is
    visible to the HMI immediately. Use area_id 0 for GLOBAL properties. The
    result includes the value read back after the write, which is the value to
    assert against a test post-condition.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    property_name = _safe_property(request.property_name)
    requested = _format_requested(request.value)

    output = adb.shell(
        device.serial,
        "cmd car_service set-property-value "
        f"{property_name} {request.area_id} {shlex.quote(requested)}",
    )
    if "successfully" not in output.lower():
        detail = output.splitlines()[0] if output else "no output"
        raise AdbError(f"Could not set {property_name}: {detail}")

    values = _parse_values(_read_values(device.serial, property_name, request.area_id))
    applied = next(
        (value for value in values if value.area_id == request.area_id), None
    )

    return VehiclePropertyUpdateResult(
        success=True,
        device_id=device.serial,
        property_name=property_name,
        area_id=request.area_id,
        requested_value=requested,
        applied_value=_format_value(applied) if applied else None,
        message=f"{property_name} updated.",
    )


@mcp.tool()
def vehicle_inject_event(request: InjectVehicleEventRequest) -> VehicleEventResult:
    """Inject a synthetic VHAL event for the given property.

    This is the tool for exercising HMI reactions to changing signals such as
    speed, gear or parking brake. It uses car_service inject-vhal-event and does
    not require the property to be writable.
    """

    device = adb.resolve_device(request.device_id, DeviceRole.HMI)
    property_name = _safe_property(request.property_name)
    command = (
        "cmd car_service inject-vhal-event "
        f"{property_name} {request.area_id} {shlex.quote(request.data)}"
    )
    if request.delay_s > 0:
        command += f" -t {request.delay_s:g}"

    output = adb.shell(device.serial, command)
    return VehicleEventResult(
        success=True,
        action="inject_vehicle_event",
        device_id=device.serial,
        message=output.splitlines()[0]
        if output
        else f"Injected event for {property_name}.",
    )
