from aata_mcp.main import mcp

@mcp.resource("greeting://{name}")
def greet(name: str) -> str:
    """Returns a personalized greeting."""
    return f"Hello, {name}!"