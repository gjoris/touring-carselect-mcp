import pytest

from touring_carselect_mcp import cfm


@pytest.fixture(autouse=True)
def no_throttle(monkeypatch):
    """Tests never wait between requests."""
    monkeypatch.setattr(cfm, "MIN_INTERVAL_S", 0.0)
