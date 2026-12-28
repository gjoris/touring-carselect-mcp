import asyncio
import json

import httpx
import pytest

from touring_carselect_mcp import cfm
from touring_carselect_mcp.cfm import CfmClient, CfmError, NotFound


def client(handler):
    return CfmClient("https://api.example/", "nl-BE", transport=httpx.MockTransport(handler))


def ok(data):
    return {"Version": 1, "Exceptions": None, "Body": {"Exceptions": None, "Data": data}, "Data": None}


def run(coro):
    return asyncio.run(coro)


def test_run_data_builds_path_headers_and_returns_body_data():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json=ok({"Vehicles": []}))

    c = client(handler)
    data = run(c.run_data("abc", {"PageIndex": 2, "ItemsPerPage": 100}, {"FuelTypeIds": ["3"]}))
    assert data == {"Vehicles": []}
    req = seen[0]
    assert req.url.path == "/v1/Functions/abc/run/data/culture/nl-BE/PageIndex=2&ItemsPerPage=100"
    assert req.headers["Templates"] == "1"
    assert json.loads(req.headers["Filter-abc"]) == {"FuelTypeIds": ["3"]}


def test_responses_are_cached_per_url_and_headers():
    calls = []

    def handler(req):
        calls.append(req.headers.get("Filter-x"))
        return httpx.Response(200, json=ok({"n": len(calls)}))

    c = client(handler)
    assert run(c.run_data("x", None, {"a": 1})) == {"n": 1}
    assert run(c.run_data("x", None, {"a": 1})) == {"n": 1}
    assert run(c.run_data("x", None, {"a": 2})) == {"n": 2}
    assert run(c.run_data("x")) == {"n": 3}


def test_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(cfm, "MAX_CACHE_ENTRIES", 2)
    c = client(lambda req: httpx.Response(200, json=ok({})))
    for i in range(3):
        run(c.run_data("x", {"i": i}))
    assert len(c._cache) == 2


def test_cache_expires(monkeypatch):
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(200, json=ok({}))

    c = client(handler)
    run(c.run_data("x"))
    monkeypatch.setattr(cfm, "CACHE_TTL_S", -1)
    run(c.run_data("x"))
    assert len(calls) == 2


def test_requests_are_spaced(monkeypatch):
    monkeypatch.setattr(cfm, "MIN_INTERVAL_S", 0.05)
    c = client(lambda req: httpx.Response(200, json=ok({})))
    run(c.run_data("x", {"i": 1}))
    run(c.run_data("x", {"i": 2}))  # waits for the interval


def test_cache_hit_inside_the_lock():
    """A second caller waiting on the lock gets the first caller's result."""
    calls = []

    async def handler(req):
        calls.append(1)
        await asyncio.sleep(0.01)
        return httpx.Response(200, json=ok({}))

    c = client(handler)

    async def both():
        await asyncio.gather(c.run_data("x"), c.run_data("x"))

    run(both())
    assert len(calls) == 1


@pytest.mark.parametrize(
    "status,message", [(403, "blocking"), (429, "rate-limiting"), (500, "HTTP 500")]
)
def test_http_errors(status, message):
    c = client(lambda req: httpx.Response(status))
    with pytest.raises(CfmError, match=message):
        run(c.run_data("x"))


def test_network_error():
    def handler(req):
        raise httpx.ConnectError("boom")

    with pytest.raises(CfmError, match="network error"):
        run(client(handler).run_data("x"))


def test_too_large(monkeypatch):
    monkeypatch.setattr(cfm, "MAX_BYTES", 10)
    with pytest.raises(CfmError, match="too large"):
        run(client(lambda req: httpx.Response(200, json=ok({"a": "x" * 20}))).run_data("x"))


def test_not_json():
    with pytest.raises(CfmError, match="no JSON"):
        run(client(lambda req: httpx.Response(200, text="<html>")).run_data("x"))


def test_not_found_inside_body():
    env = {"Exceptions": None, "Body": {"Exceptions": [{"Message": "Vehicle Not Found!", "StatusCode": 404}]}}
    with pytest.raises(NotFound, match="Vehicle Not Found"):
        run(client(lambda req: httpx.Response(200, json=env)).run_data("x"))


def test_not_found_by_message_at_top_level():
    env = {"Exceptions": ["Location not found!"], "Body": None}
    with pytest.raises(NotFound):
        run(client(lambda req: httpx.Response(200, json=env)).run_data("x"))


def test_other_cfm_errors():
    env = {"Exceptions": ["Vehicle ID not specified!"], "Body": None}
    with pytest.raises(CfmError, match="not specified") as e:
        run(client(lambda req: httpx.Response(200, json=env)).run_data("x"))
    assert not isinstance(e.value, NotFound)


@pytest.mark.parametrize("env", [{"Body": {"Data": None}}, {"Body": "html"}, [1, 2]])
def test_unexpected_shapes(env):
    with pytest.raises(CfmError, match="no Body.Data"):
        run(client(lambda req: httpx.Response(200, json=env)).run_data("x"))


def test_run_returns_rendered_body():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"Exceptions": None, "Body": "<ul></ul>", "Data": {"a": 1}})

    env = run(client(handler).run("s", {"q": "a b"}))
    assert env["Body"] == "<ul></ul>"
    assert seen[0].url.path == "/v1/Functions/s/run/culture/nl-BE/q=a b"


def test_run_errors():
    with pytest.raises(CfmError, match="Plugin failed"):
        run(client(lambda req: httpx.Response(200, json={"Exceptions": ["Plugin failed"]})).run("s"))
    with pytest.raises(CfmError, match="no Body"):
        run(client(lambda req: httpx.Response(200, json={"Exceptions": None, "Body": {}})).run("s"))
