from touring_carselect_mcp.site import TOURING_CARSELECT, from_env


def test_defaults(monkeypatch):
    for k in ("TCS_API_BASE", "TCS_STOCK_FUNCTION"):
        monkeypatch.delenv(k, raising=False)
    assert from_env() == TOURING_CARSELECT


def test_environment_overrides(monkeypatch):
    monkeypatch.setenv("TCS_API_BASE", "https://function.example.be/")
    monkeypatch.setenv("TCS_SITE_URL", "https://dealer.example.be/")
    monkeypatch.setenv("TCS_STOCK_FUNCTION", "  abc  ")
    monkeypatch.setenv("TCS_DETAILS_FUNCTION", "")
    s = from_env()
    assert s.api_base == "https://function.example.be"
    assert s.site_url == "https://dealer.example.be"
    assert s.stock_function == "abc"
    assert s.details_function == TOURING_CARSELECT.details_function
