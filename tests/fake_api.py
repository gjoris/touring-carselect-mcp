"""An in-memory fake of the Carflow Manager function API for behaviour tests.

It serves the stock plugin (`run/data`, paged with `PageIndex`/`ItemsPerPage`
in the path, filtered with the `Filter-{code}` header), the details plugin
(`run/data/.../vehicleid=N`) and the rendered search plugin (`run`, brand list),
in the same JSON envelopes as the real API.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx

from touring_carselect_mcp.site import TOURING_CARSELECT as SITE

FIX = Path(__file__).parent / "fixtures"
DETAILS = (1664726, 1662211, 1670459, 1670217)


def load(name: str) -> Any:
    return json.loads((FIX / name).read_text("utf-8"))


def stock_vehicles() -> list[dict[str, Any]]:
    return load("stock_vehicles.json")


def detail_vehicle(vid: int) -> dict[str, Any]:
    return load(f"detail_{vid}.json")["Body"]["Data"]["Vehicle"]


def clone(v: dict[str, Any], new_id: int, **changes: Any) -> dict[str, Any]:
    c = copy.deepcopy(v)
    c["Id"] = new_id
    c.update(changes)
    return c


def _num(x: Any) -> float:
    return float(x)


class FakeApi:
    def __init__(self, vehicles: list[dict[str, Any]] | None = None) -> None:
        self.vehicles = stock_vehicles() if vehicles is None else vehicles
        self.details: dict[int, dict[str, Any]] = {vid: detail_vehicle(vid) for vid in DETAILS}
        self.requests: list[httpx.Request] = []
        self.status = 200
        self.raw: bytes | None = None
        self.ignore_filters = False

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    # -- filtering the way the site does it (strict bounds)
    def _match(self, v: dict[str, Any], f: dict[str, Any]) -> bool:
        if self.ignore_filters:
            return True
        if "FuelTypeIds" in f and str(v.get("FuelTypeId")) not in f["FuelTypeIds"]:
            return False
        if "BrandIds" in f and str(v.get("BrandId")) not in f["BrandIds"]:
            return False
        price = v.get("PriceB2C")
        if "PriceFrom" in f and not (price is not None and price > _num(f["PriceFrom"])):
            return False
        if "PriceTo" in f and not (price is not None and price < _num(f["PriceTo"])):
            return False
        km = v.get("Mileage")
        if "MileageTo" in f and not (km is not None and km < _num(f["MileageTo"])):
            return False
        year = int(v["FirstRegistration"][:4]) if v.get("FirstRegistration") else None
        if "FirstRegistrationFrom" in f and not (year is not None and year > int(f["FirstRegistrationFrom"])):
            return False
        if "FirstRegistrationTo" in f and not (year is not None and year < int(f["FirstRegistrationTo"])):
            return False
        return True

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, text="error")
        if self.raw is not None:
            return httpx.Response(200, content=self.raw)
        path = unquote(request.url.path)
        parts = path.split("/")
        # /v1/Functions/{code}/run[/data]/culture/{culture}[/{query}]
        code = parts[3]
        is_data = parts[5] == "data"
        query = parts[-1] if "=" in parts[-1] else ""
        q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if code == SITE.search_function and not is_data:
            return httpx.Response(200, json=load("search_brands.json"))
        if code == SITE.details_function and is_data:
            vid = int(q.get("vehicleid", "0"))
            v = self.details.get(vid)
            if v is None:
                return httpx.Response(200, json=load("detail_not_found.json"))
            env = load("detail_1664726.json")
            env["Body"]["Data"]["Vehicle"] = v
            return httpx.Response(200, json=env)
        if code == SITE.stock_function and is_data:
            f = json.loads(request.headers.get(f"Filter-{code}", "{}"))
            hits = [v for v in self.vehicles if self._match(v, f)]
            page = int(q.get("PageIndex", "1"))
            size = int(q.get("ItemsPerPage", "45"))
            env = load("stock_envelope.json")
            data = env["Body"]["Data"]
            data["Vehicles"] = hits[(page - 1) * size : page * size]
            data["VehiclesCount"] = len(hits)
            data["PageIndex"] = page
            data["ItemsPerPage"] = size
            return httpx.Response(200, json=env)
        return httpx.Response(404, text="unknown function")
