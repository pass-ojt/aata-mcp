"""AATA MCP server entry point.

The server exposes tools for driving a simulated car testing environment over
ADB. Tools are grouped by package:

- env: discover devices, inspect the environment, reset or reboot the HMI
- hmi: observe the screen/UI and send touch, key, text and controller input
- vehicle: read and write vehicle signals through CarService/FakeVehicleHardware
- external: operate the simulated smartphone

Every device-targeting tool accepts an optional device_id (ADB serial). When it
is omitted the tool auto-selects the only device that matches its role.
"""

from mcp.server import MCPServer

mcp = MCPServer(
    "aata-mcp",
    instructions=(
        "This server is the agent's hands and eyes inside a simulated car with an "
        "AAOS HMI and a smartphone. Start with env_get_environment_status to see "
        "the HMI, smartphones and VHAL. Observe with hmi_get_ui_elements or "
        "external_get_smartphone_ui_elements, then interact with the matching "
        "tap, tap_element, swipe, scroll, text and key tools. Prefer semantic "
        "shortcuts such as hmi_open_app, hmi_control_status_bar, "
        "external_open_smartphone_settings and external_set_smartphone_bluetooth "
        "over manual navigation. Verify outcomes with vehicle_get_property or "
        "vehicle_list_values. Tools accept an optional device_id; when several "
        "devices exist, use the serial reported by env_list_devices. Tool results "
        "are processed summaries, not raw adb output."
    ),
    log_level="INFO",
    version="1.0.0",
    tools=[],
    resources=[],
)


def start():
    mcp.run(transport="stdio")


# Tool modules register themselves against the shared `mcp` instance above, so
# these imports must stay after its definition.
from aata_mcp.tools.env import main as _env_tools  # noqa: F401
from aata_mcp.tools.external import smartphone as _smartphone_tools  # noqa: F401
from aata_mcp.tools.hmi import interact as _hmi_interact  # noqa: F401
from aata_mcp.tools.hmi import observe as _hmi_observe  # noqa: F401
from aata_mcp.tools.vehicle import main as _vehicle_tools  # noqa: F401

# Ideas for later (kept here intentionally, not implemented yet):
# - hmi_wait_for_element(text/resource_id, timeout_s): poll the UI tree until a
#   post-condition appears instead of fixed sleeps.
# - hmi_assert_text(text): convenience check that returns pass/fail.
# - hmi_get_notifications: summarise the active notification shade entries.
# - vehicle_watch_property(property, timeout_s): capture value changes as a
#   timeline, useful for verifying continuous signals after an HMI action.
# - env_wait_for_boot(device_id, timeout_s): expose the reboot wait separately.
# - external_bluetooth_pair(hmi_device_id): pair the simulated phone with the HMI.
# - external_call_number(number): place a call to test HMI call handling.
# - external_read_smartphone_notifications: list active notifications on the phone.

if __name__ == "__main__":
    mcp.run(transport="stdio")
