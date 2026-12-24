"""MCP server: which trucks can carry a weight. Uses the same limits the booking rules use."""
from mcp.server import MCPServer

from ..domain.compliance import VEHICLE_CAPACITY_LIMITS_TONNES
from ..domain.sourcing import VEHICLE_DISPLAY_NAMES

server = MCPServer("trucks")


@server.tool()
def suggest_trucks(weight_tonnes: float) -> dict:
    """Trucks that can legally carry this weight, smallest first. Use it when a shipper gives a weight but no truck, then confirm the choice with the shipper."""
    fits = sorted((limit, v) for v, limit in VEHICLE_CAPACITY_LIMITS_TONNES.items() if limit >= weight_tonnes > 0)
    return {"trucks": [{"vehicle": v.value, "name": VEHICLE_DISPLAY_NAMES[v], "limit_tonnes": limit} for limit, v in fits]}


if __name__ == "__main__":
    server.run()
