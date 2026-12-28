import pytest

from touring_carselect_mcp import cfm


@pytest.fixture(autouse=True)
def no_throttle(monkeypatch):
    """Tests never wait between requests."""
    monkeypatch.setattr(cfm, "MIN_INTERVAL_S", 0.0)


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    """Never touch the real ~/.cache from tests."""
    monkeypatch.setenv("TCS_CACHE_DIR", str(tmp_path / "cache"))
    return tmp_path / "cache"
