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

@mcp.tool()
def add(a: int, b: int) -> int:
    """Adds two integers and returns the sum."""
    return a + b

@mcp.resource("greeting://{name}")
def greet(name: str) -> str:
    """Returns a personalized greeting."""
    return f"Hello, {name}!"

if __name__ == "__main__":
    mcp.run(transport="stdio")