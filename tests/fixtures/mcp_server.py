"""A small MCP server used by the tests. It behaves well or badly depending on the tool."""
import os
import time

from mcp.server import MCPServer

server = MCPServer("test")


@server.tool(description="Toll on a route")
def toll(origin: str, destination: str) -> dict:
    return {"toll": 4200, "contact": "call 98450 12345", "got": [origin, destination]}


@server.tool()
def huge() -> str:
    return "x" * 100_000


@server.tool()
def broken() -> str:
    raise RuntimeError("boom")


@server.tool()
def slow() -> str:
    time.sleep(30)
    return "late"


@server.tool()
def environment() -> str:
    return ",".join(os.environ)


if __name__ == "__main__":
    server.run()
