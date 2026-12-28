"""Live smoke test over stdio: tools/list, electric cars within 50 km of a postcode, one get_car.

Usage: uv run python scripts/smoke_stdio.py [postcode]   (default 2800 Mechelen)
"""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main() -> None:
    postcode = sys.argv[1] if len(sys.argv) > 1 else "2800"
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "touring-carselect-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool(
            "search_cars", {"fuel": "elektrisch", "postcode": postcode, "radius_km": 50, "limit": 500}
        )
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} electric cars within 50 km of {postcode} "
              f"(site total {data['site_total']}, {data['pages_fetched']} pages, {time.time() - t0:.1f}s)")
        cheap = [c for c in data["cars"] if (c["price_eur"] or 1e9) <= 35000]
        print(f"  of which <= EUR 35,000: {len(cheap)}")
        for c in cheap[:15]:
            d = c["dealer"]
            print(f"  {c['distance_km']:5.1f} km  EUR {c['price_eur']:>7}  {c['year']}  {str(c['km']):>6} km  "
                  f"{c['brand']} {c['model']} {(c['version'] or '')[:30]:30}  {d['name']} ({d['city']})")
        if not cheap:
            sys.exit(1)
        det = await client.call_tool("get_car", {"car": str(cheap[0]["id"])})
        d = json.loads(det.content[0].text)
        print("get_car:", {k: d[k] for k in ("id", "version", "price_eur", "heat_pump", "tow_hitch", "camera_360",
                                              "battery_kwh", "status", "reserved")})
        print("  warranty:", d["warranty"], "\n  dealer:", d["dealer"])


asyncio.run(main())
