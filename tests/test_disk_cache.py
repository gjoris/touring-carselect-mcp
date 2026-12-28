import asyncio
import json
import os
import time

import httpx
import pytest

from touring_carselect_mcp import cfm
from touring_carselect_mcp.cfm import CfmClient, CfmError, DiskCache, NotFound, default_cache_dir


def ok(data):
    return {"Exceptions": None, "Body": {"Exceptions": None, "Data": data}}


class Api:
    def __init__(self):
        self.calls = 0
        self.status = 200
        self.env = ok({"n": 1})

    def __call__(self, req):
        self.calls += 1
        if self.status != 200:
            return httpx.Response(self.status)
        return httpx.Response(200, json=self.env)


def client(api, cache_dir):
    return CfmClient("https://api.example", transport=httpx.MockTransport(api), cache_dir=cache_dir)


def run(coro):
    return asyncio.run(coro)


def test_default_cache_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("TCS_CACHE_DIR")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert default_cache_dir() == tmp_path / "touring-carselect-mcp"
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert str(default_cache_dir()).endswith(".cache/touring-carselect-mcp")
    for off in ("", "off", "0", "none"):
        monkeypatch.setenv("TCS_CACHE_DIR", off)
        assert default_cache_dir() is None
    monkeypatch.setenv("TCS_CACHE_DIR", "~/x")
    assert str(default_cache_dir()).endswith("/x")


def test_a_new_client_reads_the_disk_cache(tmp_path):
    api = Api()
    assert run(client(api, tmp_path).run_data("x")) == {"n": 1}
    assert run(client(api, tmp_path).run_data("x")) == {"n": 1}
    assert api.calls == 1


def test_the_default_client_uses_the_env_dir(isolated_cache):
    api = Api()
    c = CfmClient("https://api.example", transport=httpx.MockTransport(api))
    run(c.run_data("x"))
    assert list(isolated_cache.glob("*.json"))


def test_stale_copy_is_served_when_the_api_fails(tmp_path, monkeypatch):
    api = Api()
    run(client(api, tmp_path).run_data("x"))
    monkeypatch.setattr(cfm, "CACHE_TTL_S", -1)
    api.status = 503
    assert run(client(api, tmp_path).run_data("x")) == {"n": 1}


def test_too_old_stale_copy_is_not_served(tmp_path, monkeypatch):
    api = Api()
    run(client(api, tmp_path).run_data("x"))
    monkeypatch.setattr(cfm, "CACHE_TTL_S", -1)
    monkeypatch.setattr(cfm, "STALE_MAX_S", -1)
    api.status = 503
    with pytest.raises(CfmError, match="HTTP 503"):
        run(client(api, tmp_path).run_data("x"))


def test_failure_without_any_copy(tmp_path):
    api = Api()
    api.status = 500
    with pytest.raises(CfmError):
        run(client(api, None).run_data("x"))


def test_error_answers_are_never_cached(tmp_path):
    api = Api()
    api.env = {"Exceptions": None, "Body": {"Exceptions": [{"Message": "Vehicle Not Found!", "StatusCode": 404}]}}
    for _ in range(2):
        with pytest.raises(NotFound):
            run(client(api, tmp_path).run_data("x"))
    assert api.calls == 2
    assert not list(tmp_path.glob("*.json"))


def test_corrupt_or_foreign_files_are_ignored(tmp_path):
    d = DiskCache(tmp_path)
    d.put("k", {"a": 1}, time.time())
    assert d.get("k")[1] == {"a": 1}
    path = d._path("k")
    for content in ("not json", json.dumps({"key": "other", "t": 1, "value": 1}), json.dumps({"key": "k", "t": "x"}), "[1]"):
        path.write_text(content)
        assert d.get("k") is None


def test_unwritable_cache_is_not_an_error(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    DiskCache(blocker / "sub").put("k", {"a": 1}, time.time())  # parent is a file


def test_old_files_are_pruned_at_start(tmp_path, monkeypatch):
    d = DiskCache(tmp_path)
    d.put("old", {"a": 1}, time.time())
    os.utime(d._path("old"), (0, 0))
    d.put("new", {"a": 2}, time.time())
    client(Api(), tmp_path)
    assert d.get("old") is None and d.get("new")


def test_prune_survives_files_that_vanish(tmp_path, monkeypatch):
    d = DiskCache(tmp_path)
    d.put("k", {"a": 1}, time.time())
    os.utime(d._path("k"), (0, 0))

    def boom(self, *a, **k):
        raise OSError("gone")

    monkeypatch.setattr(type(d._path("k")), "unlink", boom)
    d.prune(1, time.time())


def test_without_disk_cache_answers_stay_in_memory(tmp_path):
    api = Api()
    c = client(api, None)
    run(c.run_data("x"))
    run(c.run_data("x"))
    assert api.calls == 1 and c.disk is None
