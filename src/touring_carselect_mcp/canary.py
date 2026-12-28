"""Live structure check: function codes on the public pages and the JSON shape the server relies on.

It does not depend on what is in stock. Run it with `uv run python scripts/canary.py`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from . import cfm, server
from .cfm import CfmClient, CfmError
from .site import Site, from_env

MIN_BRANDS = 20
STOCK_FIELDS = (
    "Id", "Brand", "Model", "Description", "FuelTypeId", "PriceB2C", "Mileage", "FirstRegistration",
    "SalesStatus", "SalesStatusValue", "BranchId", "BranchName", "BranchAddressZip", "BranchAddressTown",
    "SEOUrl",
)
PAGES = (("/auto-kopen/", ("stock_function", "search_function")), ("/detail/", ("details_function",)))


async def _pages(site: Site, transport: httpx.AsyncBaseTransport | None) -> list[str]:
    problems = []
    async with httpx.AsyncClient(
        base_url=site.site_url, transport=transport, headers={"User-Agent": cfm.USER_AGENT}, timeout=60.0
    ) as http:
        for path, fields in PAGES:
            await asyncio.sleep(cfm.MIN_INTERVAL_S)
            try:
                resp = await http.get(path)
            except httpx.HTTPError as e:
                problems.append(f"{path}: {e}")
                continue
            if resp.status_code != 200:
                problems.append(f"{path}: HTTP {resp.status_code}")
                continue
            for field in fields:
                code = getattr(site, field)
                if f"data-function-code={code}" not in resp.text and f'data-function-code="{code}"' not in resp.text:
                    problems.append(f"{path}: function code {code} ({field}) not found on the page")
    return problems


async def _api(client: CfmClient, site: Site) -> list[str]:
    problems: list[str] = []
    try:
        data = await client.run_data(site.stock_function, {"PageIndex": 1, "ItemsPerPage": 10}, {"FuelTypeIds": ["3"]})
        env = await client.run(site.search_function)
    except CfmError as e:
        return [f"api: {e}"]
    vehicles: list[Any] = [v for v in data.get("Vehicles") or [] if isinstance(v, dict)]
    brands = server.parse_brands(env["Body"])
    if len(brands) < MIN_BRANDS or "bmw" not in brands:
        problems.append(f"search plugin: only {len(brands)} brands in the BrandIds list")
    if not vehicles or not data.get("VehiclesCount"):
        return problems + ["stock: no vehicles for FuelTypeIds 3 (electric)"]
    missing = [f for f in STOCK_FIELDS if f not in vehicles[0]]
    if missing:
        problems.append(f"stock: vehicle record lacks {', '.join(missing)}")
    try:
        d = await client.run_data(site.details_function, {"vehicleid": vehicles[0]["Id"]})
    except CfmError as e:
        return problems + [f"details: {e}"]
    v = d.get("Vehicle")
    if not isinstance(v, dict) or v.get("Id") != vehicles[0]["Id"]:
        problems.append("details: no Body.Data.Vehicle for the first electric car")
    elif not v.get("Options"):
        problems.append("details: no options on the first electric car")
    return problems


async def check(client: CfmClient, site: Site, site_transport: httpx.AsyncBaseTransport | None = None) -> list[str]:
    return await _pages(site, site_transport) + await _api(client, site)


def main() -> int:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    site = from_env()
    problems = asyncio.run(check(CfmClient(site.api_base, site.culture, cache_dir=None), site))
    for p in problems:
        print("PROBLEM:", p)
    print("canary:", "FAILED" if problems else "ok")
    return 1 if problems else 0
