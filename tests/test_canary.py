import asyncio
import copy

import httpx

from touring_carselect_mcp import canary
from touring_carselect_mcp.cfm import CfmClient
from touring_carselect_mcp.site import TOURING_CARSELECT as SITE

from .fake_api import FakeApi

LIST_PAGE = (
    f'<div id="search-general" class="api-plugin" data-function-code={SITE.search_function}></div>'
    f'<div id="stock-general" class="api-plugin" data-function-code={SITE.stock_function}></div>'
)
DETAIL_PAGE = f'<div id="car-details" class="api-plugin" data-function-code={SITE.details_function}></div>'


def pages(list_page=LIST_PAGE, detail_page=DETAIL_PAGE, status=200):
    def handler(req):
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, text=detail_page if req.url.path.startswith("/detail") else list_page)

    return httpx.MockTransport(handler)


def check(api, site_transport):
    client = CfmClient(SITE.api_base, SITE.culture, transport=api.transport(), cache_dir=None)
    return asyncio.run(canary.check(client, SITE, site_transport))


def test_all_good():
    assert check(FakeApi(), pages()) == []


def test_function_codes_missing_from_the_pages():
    problems = check(FakeApi(), pages(list_page="<div></div>", detail_page="<div></div>"))
    assert len([p for p in problems if "function code" in p]) == 3


def test_site_pages_unreachable():
    problems = check(FakeApi(), pages(status=503))
    assert any("HTTP 503" in p for p in problems)


def test_empty_stock_and_missing_fields():
    api = FakeApi([])
    problems = check(api, pages())
    assert any("no vehicles" in p for p in problems)
    api = FakeApi()
    for v in api.vehicles:
        del v["BranchAddressZip"]
    assert any("BranchAddressZip" in p for p in check(api, pages()))


def test_details_without_options_or_vehicle():
    api = FakeApi()
    api.details = {k: dict(v, Options=[]) for k, v in api.details.items()}
    api.vehicles = [v for v in api.vehicles if v["Id"] in api.details]
    assert any("no options" in p for p in check(api, pages()))
    api.details = {}
    assert any("details" in p for p in check(api, pages()))


def test_brand_list_broken(monkeypatch):
    api = FakeApi()
    monkeypatch.setattr(canary, "MIN_BRANDS", 1000)
    assert any("brands" in p for p in check(api, pages()))


def test_api_errors_are_reported():
    api = FakeApi()
    api.status = 500
    problems = check(api, pages())
    assert any("HTTP 500" in p for p in problems)


def test_main_exit_code(monkeypatch, capsys):
    async def fine(*a, **k):
        return []

    async def bad(*a, **k):
        return ["broken"]

    monkeypatch.setattr(canary, "check", fine)
    assert canary.main() == 0
    monkeypatch.setattr(canary, "check", bad)
    assert canary.main() == 1
    assert "broken" in capsys.readouterr().out


def test_site_pages_network_error():
    def handler(req):
        raise httpx.ConnectError("down")

    assert any("down" in p for p in check(FakeApi(), httpx.MockTransport(handler)))


def test_details_for_another_car():
    api = FakeApi()
    api.details[1664726] = copy.deepcopy(api.details[1662211])
    assert any("no Body.Data.Vehicle" in p for p in check(api, pages()))
