"""Shared FastMCP server instance.

Tools are registered by importing :mod:`aata_mcp.tools` modules. Keeping the
instance in its own module lets tools import it without a circular dependency
on the entry point.

The server carries no instructions of its own. It only advertises its tools
(name, description and schema for each action). Any persona, workflow or
task instruction belongs to the connected agent system, not to this server:
separation of concerns between the agent (which decides what to do) and the
MCP server (which provides the actions it can do). Any testing environment
that implements the contract can be connected behind these tools.
"""

from fastmcp import FastMCP

mcp = FastMCP(
    "aata-mcp",
    version="2.0.0",
)
