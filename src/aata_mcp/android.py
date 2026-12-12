"""Android helpers shared by HMI, environment and external-device tools."""

from __future__ import annotations

import re
import shlex
import time
import xml.etree.ElementTree as ET

from aata_mcp import adb
from aata_mcp.adb import AdbError
from aata_mcp.models.common import ScreenBounds
from aata_mcp.models.ui import (
    ApplicationStatus,
    ResumedActivity,
    ScrollDirection,
    StatusBarAction,
    SystemStatus,
    TapElementRequest,
    UiElement,
    UiHierarchyResult,
    VisibleTextResult,
)

_BOUNDS_RE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*$")
_COMPONENT_RE = re.compile(r"^[A-Za-z0-9_.$]+(?:/[A-Za-z0-9_.$]+)?$")
_INTENT_ACTION_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.]+$")
_DISPLAY_RE = re.compile(r"^Display #(\d+)")
_RESUMED_RE = re.compile(
    r"topResumedActivity=ActivityRecord\{[^ ]+ u(\d+) ([^ ]+) t(\d+)\}"
)
_BATTERY_STATUS = {
    1: "unknown",
    2: "charging",
    3: "discharging",
    4: "not_charging",
    5: "full",
}
_STATUS_BAR_COMMANDS = {
    StatusBarAction.EXPAND_NOTIFICATIONS: "expand-notifications",
    StatusBarAction.EXPAND_SETTINGS: "expand-settings",
    StatusBarAction.COLLAPSE: "collapse",
}


def _input_command(display_id: int | None, command: str) -> str:
    prefix = f"input -d {display_id}" if display_id is not None else "input"
    return f"{prefix} {command}"


def _keycode(key: str) -> str:
    value = key.strip()
    if value.isdigit():
        return value

    value = value.upper()
    if not value.startswith("KEYCODE_"):
        value = f"KEYCODE_{value}"
    if not re.fullmatch(r"KEYCODE_[A-Z0-9_]+", value):
        raise AdbError(
            f"Invalid key name: {key!r}. Use an Android key code name or number."
        )
    return value


def _validate_package(package: str) -> str:
    if not _PACKAGE_RE.fullmatch(package):
        raise AdbError(f"Invalid Android package name: {package!r}.")
    return package


def _component(package: str, activity: str | None) -> str:
    package = _validate_package(package)
    if activity is None:
        raise AdbError(
            "An activity is required when the launcher activity cannot be resolved."
        )
    if not _COMPONENT_RE.fullmatch(activity):
        raise AdbError(f"Invalid activity component: {activity!r}.")

    if "/" in activity:
        return activity
    return f"{package}/{activity}"


def tap(serial: str, x: int, y: int, display_id: int | None = None) -> None:
    adb.shell(serial, _input_command(display_id, f"tap {x} {y}"))


def long_press(
    serial: str,
    x: int,
    y: int,
    duration_ms: int,
    display_id: int | None = None,
) -> None:
    adb.shell(
        serial,
        _input_command(display_id, f"swipe {x} {y} {x} {y} {duration_ms}"),
    )


def swipe(
    serial: str,
    from_x: int,
    from_y: int,
    to_x: int,
    to_y: int,
    duration_ms: int = 300,
    display_id: int | None = None,
) -> None:
    adb.shell(
        serial,
        _input_command(
            display_id,
            f"swipe {from_x} {from_y} {to_x} {to_y} {duration_ms}",
        ),
    )


def get_screen_size(serial: str) -> tuple[int, int] | None:
    match = re.search(r"Physical size:\s*(\d+)x(\d+)", adb.shell(serial, "wm size"))
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2))


def scroll(
    serial: str,
    direction: ScrollDirection,
    distance: float = 0.6,
    duration_ms: int = 300,
    display_id: int | None = None,
) -> None:
    """Scroll with a swipe through the middle of the screen."""

    size = get_screen_size(serial)
    if size is None:
        raise AdbError("Could not determine the screen size for scrolling.")

    width, height = size
    center_x, center_y = width // 2, height // 2
    span_x = max(1, int((width - 2 * width * 0.1) * distance / 2))
    span_y = max(1, int((height - 2 * height * 0.1) * distance / 2))

    if direction == ScrollDirection.UP:
        from_x, from_y, to_x, to_y = (
            center_x,
            center_y + span_y,
            center_x,
            center_y - span_y,
        )
    elif direction == ScrollDirection.DOWN:
        from_x, from_y, to_x, to_y = (
            center_x,
            center_y - span_y,
            center_x,
            center_y + span_y,
        )
    elif direction == ScrollDirection.LEFT:
        from_x, from_y, to_x, to_y = (
            center_x + span_x,
            center_y,
            center_x - span_x,
            center_y,
        )
    else:
        from_x, from_y, to_x, to_y = (
            center_x - span_x,
            center_y,
            center_x + span_x,
            center_y,
        )

    swipe(
        serial,
        from_x,
        from_y,
        to_x,
        to_y,
        duration_ms,
        display_id,
    )


def rotate_controller(serial: str, steps: int) -> None:
    adb.shell(serial, f"input scroll --axis SCROLL,{steps}")


def press_controller(serial: str, long_press: bool = False) -> None:
    flag = "--longpress " if long_press else ""
    adb.shell(serial, f"input keyevent {flag}KEYCODE_DPAD_CENTER")


def press_button(serial: str, button: str, display_id: int | None = None) -> None:
    keycode = (
        button.upper() if button.startswith("KEYCODE_") else f"KEYCODE_{button.upper()}"
    )
    adb.shell(serial, _input_command(display_id, f"keyevent {keycode}"))


def press_key(
    serial: str,
    key: str,
    *,
    long_press: bool = False,
    display_id: int | None = None,
) -> None:
    flag = "--longpress " if long_press else ""
    adb.shell(serial, _input_command(display_id, f"keyevent {flag}{_keycode(key)}"))


def enter_text(serial: str, text: str, display_id: int | None = None) -> None:
    if "\n" in text or "\r" in text:
        raise AdbError("Text input does not support newlines.")
    encoded = text.replace(" ", "%s")
    adb.shell(serial, _input_command(display_id, f"text {shlex.quote(encoded)}"))


def _bounds(value: str | None) -> ScreenBounds | None:
    if not value:
        return None
    match = _BOUNDS_RE.fullmatch(value.strip())
    if match is None:
        return None
    x1, y1, x2, y2 = (int(item) for item in match.groups())
    return ScreenBounds(
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        width=max(0, x2 - x1),
        height=max(0, y2 - y1),
    )


def _optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _node_to_element(node: ET.Element) -> UiElement:
    attrs = node.attrib
    return UiElement(
        index=int(attrs.get("index", "0")),
        text=_optional(attrs.get("text")),
        content_description=_optional(attrs.get("content-desc")),
        resource_id=_optional(attrs.get("resource-id")),
        class_name=attrs.get("class", ""),
        package=_optional(attrs.get("package")),
        clickable=attrs.get("clickable") == "true",
        long_clickable=attrs.get("long-clickable") == "true",
        enabled=attrs.get("enabled", "true") == "true",
        focusable=attrs.get("focusable") == "true",
        focused=attrs.get("focused") == "true",
        scrollable=attrs.get("scrollable") == "true",
        selected=attrs.get("selected") == "true",
        checked=attrs.get("checked") == "true",
        checkable=attrs.get("checkable") == "true",
        bounds=_bounds(attrs.get("bounds")),
    )


def _meaningful(element: UiElement) -> bool:
    return bool(
        element.text
        or element.content_description
        or element.resource_id
        or element.clickable
        or element.long_clickable
        or element.scrollable
        or element.focusable
        or element.selected
        or element.checkable
    )


def _read_ui_dump(serial: str) -> tuple[ET.Element, int]:
    remote = "/sdcard/aata_ui_dump.xml"
    adb.shell(serial, f"uiautomator dump {remote}", timeout=20)
    try:
        xml_text = adb.shell(serial, f"cat {remote}", timeout=20)
    finally:
        try:
            adb.shell(serial, f"rm -f {remote}")
        except AdbError:
            pass

    if not xml_text.startswith("<?xml"):
        raise AdbError("uiautomator did not return a UI hierarchy.")

    root = ET.fromstring(xml_text)
    rotation = int(root.attrib.get("rotation", "0"))
    return root, rotation


def get_foreground_application(serial: str) -> ApplicationStatus:
    """Return the top resumed activity for each display."""

    output = adb.shell(serial, "dumpsys activity activities")
    resumed: list[ResumedActivity] = []
    current_display: int | None = None
    seen_displays: set[int] = set()

    for raw_line in output.splitlines():
        line = raw_line.strip()
        display_match = _DISPLAY_RE.match(line)
        if display_match is not None:
            current_display = int(display_match.group(1))
            continue

        if current_display is None or current_display in seen_displays:
            continue

        match = _RESUMED_RE.search(line)
        if match is None:
            continue

        user_id, component, task_id = match.groups()
        package, activity = component.split("/", 1)
        if activity.startswith("."):
            activity = f"{package}{activity}"

        resumed.append(
            ResumedActivity(
                display_id=current_display,
                package=package,
                activity=activity,
                user_id=int(user_id),
                task_id=int(task_id),
            )
        )
        seen_displays.add(current_display)

    by_display = {item.display_id: item for item in resumed}
    focus = by_display.get(0) or (resumed[0] if resumed else None)
    return ApplicationStatus(
        device_id=serial,
        package=focus.package if focus else None,
        activity=focus.activity if focus else None,
        display_id=focus.display_id if focus else 0,
        resumed_activities=resumed,
    )


def get_ui_hierarchy(
    serial: str,
    *,
    include_layout: bool = False,
    max_elements: int = 200,
) -> UiHierarchyResult:
    """Dump and process the current UI hierarchy."""

    root, rotation = _read_ui_dump(serial)

    elements = [_node_to_element(node) for node in root.iter("node")]
    if not include_layout:
        elements = [element for element in elements if _meaningful(element)]

    total = len(elements)
    elements = elements[:max_elements]

    try:
        application = get_foreground_application(serial)
    except AdbError:
        application = None

    return UiHierarchyResult(
        device_id=serial,
        package=application.package if application else None,
        activity=application.activity if application else None,
        rotation=rotation,
        elements=elements,
        element_count=len(elements),
        truncated=total > len(elements),
    )


def get_visible_text(serial: str, max_elements: int = 200) -> VisibleTextResult:
    """Return unique visible text and content descriptions."""

    hierarchy = get_ui_hierarchy(serial, max_elements=max_elements)
    texts: list[str] = []
    seen: set[str] = set()
    for element in hierarchy.elements:
        for value in (element.text, element.content_description):
            if value and value not in seen:
                seen.add(value)
                texts.append(value)

    return VisibleTextResult(
        device_id=serial,
        package=hierarchy.package,
        activity=hierarchy.activity,
        texts=texts,
        count=len(texts),
    )


def _element_matches(element: UiElement, request: TapElementRequest) -> bool:
    if request.text is not None and element.text != request.text:
        return False
    if request.text_contains is not None and (
        request.text_contains.casefold() not in (element.text or "").casefold()
    ):
        return False
    if request.content_description is not None and (
        request.content_description.casefold()
        not in (element.content_description or "").casefold()
    ):
        return False
    return request.resource_id is None or (
        request.resource_id.casefold() in (element.resource_id or "").casefold()
    )


def find_element(serial: str, request: TapElementRequest) -> UiElement:
    """Find one UI element by selector, in tree order."""

    root, _ = _read_ui_dump(serial)
    matches = [
        element
        for element in (_node_to_element(node) for node in root.iter("node"))
        if _meaningful(element) and _element_matches(element, request)
    ]
    if not matches:
        raise AdbError("No UI element matched the selector.")
    if request.occurrence >= len(matches):
        raise AdbError(
            f"Only {len(matches)} element(s) matched; "
            f"occurrence {request.occurrence} is out of range."
        )
    return matches[request.occurrence]


def tap_element(
    serial: str,
    request: TapElementRequest,
    display_id: int | None = None,
) -> tuple[UiElement, int, int]:
    """Find a UI element and tap its center."""

    element = find_element(serial, request)
    if element.bounds is None:
        raise AdbError("The matched UI element has no tappable bounds.")
    x = (element.bounds.x1 + element.bounds.x2) // 2
    y = (element.bounds.y1 + element.bounds.y2) // 2
    tap(serial, x, y, display_id)
    return element, x, y


def get_system_status(serial: str) -> SystemStatus:
    """Collect a compact system snapshot without returning raw dumps."""

    battery = adb.shell(serial, "dumpsys battery")
    level_match = re.search(r"^\s*level:\s*(\d+)", battery, re.MULTILINE)
    status_match = re.search(r"^\s*status:\s*(\d+)", battery, re.MULTILINE)
    charging = bool(
        re.search(
            r"^\s*(?:AC|USB|Wireless|Dock) powered:\s*true",
            battery,
            re.MULTILINE,
        )
    )

    size = get_screen_size(serial)
    density_match = re.search(
        r"Physical density:\s*(\d+)", adb.shell(serial, "wm density")
    )
    uptime_text = adb.shell(serial, "cat /proc/uptime").split()
    uptime = float(uptime_text[0]) if uptime_text else None

    current_user_text = adb.shell(serial, "am get-current-user").strip()
    current_user = int(current_user_text) if current_user_text.isdigit() else None

    sdk_text = adb.getprop(serial, "ro.build.version.sdk")
    try:
        sdk = int(sdk_text) if sdk_text else None
    except ValueError:
        sdk = None

    return SystemStatus(
        device_id=serial,
        model=adb.getprop(serial, "ro.product.model") or None,
        product=adb.getprop(serial, "ro.product.name") or None,
        android_release=adb.getprop(serial, "ro.build.version.release") or None,
        sdk=sdk,
        uptime_seconds=round(uptime, 1) if uptime is not None else None,
        battery_level=int(level_match.group(1)) if level_match else None,
        battery_status=(
            _BATTERY_STATUS.get(int(status_match.group(1)), "unknown")
            if status_match
            else None
        ),
        charging=charging,
        screen_on="mWakefulness=Awake" in adb.shell(serial, "dumpsys power"),
        screen_width=size[0] if size else None,
        screen_height=size[1] if size else None,
        density=int(density_match.group(1)) if density_match else None,
        current_user=current_user,
        boot_completed=adb.getprop(serial, "sys.boot_completed") == "1",
        user_setup_complete=adb.shell(serial, "settings get secure user_setup_complete")
        == "1",
    )


def get_bluetooth_enabled(serial: str) -> bool:
    return adb.shell(serial, "settings get global bluetooth_on").strip() == "1"


def set_bluetooth_enabled(serial: str, enabled: bool, timeout_s: float = 10.0) -> bool:
    """Toggle Bluetooth and wait for the adapter state to settle."""

    adb.shell(
        serial,
        f"cmd bluetooth_manager {'enable' if enabled else 'disable'}",
        timeout=20,
    )
    expected = "1" if enabled else "0"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if adb.shell(serial, "settings get global bluetooth_on").strip() == expected:
            return True
        time.sleep(0.5)
    return False


def get_keyguard_showing(serial: str) -> bool | None:
    output = adb.shell(serial, "dumpsys window policy")
    match = re.search(r"^\s*showing=(true|false)\b", output, re.MULTILINE)
    return match.group(1) == "true" if match is not None else None


def wake_and_unlock(serial: str, *, swipe_up: bool = True) -> bool | None:
    """Wake the device and try to dismiss the keyguard."""

    adb.shell(serial, "input keyevent KEYCODE_WAKEUP")
    try:
        adb.shell(serial, "wm dismiss-keyguard")
    except AdbError:
        pass

    keyguard = get_keyguard_showing(serial)
    if swipe_up and keyguard is not False:
        size = get_screen_size(serial)
        if size is not None:
            width, height = size
            swipe(
                serial,
                width // 2,
                int(height * 0.8),
                width // 2,
                int(height * 0.25),
                250,
            )
        keyguard = get_keyguard_showing(serial)
    return keyguard


def control_status_bar(serial: str, action: StatusBarAction) -> None:
    """Open or close the system UI notification panel."""

    output = adb.shell(serial, f"cmd statusbar {_STATUS_BAR_COMMANDS[action]}")
    if "Unknown command" in output or "Error" in output:
        raise AdbError(f"Status bar command failed: {output.strip()}")


def start_intent_action(serial: str, action: str) -> None:
    """Start an activity by intent action, for example a settings screen."""

    if not _INTENT_ACTION_RE.fullmatch(action):
        raise AdbError(f"Invalid intent action: {action!r}.")
    output = adb.shell(serial, f"am start -W -a {action}")
    if re.search(r"^Error|Error type|Exception", output, re.MULTILINE):
        last_line = output.strip().splitlines()[-1] if output.strip() else "no output"
        raise AdbError(f"Failed to start {action}: {last_line}")


def resolve_launcher_activity(serial: str, package: str) -> str:
    package = _validate_package(package)
    commands = (
        f"cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {package}",
        (
            "cmd package resolve-activity --brief -a android.intent.action.MAIN "
            f"-c android.intent.category.DEFAULT {package}"
        ),
        f"cmd package resolve-activity --brief {package}",
    )
    for command in commands:
        output = adb.shell(serial, command)
        component = output.splitlines()[-1].strip() if output else ""
        if "No activity found" not in output and "/" in component:
            return component
    raise AdbError(
        f"No launchable activity found for package '{package}'. "
        "Pass an explicit activity to the tool."
    )


def start_app(serial: str, package: str, activity: str | None = None) -> str:
    """Start an app and return a short status line."""

    component = (
        resolve_launcher_activity(serial, package)
        if activity is None
        else _component(package, activity)
    )
    output = adb.shell(serial, f"am start -W -n {component}")
    if "Status: ok" not in output and "Activity not started" not in output:
        raise AdbError(
            f"Failed to start {component}: {output.splitlines()[-1] if output else 'no output'}"
        )
    return component


def send_notification(serial: str, title: str, text: str, tag: str) -> None:
    command = (
        "cmd notification post -S bigtext "
        f"-t {shlex.quote(title)} {shlex.quote(tag)} {shlex.quote(text)}"
    )
    adb.shell(serial, command)


def reset_to_home(serial: str, *, stop_package: str | None = None) -> None:
    """Wake the device, dismiss the keyguard and return to the launcher."""

    adb.shell(serial, "input keyevent KEYCODE_WAKEUP")
    try:
        adb.shell(serial, "wm dismiss-keyguard")
    except AdbError:
        pass
    if stop_package:
        try:
            adb.shell(serial, f"am force-stop {stop_package}")
        except AdbError:
            pass
    adb.shell(serial, "input keyevent KEYCODE_HOME")
