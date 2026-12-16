"""Tests for the output parsers that turn adb text into contract models."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from aata_mcp.adapters.emulator import (
    _parse_displays,
    _parse_signal_configs,
    _parse_signal_value,
    _parse_signal_values,
    _parse_text_blocks,
)


def test_parse_displays_skips_virtual_and_orders_primary_first() -> None:
    output = """
    DisplayDeviceInfo{"Main": uniqueId="local:0", 1280 x 720, rotation 0, type INTERNAL, displayId 0}
    DisplayDeviceInfo{"Passenger": uniqueId="local:2", 800 x 480, rotation 0, type INTERNAL, displayId 2}
    DisplayDeviceInfo{"Virtual": uniqueId="virtual:1", 320 x 240, rotation 0, type VIRTUAL, displayId 1}
    """

    screens = _parse_displays(output)

    assert [screen.id for screen in screens] == ["main", "display-2"]
    assert screens[0].primary is True
    assert (screens[0].width, screens[0].height) == (1280, 720)
    assert screens[1].primary is False


def test_parse_text_blocks_drops_hidden_nodes_and_duplicate_labels() -> None:
    root = ET.fromstring(
        """
        <hierarchy>
          <node text="Climate" content-desc="Climate" bounds="[10,20][210,80]" displayed="true" />
          <node text="" content-desc="Temperature 21" bounds="[10,100][310,160]" displayed="true" />
          <node text="Hidden" bounds="[0,0][10,10]" displayed="false" />
          <node text="No bounds" bounds="" displayed="true" />
        </hierarchy>
        """
    )

    blocks = _parse_text_blocks(root)

    assert [block.text for block in blocks] == ["Climate", "Temperature 21"]
    assert (blocks[0].x, blocks[0].y) == (10, 20)
    assert (blocks[0].width, blocks[0].height) == (200, 60)


def test_parse_signal_configs_reads_area_and_allowed_values() -> None:
    output = """
Property: HVAC_TEMPERATURE_SET(0x00000500), group:HVAC(0x00000100), valueType:FLOAT(0x00000008)
  access:READ_WRITE(0x00000003), changeMode:ON_CHANGE(0x00000001), configArray:[16, 30]
  areaId:ROW_1_LEFT(0x00000005), access:READ_WRITE(0x00000003), f min:16.0, f max:30.0
Property: DOOR_OPEN(0x00000100), group:DOOR(0x00000100), valueType:BOOLEAN(0x00000001)
  access:READ(0x00000001), changeMode:ON_CHANGE(0x00000001), configArray:[]
  areaId:GLOBAL(0x00000000), access:READ(0x00000001), f min:0, f max:0
"""

    signals = _parse_signal_configs(output)

    assert [signal.name for signal in signals] == [
        "HVAC_TEMPERATURE_SET",
        "DOOR_OPEN",
    ]
    temperature = signals[0]
    assert temperature.id == 0x500
    assert temperature.group == "HVAC"
    assert temperature.value_type == "FLOAT"
    assert temperature.access == "READ_WRITE"
    assert temperature.change_mode == "ON_CHANGE"
    assert temperature.allowed_values == [16, 30]
    assert [(area.id, area.name) for area in temperature.areas] == [(5, "ROW_1_LEFT")]
    assert signals[1].access == "READ"


def test_parse_signal_value_recognises_scalar_types() -> None:
    assert _parse_signal_value("TRUE") == (True, None)
    assert _parse_signal_value("FALSE") == (False, None)
    assert _parse_signal_value("21") == (21, None)
    assert _parse_signal_value("21.5 C") == (21.5, "C")
    assert _parse_signal_value("GEAR_DRIVE(1)") == ("GEAR_DRIVE", None)
    assert _parse_signal_value("some text") == ("some text", None)
    assert _parse_signal_value("") == ("", None)


def test_parse_signal_values_reads_one_hal_line() -> None:
    output = (
        "HalPropValue{Property ID: HVAC_TEMPERATURE_SET(0x00000500), "
        "Area ID: ROW_1_LEFT(0x00000005), ElapsedRealtimeNanos: 123, "
        "Status: AVAILABLE(0x00000001), Value: 21.5 C}"
    )

    values = _parse_signal_values(output)

    assert len(values) == 1
    value = values[0]
    assert value.name == "HVAC_TEMPERATURE_SET"
    assert value.id == 0x500
    assert value.area == 5
    assert value.area_name == "ROW_1_LEFT"
    assert value.status == "AVAILABLE"
    assert value.value == 21.5
    assert value.unit == "C"
