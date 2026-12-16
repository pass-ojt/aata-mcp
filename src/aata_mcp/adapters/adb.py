"""Thin, typed wrapper around the adb command line tool.

This is the only module that knows adb exists. It exposes a small transport
surface; device classification, ids and parsing live in the adapter.

Transport failures raise :class:`AdbError`, which is deliberately *not* a
contract error: the adapter translates it into an agent-facing
``EnvironmentError`` without leaking raw adb output, keeping the detailed
message available only through exception chaining.
"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass

ADB_BIN = os.getenv("ADB_BIN", "adb")
DEFAULT_TIMEOUT = 30.0


class AdbError(Exception):
    """An adb invocation failed (transport-level detail, not agent-facing)."""


@dataclass(frozen=True, slots=True)
class AdbDevice:
    """One entry from ``adb devices -l``."""

    serial: str
    state: str
    attributes: dict[str, str]


def _as_text(value: bytes | str) -> str:
    return value.decode(errors="replace") if isinstance(value, bytes) else value


def run(
    args: list[str],
    *,
    serial: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    binary: bool = False,
) -> bytes | str:
    """Run one adb command and return stdout.

    Raises :class:`AdbError` on a missing executable, a timeout, or a
    non-zero adb exit code. Note that ``adb shell`` reports most device-side
    failures on stdout/stderr with exit code 0, so callers that care (input,
    vehicle commands) must validate the output themselves.
    """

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
        raise AdbError(
            f"The adb executable was not found ({ADB_BIN}). "
            "Check that the Android SDK platform tools are installed."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise AdbError(
            f"adb did not answer within {timeout:g}s while running: {' '.join(args)}"
        ) from exc

    if completed.returncode != 0:
        stderr = _as_text(completed.stderr).strip()
        stdout = _as_text(completed.stdout).strip()
        detail = stderr or stdout or f"exit code {completed.returncode}"
        raise AdbError(f"adb command failed: {detail}")

    return completed.stdout


def shell(serial: str, command: str, *, timeout: float = DEFAULT_TIMEOUT) -> str:
    """Run a command inside the device shell and return its combined output.

    stdout and stderr are merged because device tools report usable errors
    (``Unknown command``, Java exceptions) on either stream while adb still
    exits 0. The combined output is stripped of surrounding whitespace.
    """

    argv = [ADB_BIN, "-s", serial, "shell", command]
    try:
        completed = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise AdbError(
            f"The adb executable was not found ({ADB_BIN}). "
            "Check that the Android SDK platform tools are installed."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise AdbError(
            f"adb did not answer within {timeout:g}s while running shell command"
        ) from exc

    output = completed.stdout.strip()
    if completed.returncode != 0:
        raise AdbError(f"adb shell command failed: {output or completed.returncode}")
    return output


def shell_checked(
    serial: str, command: str, *, timeout: float = DEFAULT_TIMEOUT
) -> str:
    """Run a device shell command, raising if the device reports an error.

    Many Android shell tools (``input``, ``cmd``) print failures such as
    ``Unknown command: ...`` or a Java stack trace while exiting 0. Treating
    that output as success silently swallows real failures, so any of those
    markers turns the result into :class:`AdbError`.
    """

    output = shell(serial, command, timeout=timeout)
    lowered = output.lower()
    for marker in _FAILURE_MARKERS:
        if marker in lowered:
            raise AdbError(
                f"device command failed ({marker}): {command!r}: {output[:300]}"
            )
    return output


_FAILURE_MARKERS: tuple[str, ...] = (
    "unknown command",
    "exception occurred while executing",
    "illegalargumentexception",
    "securityexception",
    "can't find service",
    "can’t find service",
    "no such file",
)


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
    """Read one Android system property (empty string when unset)."""

    return shell(serial, f"getprop {name}").strip()


def get_state(serial: str) -> str | None:
    """Return the ADB state for a serial, or None when it is not attached."""

    try:
        return str(run(["get-state"], serial=serial, timeout=10)).strip()
    except AdbError:
        return None


def list_devices() -> list[AdbDevice]:
    """List every device known to the local ADB server."""

    output = str(run(["devices", "-l"], timeout=15))
    devices: list[AdbDevice] = []

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("List of devices", "*")):
            continue

        parts = line.split()
        if len(parts) < 2:
            continue

        serial, state = parts[0], parts[1]
        attributes = {
            key: value
            for token in parts[2:]
            if ":" in token
            for key, value in [token.split(":", 1)]
        }
        devices.append(AdbDevice(serial=serial, state=state, attributes=attributes))

    return devices


def wait_for_boot(
    serial: str,
    timeout_s: float = 180.0,
    *,
    require_reboot: bool = False,
) -> float | None:
    """Wait until ADB is reachable and sys.boot_completed is 1.

    When ``require_reboot`` is true, first wait for the device to leave its
    current booted state so an immediate check cannot mistake the old boot
    for the new one.
    """

    started = time.monotonic()
    deadline = started + timeout_s
    left_boot = not require_reboot

    if require_reboot:
        restart_deadline = min(deadline, started + 20)
        while time.monotonic() < restart_deadline:
            try:
                if (
                    get_state(serial) != "device"
                    or getprop(serial, "sys.boot_completed") != "1"
                ):
                    left_boot = True
                    break
            except AdbError:
                left_boot = True
                break
            time.sleep(1)

    while time.monotonic() < deadline:
        try:
            booted = (
                get_state(serial) == "device"
                and getprop(serial, "sys.boot_completed") == "1"
            )
        except AdbError:
            booted = False

        if booted and left_boot:
            return round(time.monotonic() - started, 1)
        time.sleep(2)

    return None
