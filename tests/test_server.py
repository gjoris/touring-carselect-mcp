import asyncio

import pytest

from touring_carselect_mcp import server

from .fake_api import FakeApi


def test_model_matching_ignores_spaces_and_dots():
    assert server.model_matches("ID.3", "ID.3", None)
    assert server.model_matches("mg4", "MG 4", "Comfort")
    assert server.model_matches("comfort", "MG 4", "Comfort")
    assert not server.model_matches("...", "MG 4", None)


def test_fuel_aliases():
    assert server.fuel_ids("EV") == [3]
    assert server.fuel_ids("Hybride") == [13, 4, 10]
    assert server.fuel_ids(None) is None


@pytest.mark.parametrize("ref,vid", [("1664726", 1664726), (" 1664726 ", 1664726), ("x?a-b-1664726&abBranchId=1", 1664726)])
def test_car_id(ref, vid):
    assert server.car_id(ref) == vid


def test_get_car_with_another_vehicle_in_the_answer(monkeypatch):
    fake = FakeApi()
    fake.details[1662211] = fake.details[1664726]
    from touring_carselect_mcp.cfm import CfmClient

    monkeypatch.setattr(server, "client", CfmClient("https://api.example", transport=fake.transport()))
    with pytest.raises(ValueError, match="probably sold"):
        asyncio.run(server.get_car("1662211"))


def test_main_runs_the_server(monkeypatch):
    called = []
    monkeypatch.setattr(server.server, "run", lambda: called.append(1))
    server.main()
    assert called == [1]
