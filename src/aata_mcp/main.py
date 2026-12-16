"""AATA MCP server entry point.

Importing the tool modules registers them against the shared server instance.
"""

from aata_mcp.server import mcp
from aata_mcp.tools import environment as _environment_tools  # noqa: F401
from aata_mcp.tools import input as _input_tools  # noqa: F401
from aata_mcp.tools import screen as _screen_tools  # noqa: F401
from aata_mcp.tools import vehicle as _vehicle_tools  # noqa: F401


def run() -> None:
    """Run the server over stdio."""

    mcp.run(transport="stdio")


if __name__ == "__main__":
    run()
