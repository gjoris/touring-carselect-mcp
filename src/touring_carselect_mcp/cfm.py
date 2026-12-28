"""Generic, polite client for the Carflow Manager (CFM) public function API.

CFM sites (such as Touring CarSelect) embed "plugins" identified by a function
code. Each plugin can be run as JSON:

    GET {api}/v1/Functions/{function_code}/run/data/culture/{culture}[/{query}]

with the header ``Templates: 1`` and, for stock plugins, the filter as JSON in a
header named ``Filter-{function_code}``. ``query`` is ``key=value&...`` in the
path (``PageIndex``, ``ItemsPerPage``, ``vehicleid``).

Everything downloaded here is untrusted data. It is only parsed as JSON, never
executed.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any
from urllib.parse import quote

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MIN_INTERVAL_S = max(1.0, float(os.environ.get("TCS_MIN_INTERVAL_S", "1.2")))
CACHE_TTL_S = float(os.environ.get("TCS_CACHE_TTL_S", "900"))
MAX_BYTES = 20 * 1024 * 1024  # a stock page of 100 cars is ~1.3 MB
MAX_CACHE_ENTRIES = 500


class CfmError(RuntimeError):
    pass


class NotFound(CfmError):
    pass


def _query(params: dict[str, Any] | None) -> str:
    if not params:
        return ""
    return "/" + "&".join(f"{quote(str(k), safe='')}={quote(str(v), safe='')}" for k, v in params.items())


def _exceptions(env: Any) -> list[Any]:
    """CFM reports errors in `Exceptions` at the top level or inside `Body`."""
    out: list[Any] = []
    if isinstance(env, dict):
        out += env.get("Exceptions") or []
        body = env.get("Body")
        if isinstance(body, dict):
            out += body.get("Exceptions") or []
    return out


def _message(e: Any) -> str:
    return str(e.get("Message") if isinstance(e, dict) else e)


class CfmClient:
    def __init__(
        self,
        api_base: str,
        culture: str = "nl-BE",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.culture = culture
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, Any]] = {}

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    "Accept-Language": f"{self.culture},nl;q=0.9",
                    "Templates": "1",
                },
                timeout=httpx.Timeout(60.0, connect=15.0),
                transport=self._transport,
            )
        return self._client

    def _remember(self, key: str, value: Any) -> None:
        if key not in self._cache and len(self._cache) >= MAX_CACHE_ENTRIES:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = (time.time(), value)

    def _fresh(self, key: str) -> Any:
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            return hit[1]
        return None

    async def get_json(self, path: str, headers: dict[str, str] | None = None) -> Any:
        url = self.api_base + path
        key = url + "\n" + json.dumps(headers or {}, sort_keys=True)
        if (hit := self._fresh(key)) is not None:
            return hit
        async with self._lock:
            if (hit := self._fresh(key)) is not None:
                return hit
            value = await self._download(url, headers or {})
            self._remember(key, value)
            return value

    async def _download(self, url: str, headers: dict[str, str]) -> Any:
        wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            resp = await self._get_client().get(url, headers=headers)
        except httpx.HTTPError as e:
            raise CfmError(f"network error for {url}: {e}") from None
        finally:
            self._last = time.monotonic()
        if resp.status_code in (403, 429):
            raise CfmError(f"HTTP {resp.status_code} for {url}: the API is rate-limiting or blocking; wait before retrying")
        if resp.status_code != 200:
            raise CfmError(f"HTTP {resp.status_code} for {url}")
        if len(resp.content) > MAX_BYTES:
            raise CfmError(f"response too large for {url}")
        try:
            return resp.json()
        except ValueError:
            raise CfmError(f"no JSON from {url}") from None

    async def run_data(
        self,
        function_code: str,
        query: dict[str, Any] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run a plugin as JSON and return `Body.Data`."""
        path = f"/v1/Functions/{quote(function_code, safe='')}/run/data/culture/{self.culture}{_query(query)}"
        headers = {f"Filter-{function_code}": json.dumps(filter, separators=(",", ":"))} if filter else None
        env = await self.get_json(path, headers)
        errors = _exceptions(env)
        if errors:
            msg = "; ".join(_message(e) for e in errors)
            if any(isinstance(e, dict) and e.get("StatusCode") == 404 for e in errors) or "not found" in msg.lower():
                raise NotFound(msg)
            raise CfmError(f"CFM error for {path}: {msg}")
        body = env.get("Body") if isinstance(env, dict) else None
        data = body.get("Data") if isinstance(body, dict) else None
        if not isinstance(data, dict):
            raise CfmError(f"unexpected CFM response for {path}: no Body.Data")
        return data

    async def run(self, function_code: str, query: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run a plugin as rendered HTML; returns the envelope (`Body` is HTML, `Data` its settings)."""
        path = f"/v1/Functions/{quote(function_code, safe='')}/run/culture/{self.culture}{_query(query)}"
        env = await self.get_json(path)
        errors = _exceptions(env)
        if errors:
            raise CfmError(f"CFM error for {path}: " + "; ".join(_message(e) for e in errors))
        if not isinstance(env, dict) or not isinstance(env.get("Body"), str):
            raise CfmError(f"unexpected CFM response for {path}: no Body")
        return env
