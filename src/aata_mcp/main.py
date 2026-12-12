from mcp.server import MCPServer

mcp = MCPServer(
    "aata-mcp",
    instructions=(
        "This server provides arithmetic tools. "
        "Use the 'add' tool to sum two integers. "
        "Use the 'greet' resource to generate a personalized greeting."
    ),
    log_level="DEBUG",
)


def start():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    mcp.run(transport="stdio")
