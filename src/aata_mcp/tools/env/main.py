"""
Define environment management tools
"""

from aata_mcp.main import mcp


@mcp.tool()
def get_env_status() -> None:
    return None


@mcp.tool()
def get_devices() -> None:
    return None


@mcp.tool()
def reset_hmi() -> None:
    return None


@mcp.tool()
def reboot_hmi() -> None:
    return None
