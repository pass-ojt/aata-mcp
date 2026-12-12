"""
Define tools for the agent to observe the HMI
"""

from aata_mcp.main import mcp


@mcp.tool()
def capture_hmi_screen() -> None:
    return None


@mcp.tool()
def capture_hmi_video() -> None:
    return None


@mcp.tool()
def get_ui_elements() -> None:
    return None


@mcp.tool()
def get_visible_text() -> None:
    return None


@mcp.tool()
def get_application_status() -> None:
    return None


@mcp.tool()
def get_system_status() -> None:
    return None
