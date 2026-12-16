"""Tests for the output parsers that turn adb text into contract models.

Samples marked VERBATIM were captured from a real device (Android Studio
AAOS emulator, Android 13, production build) with ``adb shell dumpsys``.
They pin the adapter to formats the device actually emits, including the
ones the previous parser got wrong (no ``displayId`` in DisplayDeviceInfo,
hex access/changeMode in the vehicle catalogue).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from aata_mcp.adapters.emulator import (
    _parse_carservice_configs,
    _parse_displays,
    _parse_signal_value,
    _parse_signal_values,
    _parse_text_blocks,
    _parse_vehicle_catalogue,
)
from aata_mcp.contract.models import VehicleAccess, VehicleChangeMode

# VERBATIM: `adb shell dumpsys display` on the reference AAOS emulator.
DISPLAY_DUMP = """mViewports=[DisplayViewport{type=INTERNAL, valid=true, isActive=true, displayId=0, uniqueId='local:4619827259835644672', physicalPort=0, orientation=0, logicalFrame=Rect(0, 0 - 3904, 1320), physicalFrame=Rect(0, 0 - 3904, 1320), deviceWidth=3904, deviceHeight=1320}]
DisplayDeviceInfo{"Built-in Screen": uniqueId="local:4619827259835644672", 3904 x 1320, modeId 1, defaultModeId 1, supportedModes [{id=1, width=3904, height=1320, fps=60.000004, alternativeRefreshRates=[]}], colorMode 0, supportedColorModes [0], hdrCapabilities HdrCapabilities{mSupportedHdrTypes=[], mMaxLuminance=500.0, mMaxAverageLuminance=500.0, mMinLuminance=0.0}, allmSupported false, gameContentTypeSupported false, density 240, 240.0 x 240.0 dpi, appVsyncOff 1000000, presDeadline 16666666, touch INTERNAL, rotation 0, type INTERNAL, address {port=0, model=0x401cec6a7a2b7b}, deviceProductInfo DeviceProductInfo{name=EMU_display_0, manufacturerPnpId=GGL, productId=1, modelYear=null, manufactureDate=ManufactureDate{week=27, year=2006}, connectionToSinkType=0}, state ON, committedState ON, frameRateOverride , brightnessMinimum 0.0, brightnessMaximum 1.0, brightnessDefault 0.39763778, FLAG_ALLOWED_TO_BE_DEFAULT_DISPLAY, FLAG_ROTATES_WITH_CONTENT, FLAG_SECURE, FLAG_SUPPORTS_PROTECTED_BUFFERS, installOrientation 0}
"""


def test_parse_displays_real_aaos_format() -> None:
    displays = _parse_displays(DISPLAY_DUMP)

    assert len(displays) == 1
    display = displays[0]
    assert display.screen.id == "main"
    assert display.screen.label == "Built-in Screen"
    assert (display.screen.width, display.screen.height) == (3904, 1320)
    assert display.screen.rotation_degrees == 0
    assert display.screen.primary is True
    # screencap/screenrecord -d wants the SurfaceFlinger id, which is the
    # numeric part of the local:<id> unique id -- not the logical id 0.
    assert display.logical_id == 0
    assert display.sf_id == "4619827259835644672"


def test_parse_displays_multi_screen_virtual_and_off() -> None:
    # Same field order as the verbatim sample, with a second internal
    # display, a virtual (mirror) display and a switched-off display.
    output = """
    mViewports=[DisplayViewport{type=INTERNAL, valid=true, isActive=true, displayId=0, uniqueId='local:111', physicalPort=0, orientation=0, logicalFrame=Rect(0, 0 - 1280, 720), physicalFrame=Rect(0, 0 - 1280, 720), deviceWidth=1280, deviceHeight=720}, DisplayViewport{type=VIRTUAL, valid=true, isActive=true, displayId=1, uniqueId='virtual:1', physicalPort=0, orientation=0, logicalFrame=Rect(0, 0 - 320, 240), physicalFrame=Rect(0, 0 - 320, 240), deviceWidth=320, deviceHeight=240}, DisplayViewport{type=INTERNAL, valid=true, isActive=false, displayId=2, uniqueId='local:222', physicalPort=1, orientation=1, logicalFrame=Rect(0, 0 - 800, 480), physicalFrame=Rect(0, 0 - 800, 480), deviceWidth=800, deviceHeight=480}, DisplayViewport{type=EXTERNAL, valid=true, isActive=false, displayId=3, uniqueId='local:333', physicalPort=2, orientation=0, logicalFrame=Rect(0, 0 - 640, 480), physicalFrame=Rect(0, 0 - 640, 480), deviceWidth=640, deviceHeight=480}]
    DisplayDeviceInfo{"Main": uniqueId="local:111", 1280 x 720, modeId 1, rotation 0, type INTERNAL, address {port=0}, state ON, committedState ON}
    DisplayDeviceInfo{"Mirror": uniqueId="virtual:1", 320 x 240, modeId 1, rotation 0, type VIRTUAL, address {port=0}, state ON, committedState ON}
    DisplayDeviceInfo{"Passenger": uniqueId="local:222", 800 x 480, modeId 1, rotation 1, type INTERNAL, address {port=1}, state ON, committedState ON}
    DisplayDeviceInfo{"Offscreen": uniqueId="local:333", 640 x 480, modeId 1, rotation 0, type EXTERNAL, address {port=2}, state OFF, committedState OFF}
    """

    displays = _parse_displays(output)

    assert [item.screen.id for item in displays] == ["main", "display-2"]
    assert displays[0].screen.primary is True
    assert displays[0].sf_id == "111"
    assert displays[1].screen.label == "Passenger"
    assert displays[1].screen.rotation_degrees == 90
    assert displays[1].sf_id == "222"
    assert displays[1].screen.primary is False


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


# VERBATIM excerpts: `adb shell dumpsys car_service` on the same device
# (VehiclePropConfig entries + PropertyHalService property list).
CAR_DUMP = """android.hardware.automotive.vehicle.VehiclePropConfig{prop: 358614275, access: 3, changeMode: 1, areaConfigs: [android.hardware.automotive.vehicle.VehicleAreaConfig{areaId: 49, minInt32Value: 0, maxInt32Value: 0, minInt64Value: 0, maxInt64Value: 0, minFloatValue: 13.888889, maxFloatValue: 30.555557}, android.hardware.automotive.vehicle.VehicleAreaConfig{areaId: 68, minInt32Value: 0, maxInt32Value: 0, minInt64Value: 0, maxInt64Value: 0, minFloatValue: 13.888889, maxFloatValue: 30.555557}], configArray: [140, 310, 5, 570, 870, 10], configString: , minSampleRate: 0.0, maxSampleRate: 0.0}
android.hardware.automotive.vehicle.VehiclePropConfig{prop: 289408000, access: 1, changeMode: 1, areaConfigs: [], configArray: [4, 1, 2, 8], configString: , minSampleRate: 0.0, maxSampleRate: 0.0}
Property:0x15600503, Property name:HVAC_TEMPERATURE_SET, access:0x3, changeMode:0x1, config:[140, 310, 5, 570, 870, 10], fs min:0.000000, fs max:0.000000
Property:0x11400400, Property name:GEAR_SELECTION, access:0x1, changeMode:0x1, config:[4, 1, 2, 8], fs min:0.000000, fs max:0.000000
Property:0x11600207, Property name:PERF_VEHICLE_SPEED, access:0x1, changeMode:0x2, config:[], fs min:1.000000, fs max:10.000000
Property:0x11400f02, Property name:CABIN_LIGHTS_SWITCH, access:0x3, changeMode:0x1, config:[], fs min:0.000000, fs max:0.000000
areaId:0x0, f min:0.000000, f max:0.000000, i min:0, i max:1, i64 min:0, i64 max:0
"""


def test_parse_vehicle_catalogue_real_dumpsys_format() -> None:
    signals = _parse_vehicle_catalogue(CAR_DUMP)
    by_name = {signal.name: signal for signal in signals}

    temperature = by_name["HVAC_TEMPERATURE_SET"]
    assert temperature.id == 0x15600503
    assert temperature.access == VehicleAccess.READ_WRITE
    assert temperature.change_mode == VehicleChangeMode.ON_CHANGE
    # group/value_type are not reported by dumpsys: they must stay None
    # rather than be invented.
    assert temperature.group is None
    assert temperature.value_type is None
    assert [
        (area.id, area.min_value, area.max_value) for area in temperature.areas
    ] == [
        (49, 13.888889, 30.555557),
        (68, 13.888889, 30.555557),
    ]
    # config_values are the raw declared integers, nothing more.
    assert temperature.config_values == [140, 310, 5, 570, 870, 10]

    gear = by_name["GEAR_SELECTION"]
    assert gear.access == VehicleAccess.READ
    assert gear.config_values == [4, 1, 2, 8]
    # VehiclePropConfig carries no areaConfigs for this global property.
    assert [(area.id, area.name) for area in gear.areas] == [(0, "GLOBAL")]

    speed = by_name["PERF_VEHICLE_SPEED"]
    assert speed.change_mode == VehicleChangeMode.CONTINUOUS

    cabin = by_name["CABIN_LIGHTS_SWITCH"]
    assert cabin.access == VehicleAccess.READ_WRITE
    assert [(area.id, area.min_value, area.max_value) for area in cabin.areas] == [
        (0, 0.0, 1.0)
    ]


def test_parse_carservice_configs_fallback_format() -> None:
    # Fallback for builds where the dumpsys catalogue is unavailable:
    # `cmd car_service get-carpropertyconfig` text format.
    output = """
    Property: HVAC_TEMPERATURE_SET(0x00000500), group:HVAC(0x00000100), valueType:FLOAT(0x00000008)
      access:READ_WRITE(0x00000003), changeMode:ON_CHANGE(0x00000001), configArray:[16, 30]
      areaId:ROW_1_LEFT(0x00000005), access:READ_WRITE(0x00000003), f min:16.0, f max:30.0
    Property: DOOR_OPEN(0x00000100), group:DOOR(0x00000100), valueType:BOOLEAN(0x00000001)
      access:READ(0x00000001), changeMode:ON_CHANGE(0x00000001), configArray:[]
      areaId:GLOBAL(0x00000000), access:READ(0x00000001), f min:0, f max:0
    """

    signals = _parse_carservice_configs(output)

    assert [signal.name for signal in signals] == [
        "HVAC_TEMPERATURE_SET",
        "DOOR_OPEN",
    ]
    temperature = signals[0]
    assert temperature.id == 0x500
    assert temperature.group == "HVAC"
    assert temperature.value_type == "FLOAT"
    assert temperature.access == VehicleAccess.READ_WRITE
    assert temperature.change_mode == VehicleChangeMode.ON_CHANGE
    assert temperature.config_values == [16, 30]
    assert [(area.id, area.name) for area in temperature.areas] == [(5, "ROW_1_LEFT")]
    assert signals[1].access == VehicleAccess.READ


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
