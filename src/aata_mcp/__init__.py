"""AATA MCP: agent-facing tools for testing an automotive HMI.

The package entry point is lazy so that importing a submodule (for example
``aata_mcp.contract``) does not build the whole MCP server.
"""


def main() -> None:
    from aata_mcp.main import run

    run()


__all__ = ["main"]
