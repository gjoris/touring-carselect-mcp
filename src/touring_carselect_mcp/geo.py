"""Belgian postcode -> approximate coordinates (GeoNames, CC BY 4.0)."""

from __future__ import annotations

import math
import re
import unicodedata
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def postcodes() -> dict[str, tuple[str, float, float]]:
    out: dict[str, tuple[str, float, float]] = {}
    text = resources.files(__package__).joinpath("data/be_postcodes.tsv").read_text("utf-8")
    for line in text.splitlines()[1:]:
        pc, place, lat, lon = line.split("\t")
        out[pc] = (place, float(lat), float(lon))
    return out


def lookup(postcode: str | int) -> tuple[str, float, float] | None:
    pc = str(postcode).strip()
    hit = postcodes().get(pc)
    if hit:
        return hit
    # Some postcodes (e.g. company/PO codes) are missing; fall back to the
    # nearest lower code in the same hundred, which is usually the same area.
    if pc.isdigit() and len(pc) == 4:
        n = int(pc)
        for cand in range(n - 1, (n // 100) * 100 - 1, -1):
            hit = postcodes().get(str(cand))
            if hit:
                return hit
    return None


# Names the dealers use that differ from the GeoNames place name.
_PLACE_ALIASES = {"brussel": "1000", "brussels": "1000", "bruxelles": "1000"}


@lru_cache(maxsize=1)
def _places() -> dict[str, str]:
    out: dict[str, str] = {}
    for pc, (place, _, _) in sorted(postcodes().items()):
        out.setdefault(_norm(place), pc)
    return out


def _norm(s: str) -> str:
    t = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def lookup_place(name: str | None) -> tuple[str, float, float] | None:
    """Coordinates of a place by name (first postcode with that name)."""
    key = _norm(name or "")
    pc = _PLACE_ALIASES.get(key) or _places().get(key)
    return postcodes()[pc] if pc else None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
