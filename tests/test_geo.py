from touring_carselect_mcp import geo


def test_known_and_fallback_postcodes():
    assert geo.lookup("2800")[0]
    assert geo.lookup(" 2800 ") == geo.lookup(2800)
    # a postcode missing from the table falls back to a lower one in the same hundred
    missing = next(str(n) for n in range(1001, 9999) if str(n) not in geo.postcodes() and str((n // 100) * 100) in geo.postcodes())
    assert geo.lookup(missing) is not None


def test_unknown_postcodes():
    assert geo.lookup("abc") is None
    assert geo.lookup("0000") is None


def test_haversine():
    assert geo.haversine_km(51.0, 4.0, 51.0, 4.0) == 0
    assert 110 < geo.haversine_km(50.0, 4.0, 51.0, 4.0) < 112


def test_fallback_walks_down_several_codes():
    # 2899 is not a postcode; the nearest lower one in the 28xx range is 2890
    assert "2899" not in geo.postcodes()
    assert geo.lookup("2899") == geo.lookup("2890")


def test_place_lookup_by_name():
    assert geo.lookup_place("Mechelen") == geo.lookup("2800")
    assert geo.lookup_place("Brussel") == geo.lookup("1000")
    assert geo.lookup_place("brussels") == geo.lookup("1000")
    assert geo.lookup_place("Nergensdorp") is None
    assert geo.lookup_place(None) is None
