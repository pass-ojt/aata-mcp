#!/usr/bin/env bash

# AAOS VHAL capability checker
# Usage: ./check_aaos_vhal.sh [emulator-5554]

set -u

ADB="${ADB:-adb}"
SERIAL="${1:-emulator-5554}"

section() {
    echo
    echo "=================================================="
    echo " $1"
    echo "=================================================="
}

run_adb() {
    "$ADB" -s "$SERIAL" shell "$@" 2>&1
}

echo "AAOS VHAL Capability Check"
echo "Device: $SERIAL"
echo "Date: $(date)"

if ! "$ADB" -s "$SERIAL" get-state >/dev/null 2>&1; then
    echo "ERROR: AVD is not connected."
    exit 1
fi

section "1. IMAGE INFORMATION"

echo "Android release:"
run_adb getprop ro.build.version.release

echo "SDK:"
run_adb getprop ro.build.version.sdk

echo "Build fingerprint:"
run_adb getprop ro.build.fingerprint

echo "Build type:"
run_adb getprop ro.build.type

echo "Debuggable:"
run_adb getprop ro.debuggable

section "2. VHAL SERVICE"

SERVICES="$(run_adb service list)"

echo "$SERVICES" | grep -Ei 'automotive.vehicle|IVehicle' || true

if echo "$SERVICES" | grep -q 'automotive.vehicle.IVehicle/default'; then
    echo "RESULT: VHAL AIDL service REGISTERED"
    VHAL_PRESENT=1
else
    echo "RESULT: VHAL AIDL service NOT FOUND"
    VHAL_PRESENT=0
fi

section "3. VEHICLE PROCESSES"

run_adb ps -A | grep -Ei 'vehicle|vhal' || true

section "4. CAR SERVICE"

CAR_OUTPUT="$(run_adb dumpsys car_service)"

if echo "$CAR_OUTPUT" | grep -qi 'CarPropertyService'; then
    echo "CarPropertyService appears in Car Service dump."
else
    echo "CarPropertyService not detected in dump."
fi

echo "$CAR_OUTPUT" | grep -Ei \
    'CarPropertyService|VehicleHal|VHAL|connected|property' |
    head -40 || true

section "5. VHAL CONFIGURATION FILES"

run_adb find /vendor/etc /odm/etc /system/etc \
    \( -iname '*vhal*' -o -iname '*vehicle*' \) \
    2>/dev/null || true

section "6. FAKE VHAL LOG INDICATORS"

LOGS="$(run_adb logcat -d -t 5000)"

echo "$LOGS" | grep -Ei \
    'FakeVehicleHardware|DefaultVehicleHal|VehicleService|Fake.*VHAL' |
    tail -30 || true

if echo "$LOGS" | grep -qi 'FakeVehicleHardware'; then
    echo "FakeVehicleHardware log indicator FOUND"
else
    echo "FakeVehicleHardware log indicator NOT FOUND"
fi

section "7. PROPERTY API / DEBUG ACCESS"

echo "Checking VHAL dumpsys interface..."

DUMP_OUTPUT="$(run_adb dumpsys \
    android.hardware.automotive.vehicle.IVehicle/default --help)"

echo "$DUMP_OUTPUT" | head -30

if echo "$DUMP_OUTPUT" | grep -qiE 'property|--list|--get'; then
    echo "VHAL debug commands appear available."
else
    echo "VHAL dumpsys interface not confirmed."
fi

section "8. ROOT AVAILABILITY"

ROOT_OUTPUT="$("$ADB" -s "$SERIAL" root 2>&1 || true)"
echo "$ROOT_OUTPUT"

section "9. SUMMARY"

if [ "$VHAL_PRESENT" -eq 1 ]; then
    echo "[PASS] VHAL AIDL service is registered."
else
    echo "[FAIL] VHAL AIDL service is missing."
fi

echo
echo "IMPORTANT:"
echo "- Registered VHAL does not prove FakeVehicleHardware."
echo "- CarPropertyManager can read properties if permissions allow."
echo "- Supported properties must be discovered from the running image."
echo "- Read/write access depends on each property's configuration."
echo "- Actual simulation must be verified by changing a property"
echo "  and independently observing the resulting value."
echo
echo "For agent readiness, verify at least:"
echo "  PERF_VEHICLE_SPEED"
echo "  GEAR_SELECTION"
echo "  IGNITION_STATE"
echo "  PARKING_BRAKE_ON"
echo
echo "VHAL capability check completed."