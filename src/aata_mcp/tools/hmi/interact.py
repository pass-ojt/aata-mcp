"""
Define tools for agent to interact with the HMI
"""

from aata_mcp.main import mcp


@mcp.tool()
def tap_screen() -> None:
    return None


@mcp.tool()
def long_press() -> None:
    return None


@mcp.tool()
def press_button() -> None:
    return None


@mcp.tool()
def rotate_controller() -> None:
    return None


@mcp.tool()
def press_controller() -> None:
    return None


@mcp.tool()
def enter_text() -> None:
    return None


@mcp.tool()
def press_key() -> None:
    return None
