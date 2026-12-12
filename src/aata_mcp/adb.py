"""Thin, typed wrapper around the adb command line tool."""

from __future__ import annotations

import os
import subprocess
import time

from mcp.server.mcpserver.exceptions import ToolError

from aata_mcp.models.common import DeviceInfo, DeviceRole

ADB_BIN = os.getenv("ADB_BIN", "adb")
DEFAULT_TIMEOUT = 30.0


class AdbError(ToolError):
    """A failure that the agent can fix, such as a missing device."""


def _as_text(value: bytes | str) -> str:
    return value.decode(errors="replace") if isinstance(value, bytes) else value


def run(
    args: list[str],
    *,
    serial: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    binary: bool = False,
) -> bytes | str:
    """Run one adb command and return stdout."""

    command = [ADB_BIN]
    if serial:
        command.extend(["-s", serial])
    command.extend(args)

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=not binary,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise AdbError(f"adb executable not found: {ADB_BIN}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AdbError(
            f"adb command timed out after {timeout:g}s: {' '.join(command)}"
        ) from exc

    if completed.returncode != 0:
        stderr = _as_text(completed.stderr).strip()
        stdout = _as_text(completed.stdout).strip()
        detail = stderr or stdout or f"exit code {completed.returncode}"
        raise AdbError(f"adb command failed: {detail}")

    return completed.stdout


def shell(serial: str, command: str, *, timeout: float = DEFAULT_TIMEOUT) -> str:
    """Run a command inside the device shell and strip the output."""

    return str(run(["shell", command], serial=serial, timeout=timeout)).strip()


def exec_out(
    serial: str, args: list[str], *, timeout: float = DEFAULT_TIMEOUT
) -> bytes:
    """Run an adb exec-out command and return raw bytes."""

    result = run(["exec-out", *args], serial=serial, timeout=timeout, binary=True)
    assert isinstance(result, bytes)
    return result


def pull(
    serial: str, remote: str, local: str, *, timeout: float = DEFAULT_TIMEOUT
) -> None:
    """Copy a file from the device."""

    run(["pull", remote, local], serial=serial, timeout=timeout)


def getprop(serial: str, name: str) -> str:
    """Read one Android system property."""

    value = shell(serial, f"getprop {name}")
    return value.strip().strip("[]")


def get_state(serial: str) -> str | None:
    """Return the ADB state for a serial, or None when it is not attached."""

    try:
        return str(run(["get-state"], serial=serial, timeout=10)).strip()
    except AdbError:
        return None


def _read_device_props(serial: str) -> dict[str, str]:
    names = {
        "model": "ro.product.model",
        "product": "ro.product.name",
        "device": "ro.product.device",
        "characteristics": "ro.build.characteristics",
        "release": "ro.build.version.release",
        "sdk": "ro.build.version.sdk",
    }
    command = "; ".join(f"getprop {prop}" for prop in names.values())
    try:
        values = shell(serial, command, timeout=10).splitlines()
    except AdbError:
        return {}

    # Keep alignment even when getprop prints an empty value for one property.
    if len(values) < len(names):
        values.extend([""] * (len(names) - len(values)))

    return {key: values[index].strip().strip("[]") for index, key in enumerate(names)}


def _device_info(serial: str, state: str, attrs: dict[str, str]) -> DeviceInfo:
    props: dict[str, str] = {}
    if state == "device":
        props = _read_device_props(serial)

    characteristics = [
        item.strip()
        for item in props.get("characteristics", "").split(",")
        if item.strip()
    ]
    is_automotive = "automotive" in characteristics
    role = DeviceRole.HMI if is_automotive else DeviceRole.SMARTPHONE
    if state != "device":
        role = DeviceRole.ANY

    model = props.get("model") or attrs.get("model")
    product = props.get("product") or attrs.get("product")
    device = props.get("device") or attrs.get("device")
    sdk_value = props.get("sdk")
    try:
        sdk = int(sdk_value) if sdk_value else None
    except ValueError:
        sdk = None

    description = f"{model or product or device or 'Android device'} ({serial})"
    if state != "device":
        description = f"{description} [{state}]"

    return DeviceInfo(
        serial=serial,
        state=state,
        role=role,
        is_automotive=is_automotive,
        product=product,
        model=model,
        device=device,
        transport_id=attrs.get("transport_id"),
        android_release=props.get("release"),
        sdk=sdk,
        characteristics=characteristics,
        description=description,
    )


def list_devices() -> list[DeviceInfo]:
    """List every device known to the local ADB server."""

    output = str(run(["devices", "-l"], timeout=15))
    devices: list[DeviceInfo] = []

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("List of devices", "*")):
            continue

        parts = line.split()
        if len(parts) < 2:
            continue

        serial, state = parts[0], parts[1]
        attrs = {
            key: value
            for token in parts[2:]
            if ":" in token
            for key, value in [token.split(":", 1)]
        }
        devices.append(_device_info(serial, state, attrs))

    return devices


def resolve_device(
    device_id: str | None = None, role: DeviceRole = DeviceRole.ANY
) -> DeviceInfo:
    """Resolve a serial or auto-select the only device matching a role."""

    devices = list_devices()

    if device_id:
        match = next((device for device in devices if device.serial == device_id), None)
        if match is None:
            known = ", ".join(device.serial for device in devices) or "none"
            raise AdbError(
                f"Device '{device_id}' is not attached. Known devices: {known}"
            )
        if match.state != "device":
            raise AdbError(f"Device '{device_id}' is not ready (state: {match.state}).")
        if role != DeviceRole.ANY and match.role != role:
            raise AdbError(
                f"Device '{device_id}' is a {match.role.value}, not a {role.value}. "
                "Choose a device with the correct role."
            )
        return match

    candidates = [
        device
        for device in devices
        if device.state == "device" and (role == DeviceRole.ANY or device.role == role)
    ]

    label = f"{role.value} " if role != DeviceRole.ANY else ""
    if not candidates:
        raise AdbError(f"No ready {label}device is attached.")
    if len(candidates) > 1:
        serials = ", ".join(device.serial for device in candidates)
        raise AdbError(
            f"Multiple {label}devices are attached ({serials}). "
            "Pass device_id explicitly or use env_list_devices to choose one."
        )

    return candidates[0]


def wait_for_boot(
    serial: str,
    timeout_s: float = 180.0,
    *,
    require_reboot: bool = False,
) -> float | None:
    """Wait until ADB is reachable and sys.boot_completed is 1.

    When require_reboot is true, first wait for the device to leave its current
    booted state so an immediate check cannot mistake the old boot for the new one.
    """

    started = time.monotonic()
    deadline = started + timeout_s

    if require_reboot:
        restart_deadline = min(deadline, started + 20)
        while time.monotonic() < restart_deadline:
            try:
                if (
                    get_state(serial) != "device"
                    or getprop(serial, "sys.boot_completed") != "1"
                ):
                    break
            except AdbError:
                break
            time.sleep(1)

    while time.monotonic() < deadline:
        try:
            if (
                get_state(serial) == "device"
                and getprop(serial, "sys.boot_completed") == "1"
            ):
                return round(time.monotonic() - started, 1)
        except AdbError:
            pass
        time.sleep(2)

    return None
