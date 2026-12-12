# AATA MCP

Agent-facing MCP server for testing an AAOS HMI inside a simulated car. It drives
the environment over ADB and exposes processed results instead of raw command
output.

## Run

```bash
uv run aata-mcp
# or
.venv/bin/aata-mcp
```

The server uses stdio transport. Configure your MCP client with the `aata-mcp`
command.

## Tool groups

- `env_*`: discover devices, inspect the environment, reset or reboot the HMI.
- `hmi_*`: read the UI hierarchy/text/app/system state, capture screenshots and
  video, and send touch, key, text and rotary-controller input.
- `vehicle_*`: list, read, write and inject vehicle properties through
  CarService/FakeVehicleHardware.
- `external_*`: inspect and control the simulated smartphone.

## Devices

Every device-targeting tool takes an optional `device_id` (ADB serial). When it
is omitted, the server selects the only connected device matching the tool's
role: automotive builds are the HMI, other ready devices are smartphones. Use
`env_list_devices` when more than one device is attached.

Screenshots and recordings are saved under `artifacts/` by default. Override the
location with `AATA_ARTIFACT_DIR`.
