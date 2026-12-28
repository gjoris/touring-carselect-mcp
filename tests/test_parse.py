from touring_carselect_mcp import parse

from .fake_api import detail_vehicle

SITE = "https://carselect.touring.be"


def test_norm():
    assert parse.norm("  Škoda  ENYAQ-iV ") == "skoda enyaq iv"
    assert parse.norm(None) == ""


def test_text_strips_html_and_scripts():
    s = "<p>Pompe &agrave; chaleur</p><script>alert(1)</script><ul><li>A</li><li>B</li></ul>x<br/>y"
    assert parse.text(s) == "Pompe à chaleur\nA\nB\nx\ny"
    assert parse.text(None) == ""


def test_dates_and_year():
    assert parse._date("2026-10-23T00:00:00") == "2026-10-23"
    assert parse._date("23/10/2026") is None
    assert parse.year({"FirstRegistration": None, "ConstructionDate": "2024-05-01T00:00:00"}) == 2024
    assert parse.year({"ModelYear": 2023}) == 2023
    assert parse.year({"ModelYear": True}) is None
    assert parse.year({}) is None


def test_numbers():
    assert parse._num(49990.0) == 49990
    assert parse._num(53889.99) == 53889.99
    assert parse._num(True) is None
    assert parse._num("12") is None


def test_price_prefers_a_promo_price():
    assert parse.price({"PriceB2C": 30000.0, "PromoPrice": 28500.0}) == 28500
    assert parse.price({"PriceB2C": 30000.0, "PromoPrice": None}) == 30000


def test_reserved_is_tri_state():
    assert parse.reserved({"SalesStatusValue": "Te Koop"}) is False
    assert parse.reserved({"SalesStatusValue": "For sale"}) is False
    assert parse.reserved({"SalesStatusValue": "Gereserveerd"}) is True
    assert parse.reserved({"SalesStatusValue": "Verkocht"}) is None
    assert parse.reserved({}) is None


def test_car_url():
    assert parse.car_url({"SEOUrl": "/detail/?kia-ev3-1"}, SITE) == SITE + "/detail/?kia-ev3-1"
    assert parse.car_url({"Id": 5, "SEOUrl": None}, SITE) == SITE + "/detail/?vehicleid=5"


def test_equipment_skips_hidden_foreign_and_empty_options():
    v = {
        "Id": 1,
        "Options": [
            {"VehicleId": 1, "Category": "Veiligheid", "Reference": "360° camera", "Value": None},
            {"VehicleId": 1, "Category": None, "Reference": "Trekhaak", "Value": "Trekhaak"},
            {"VehicleId": 2, "Category": "Veiligheid", "Reference": "Warmtepomp"},
            {"VehicleId": 1, "Category": "Comfort", "Reference": "Verborgen", "Hide": True},
            {"VehicleId": 1, "Category": "Comfort", "Reference": " "},
            "nonsense",
        ],
    }
    assert parse.equipment(v) == {"Veiligheid": ["360° camera"], "Overig": ["Trekhaak"]}


def test_flags_patterns():
    f = parse.equipment_flags(
        [("title", "Pompe à chaleur"), ("option", "Surround view"), ("option", "Attelage amovible")]
    )
    assert f["heat_pump"] and f["camera_360"] and f["tow_hitch"]
    assert parse.equipment_flags([("title", "LED")])["heat_pump"] is None


def test_warranty_without_months():
    w = parse.warranty({"Warranty": None, "WarrantyNumberOfMonths": None})
    assert w["months"] is None and w["label"] is None
    assert w["programme_source"] == parse.CHARTER_URL


def test_detail_of_the_enyaq():
    d = parse.detail(detail_vehicle(1664726), SITE)
    assert d["vin"] == "TMBJH9NY4VF086899"
    assert d["warranty"]["label"] == "12 maanden"
    assert d["car_pass_url"].startswith("https://public.car-pass.be/")
    assert "360° camera" in d["equipment"]["Veiligheid"]
    assert d["accident_free"] is True


def test_detail_without_title():
    v = dict(detail_vehicle(1664726), Description=None, IsAccidentFree=None, AvailableForTestDrive=None)
    d = parse.detail(v, SITE)
    assert d["version"] is None and d["accident_free"] is None and d["test_drive"] is None


def test_dealer_with_postcode_and_town_swapped():
    d = parse.dealer({"BranchAddressZip": "Brussel", "BranchAddressTown": "1000"})
    assert (d["postcode"], d["city"]) == ("1000", "Brussel")


def test_dealer_postcode_with_spaces_and_no_postcode_at_all():
    assert parse.dealer({"BranchAddressZip": "8200 ", "BranchAddressTown": "Brugge"})["postcode"] == "8200"
    d = parse.dealer({"BranchAddressZip": None, "BranchAddressTown": "Mechelen"})
    assert (d["postcode"], d["city"]) == (None, "Mechelen")


def test_negations_and_mixed_evidence():
    f = parse.equipment_flags([("remarks", "Sans pompe à chaleur"), ("remarks", "no tow bar")])
    assert f["heat_pump"] is False and f["tow_hitch"] is False
    f = parse.equipment_flags([("remarks", "zonder warmtepomp"), ("option", "Warmtepomp")])
    assert f["heat_pump"] is True
    assert [e["negated"] for e in f["heat_pump_evidence"]] == [False, True]


def test_evidence_is_a_snippet_around_the_match():
    line = "x" * 300 + " warmtepomp " + "y" * 300
    e = parse.equipment_flags([("remarks", line)])["heat_pump_evidence"][0]
    assert "warmtepomp" in e["text"] and len(e["text"]) < 200


def test_remarks_are_truncated(monkeypatch):
    monkeypatch.setattr(parse, "MAX_REMARKS", 10)
    v = dict(detail_vehicle(1664726), Remarks="<p>" + "a" * 50 + "</p>")
    assert parse.detail(v, SITE)["remarks"] == "a" * 10 + " …"


import pytest  # noqa: E402


@pytest.mark.parametrize(
    "line,pct",
    [
        ("- Batterie en très bon état (92 % SOH)", 92),
        ("en beschikt over een batterij met een uitstekende SOH van 92%.", 92),
        ("santé de la batterie (SOH) : 94 % selon le test intégré Tesla.", 94),
        ("Moba Batterij State of Health Certificaat met resultaat van 98%", 98),
        ("Long Range Dual Motor 408pk in zeer goede staat, SOH 91,41%.", 91.41),
        ("- État de santé de la batterie (SOH) : 92 %", 92),
        ("- State of Health-batterijrapport bij EV/PHEV", None),
        ("SOH 15%", None),
    ],
)
def test_state_of_health(line, pct):
    assert parse.battery({"Remarks": line, "Description": None})["soh_pct"] == pct


@pytest.mark.parametrize(
    "remarks,kwh",
    [
        ("🔋 Batterijcapaciteit: 61 kWh", 61),
        ("- Capacité de la batterie : 93,4 kWh", 93.4),
        ("Verbruik 15,6 kWh/100 km", None),
        ("Batterij in topconditie, 1000 kWh geladen", None),
    ],
)
def test_capacity_from_remarks(remarks, kwh):
    b = parse.battery({"Remarks": remarks, "Description": "Comfort"})
    assert b["kwh"] == kwh
    assert b["kwh_source"] == ("remarks" if kwh else None)


@pytest.mark.parametrize(
    "remarks,until",
    [
        ("GARANTIE OP BATTERIJ TOT 07/11/2030", "2030-11-07"),
        ("Garantie batterie Jaguar jusqu'en 10/2029", "2029-10"),
        ("BMW geeft 8 jaar of 160000km garantie op de batterij!!", None),
    ],
)
def test_battery_warranty(remarks, until):
    b = parse.battery({"Remarks": remarks})
    assert b["warranty_until"] == until
    assert b["warranty_text"]


def test_no_battery_data():
    b = parse.battery({})
    assert b == {
        "kwh": None, "kwh_source": None, "kwh_text": None, "soh_pct": None, "soh_text": None,
        "warranty_until": None, "warranty_text": None, "range_km": None, "charging_kw": None,
    }


def test_first_state_of_health_wins():
    assert parse.battery({"Remarks": "SOH 92%<br>SOH batterie : 90 %"})["soh_pct"] == 92


def test_implausible_capacity_is_skipped_for_the_next_one():
    assert parse.battery({"Remarks": "Batterij: 400 kWh geladen, capaciteit 64 kWh"})["kwh"] == 64
