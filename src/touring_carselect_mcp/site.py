"""Where Touring CarSelect lives in Carflow Manager.

The function codes come from the `data-function-code` attributes of the plugins
on the public pages (28 Dec 2026):

- stock list ``/auto-kopen/``: ``stock-general`` and ``search-general``;
- car page ``/detail/``: ``car-details``.

Every value can be overridden with an environment variable, so the same client
can be pointed at another Carflow Manager site.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    name: str
    site_url: str
    api_base: str
    culture: str
    stock_function: str
    search_function: str
    details_function: str


TOURING_CARSELECT = Site(
    name="Touring CarSelect",
    site_url="https://carselect.touring.be",
    api_base="https://function.touringcarselect.be",
    culture="nl-BE",
    stock_function="ab86ecba-0bde-48ae-90bf-79067beb3e61",
    search_function="ff475b0f-f540-480c-8fb2-580f5f097f00",
    details_function="3eec878b-6943-4ce1-966e-301ecaa50061",
)

_ENV = {
    "name": "TCS_SITE_NAME",
    "site_url": "TCS_SITE_URL",
    "api_base": "TCS_API_BASE",
    "culture": "TCS_CULTURE",
    "stock_function": "TCS_STOCK_FUNCTION",
    "search_function": "TCS_SEARCH_FUNCTION",
    "details_function": "TCS_DETAILS_FUNCTION",
}


def from_env(base: Site = TOURING_CARSELECT) -> Site:
    values = {field: os.environ.get(env, "").strip() or getattr(base, field) for field, env in _ENV.items()}
    values["site_url"] = values["site_url"].rstrip("/")
    values["api_base"] = values["api_base"].rstrip("/")
    return Site(**values)
