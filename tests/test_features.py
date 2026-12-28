"""Step definitions for the behaviour scenarios in tests/features."""

import asyncio
import json

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from touring_carselect_mcp import cfm, server
from touring_carselect_mcp.cfm import CfmClient
from touring_carselect_mcp.site import TOURING_CARSELECT as SITE

from .fake_api import FakeApi, clone

scenarios("features")


@pytest.fixture
def ctx():
    return {}


@given("the API has the saved electric stock", target_fixture="api")
def api(monkeypatch):
    monkeypatch.setattr(cfm, "MIN_INTERVAL_S", 0.0)
    fake = FakeApi()
    monkeypatch.setattr(server, "client", CfmClient(SITE.api_base, SITE.culture, transport=fake.transport()))
    return fake


@given("the site ignores the filters")
def ignores(api):
    api.ignore_filters = True


@given("the stock also has a diesel car")
def diesel(api):
    api.vehicles.append(clone(api.vehicles[0], 1, FuelTypeId=2, FuelType="Diesel"))


@given(parsers.parse("the stock is copied to {n:d} cars"))
def copied(api, n):
    base = api.vehicles
    api.vehicles = [clone(base[i % len(base)], 2_000_000 + i, ChassisNumber=f"TESTVIN{i:010d}") for i in range(n)]


@given(parsers.parse("car {i:d} repeats car {j:d}"))
def repeats(api, i, j):
    api.vehicles[i - 1] = api.vehicles[j - 1]


@given(parsers.parse("the page limit is {n:d}"))
def page_limit(monkeypatch, n):
    monkeypatch.setattr(server, "MAX_PAGES", n)


@given(parsers.parse("the API answers HTTP {status:d}"))
def answers(api, status):
    api.status = status


SEARCHES = {
    'fuel "elektrisch", postcode "2800" and radius 50 km': dict(fuel="elektrisch", postcode="2800", radius_km=50),
    'fuel "elektrisch", price at most 35000, postcode "2800" and radius 50 km': dict(
        fuel="elektrisch", price_max=35000, postcode="2800", radius_km=50
    ),
    'fuel "elektrisch" and price between 16199 and 16445': dict(fuel="elektrisch", price_min=16199, price_max=16445),
    'brand "nissan"': dict(brand="nissan"),
    'brand "Trabant"': dict(brand="Trabant"),
    'model "MG4"': dict(model="MG4"),
    "year from 2024 to 2025 and at most 25000 km": dict(year_min=2024, year_max=2025, km_max=25000),
    "at most 100000 km": dict(km_max=100000),
    'fuel "electric"': dict(fuel="electric"),
    'fuel "elektrisch"': dict(fuel="elektrisch"),
    "radius only": dict(radius_km=10),
    'postcode "abcd"': dict(postcode="abcd"),
    'fuel "steam"': dict(fuel="steam"),
}


def _search(ctx, kwargs, expect_error=False):
    try:
        ctx["result"] = asyncio.run(server.search_cars(limit=500, **kwargs))
    except ValueError as e:
        if not expect_error:
            raise
        ctx["error"] = str(e)


@when(parsers.parse("I search with {what} expecting an error"))
def search_error(ctx, what):
    _search(ctx, SEARCHES[what], expect_error=True)


@when(parsers.re(r"I search with (?P<what>(?!.*expecting an error$).+)"))
def search(ctx, what):
    _search(ctx, SEARCHES[what])


@when("I search without filters")
def search_all(ctx):
    _search(ctx, {})


def _filters(api):
    out = []
    for r in api.requests:
        h = r.headers.get(f"Filter-{SITE.stock_function}")
        if h:
            out.append(json.loads(h))
    return out


@then(parsers.parse("I get {n:d} cars"))
def count(ctx, n):
    assert ctx["result"]["count"] == n, [c["id"] for c in ctx["result"]["cars"]]


@then(parsers.parse("I get {n:d} cars in {p:d} pages"))
def count_pages(ctx, n, p):
    assert ctx["result"]["count"] == n
    assert ctx["result"]["pages_fetched"] == p


@then("the result says it was truncated")
def truncated(ctx):
    assert "stopped after 2 pages" in ctx["result"]["truncated"]


@then(parsers.parse('the first car is {vid:d} at {km:f} km from "{city}"'))
def first_at(ctx, vid, km, city):
    c = ctx["result"]["cars"][0]
    assert (c["id"], c["distance_km"], c["dealer"]["city"]) == (vid, km, city)


@then(parsers.parse("the first car is {vid:d}"))
def first(ctx, vid):
    assert ctx["result"]["cars"][0]["id"] == vid


@then(parsers.parse("every car has a distance of at most {km:d} km"))
def all_within(ctx, km):
    assert all(c["distance_km"] <= km for c in ctx["result"]["cars"])


@then(parsers.parse("every car costs at most {eur:d} euro"))
def all_cheap(ctx, eur):
    assert all(c["price_eur"] <= eur for c in ctx["result"]["cars"])


@then(parsers.parse('every car is a "{brand}"'))
def all_brand(ctx, brand):
    assert {c["brand"] for c in ctx["result"]["cars"]} == {brand}


@then(parsers.parse("car {vid:d} is not in the results"))
def not_in(ctx, vid):
    assert vid not in [c["id"] for c in ctx["result"]["cars"]]


@then(parsers.parse("car {vid:d} is in the results at {km:f} km"))
def is_in_at(ctx, vid, km):
    assert {c["id"]: c["distance_km"] for c in ctx["result"]["cars"]}[vid] == km


@then(parsers.parse('the API was asked for fuel ids "{ids}"'))
def asked_fuel(api, ids):
    assert _filters(api)[0]["FuelTypeIds"] == ids.split(",")


@then(parsers.parse('the API was asked for "{a}" "{va}" and "{b}" "{vb}"'))
def asked_bounds(api, a, va, b, vb):
    f = _filters(api)[0]
    assert (f[a], f[b]) == (va, vb)


@then(parsers.parse('the API was asked for brand id "{bid}"'))
def asked_brand(api, bid):
    assert _filters(api)[0]["BrandIds"] == [bid]


@then(parsers.parse('the error mentions "{text}"'))
def error_mentions(ctx, text):
    assert text in ctx["error"]


# ------------------------------------------------------------------ get_car


@when(parsers.parse('I ask for car "{ref}" expecting an error'))
def ask_error(ctx, ref):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.get_car(ref))
    ctx["error"] = str(e.value)


@when(parsers.re(r'I ask for car "(?P<ref>[^"]*)"$'))
def ask(ctx, ref):
    ctx["car"] = asyncio.run(server.get_car(ref))


@then(parsers.parse('I get car {vid:d} "{brand}" "{model}" for {eur:d} euro'))
def got_car(ctx, vid, brand, model, eur):
    c = ctx["car"]
    assert (c["id"], c["brand"], c["model"], c["price_eur"]) == (vid, brand, model, eur)


@then(parsers.parse("the warranty is {months:d} months"))
def warranty(ctx, months):
    assert ctx["car"]["warranty"]["months"] == months
    assert ctx["car"]["warranty"]["programme_source"].startswith("https://carselect.touring.be/")


@then(parsers.parse('the "{flag}" flag is true from an "{source}"'))
@then(parsers.parse('the "{flag}" flag is true from a "{source}"'))
def flag_true(ctx, flag, source):
    c = ctx["car"]
    assert c[flag] is True
    assert source in {e["source"] for e in c[f"{flag}_evidence"]}


@then(parsers.parse('the "{flag}" flag is unknown'))
def flag_unknown(ctx, flag):
    assert ctx["car"][flag] is None
    assert ctx["car"][f"{flag}_evidence"] == []


@then(parsers.parse('the dealer is "{name}" in "{pc}" "{city}" with phone "{phone}"'))
def dealer(ctx, name, pc, city, phone):
    d = ctx["car"]["dealer"]
    assert (d["name"], d["postcode"], d["city"], d["phone"]) == (name, pc, city, phone)


@given(parsers.parse('car {vid:d} has the remark "{remark}"'))
def has_remark(api, vid, remark):
    api.details[vid]["Remarks"] = remark


@given(parsers.parse("car {vid:d} has no options"))
def no_options(api, vid):
    api.details[vid]["Options"] = []


@then("the remarks are returned as plain text")
def remarks_text(ctx):
    r = ctx["car"]["remarks"]
    assert r and "<li>" not in r and "Pompe à chaleur" in r


@then(parsers.parse('the "{flag}" flag is false'))
def flag_false(ctx, flag):
    assert ctx["car"][flag] is False
    assert all(e["negated"] for e in ctx["car"][f"{flag}_evidence"])


@then(parsers.parse('car {vid:d} has {kwh:d} kWh from the "{source}"'))
def car_kwh(ctx, vid, kwh, source):
    c = {c["id"]: c for c in ctx["result"]["cars"]}[vid]
    assert (c["battery_kwh"], c["battery_kwh_source"]) == (kwh, source)


@then(parsers.parse('the battery has {kwh:d} kWh from the "{source}"'))
def battery_kwh(ctx, kwh, source):
    b = ctx["car"]["battery"]
    assert (b["kwh"], b["kwh_source"]) == (kwh, source)


@then(parsers.parse('the battery warranty runs until "{date}"'))
def battery_warranty(ctx, date):
    b = ctx["car"]["battery"]
    assert b["warranty_until"] == date
    assert "BATTERIJ" in b["warranty_text"]


@given(parsers.parse("car {vid:d} is listed again as {new:d} at another branch"))
def again_other_branch(api, vid, new):
    v = next(v for v in api.vehicles if v["Id"] == vid)
    api.vehicles.append(clone(v, new, BranchId=1, BranchName="Other branch", ChassisNumber=v["ChassisNumber"].lower()))


@given(parsers.parse("car {vid:d} is listed again as {new:d} without VIN"))
def again_no_vin(api, vid, new):
    v = next(v for v in api.vehicles if v["Id"] == vid)
    v["ChassisNumber"] = None
    api.vehicles.append(clone(v, new))


@given(parsers.parse("car {vid:d} is listed again as {new:d} with 99 km more"))
def again_more_km(api, vid, new):
    v = next(v for v in api.vehicles if v["Id"] == vid)
    v["ChassisNumber"] = None
    api.vehicles.append(clone(v, new, Mileage=v["Mileage"] + 99))


@then(parsers.parse("car {vid:d} is also listed as {other:d}"))
def also_listed(ctx, vid, other):
    c = {c["id"]: c for c in ctx["result"]["cars"]}[vid]
    assert c["also_listed_as"] == [other]
    assert ctx["result"]["duplicates_collapsed"] == 1


# ------------------------------------------------------------- list_dealers

DEALER_ARGS = {
    'fuel "elektrisch", postcode "2800" and radius 40 km': dict(fuel="elektrisch", postcode="2800", radius_km=40),
    'fuel "elektrisch"': dict(fuel="elektrisch"),
    "radius only": dict(radius_km=5),
}


@when(parsers.parse("I list dealers with {what} expecting an error"))
def dealers_error(ctx, what):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.list_dealers(**DEALER_ARGS[what]))
    ctx["error"] = str(e.value)


@when(parsers.re(r"I list dealers with (?P<what>(?!.*expecting an error$).+)"))
def dealers(ctx, what):
    ctx["dealers"] = asyncio.run(server.list_dealers(**DEALER_ARGS[what]))


@then(parsers.parse("I get {n:d} dealers"))
def dealer_count(ctx, n):
    assert ctx["dealers"]["count"] == n, [d["name"] for d in ctx["dealers"]["dealers"]]


@then(parsers.parse('the first dealer is "{name}" with {n:d} car at {km:f} km'))
def first_dealer(ctx, name, n, km):
    d = ctx["dealers"]["dealers"][0]
    assert (d["name"], d["cars"], d["distance_km"]) == (name, n, km)


@then(parsers.parse('the first dealer is in "{city}"'))
def first_dealer_city(ctx, city):
    assert ctx["dealers"]["dealers"][0]["city"] == city


@then(parsers.parse('the dealer in "{city}" has {n:d} cars from {eur:d} euro'))
def dealer_in(ctx, city, n, eur):
    d = next(d for d in ctx["dealers"]["dealers"] if d["city"] == city)
    assert (d["cars"], d["cheapest_eur"]) == (n, eur)


@then(parsers.parse('the dealer in "{city}" has {n:d} cars of "{brands}"'))
def dealer_brands(ctx, city, n, brands):
    d = next(d for d in ctx["dealers"]["dealers"] if d["city"] == city)
    assert (d["cars"], ", ".join(sorted(d["brands"]))) == (n, brands)


@then(parsers.parse('the sales status is "{status}" with code {code:d}'))
def sales_status(ctx, status, code):
    c = ctx["car"]
    assert (c["status"], c["sales_status_code"], c["reserved"]) == (status, code, False)


@then("the availability note says to call the dealer")
def availability_note(ctx):
    assert "call the dealer" in ctx["car"]["availability_note"]


@given(parsers.parse("car {vid:d} is listed again as {new:d} without VIN on the copy"))
def again_vin_on_one(api, vid, new):
    v = next(v for v in api.vehicles if v["Id"] == vid)
    api.vehicles.append(clone(v, new, ChassisNumber=None))


@given(parsers.parse("car {vid:d} is listed again as {new:d} with another VIN"))
def again_other_vin(api, vid, new):
    v = next(v for v in api.vehicles if v["Id"] == vid)
    api.vehicles.append(clone(v, new, ChassisNumber="WVWZZZ1KZ9W000001"))
