"""Turn Carflow Manager vehicle records into compact, typed results.

Records are untrusted JSON from the API. Only plain values are read; HTML in
free-text fields is reduced to text and never rendered or executed.
"""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

CHARTER_URL = "https://carselect.touring.be/kwaliteitscharter/"
MAX_REMARKS = 6000
CHARTER_NOTE = "Touring CarSelect quality charter: every car has at least 1 year of legal warranty"


def norm(s: Any) -> str:
    t = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def _num(v: Any) -> int | float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() else round(float(v), 2)
    return None


def _str(v: Any) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


def _date(v: Any) -> str | None:
    s = _str(v)
    return s[:10] if s and re.match(r"\d{4}-\d{2}-\d{2}", s) else None


def text(v: Any) -> str:
    """Plain text from a dealer field that may contain HTML."""
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", str(v or ""))
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h\d|tr)>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    lines = (" ".join(ln.split()) for ln in s.splitlines())
    return "\n".join(ln for ln in lines if ln)


def year(v: dict[str, Any]) -> int | None:
    for key in ("FirstRegistration", "ConstructionDate"):
        d = _date(v.get(key))
        if d:
            return int(d[:4])
    y = v.get("ModelYear")
    return y if isinstance(y, int) and not isinstance(y, bool) else None


def price(v: dict[str, Any]) -> int | float | None:
    promo = _num(v.get("PromoPrice"))
    return promo if promo else _num(v.get("PriceB2C"))


def reserved(v: dict[str, Any]) -> bool | None:
    s = norm(v.get("SalesStatusValue"))
    if re.search(r"reserv", s):
        return True
    if s in ("te koop", "for sale", "a vendre"):
        return False
    return None


def _postcode_and_town(zip_: Any, town: Any) -> tuple[str | None, str | None]:
    """Some branches have the town in the postcode field and the postcode in the town field."""
    z, t = _str(zip_), _str(town)
    if z and not re.fullmatch(r"\d{4}", z) and t and re.fullmatch(r"\d{4}", t):
        z, t = t, z
    return z, t


def dealer(v: dict[str, Any]) -> dict[str, Any]:
    street = " ".join(x for x in (_str(v.get("BranchAddressStreet")), _str(v.get("BranchAddressNumber"))) if x)
    postcode, city = _postcode_and_town(v.get("BranchAddressZip"), v.get("BranchAddressTown"))
    return {
        "id": v.get("BranchId"),
        "name": _str(v.get("BranchName")),
        "group": _str(v.get("LocationGroupName")),
        "street": street or None,
        "postcode": postcode,
        "city": city,
        "phone": _str(v.get("BranchPhone")),
        "email": _str(v.get("BranchEmail")),
    }


def car_url(v: dict[str, Any], site_url: str) -> str:
    seo = _str(v.get("SEOUrl"))
    if seo and seo.startswith("/"):
        return site_url + seo
    return f"{site_url}/detail/?vehicleid={v.get('Id')}"


def summarize(v: dict[str, Any], site_url: str) -> dict[str, Any]:
    warranty = v.get("WarrantyNumberOfMonths") or v.get("Warranty")
    return {
        "id": v.get("Id"),
        "brand": _str(v.get("Brand")),
        "model": _str(v.get("Model")),
        "version": _str(v.get("Description")),
        "category": _str(v.get("CarCategory")),
        "fuel": _str(v.get("FuelType")),
        "transmission": _str(v.get("TransmissionType")),
        "body": _str(v.get("Bodywork")),
        "first_registration": _date(v.get("FirstRegistration")),
        "year": year(v),
        "km": _num(v.get("Mileage")),
        "power_kw": _num(v.get("Kw")),
        "price_eur": price(v),
        "vat_deductible": v.get("IsVatDeductable") if isinstance(v.get("IsVatDeductable"), bool) else None,
        "battery_kwh": _num(v.get("BatteryCapacity")),
        "range_km": _num(v.get("ElectricRange")),
        "warranty_months": warranty if isinstance(warranty, int) and not isinstance(warranty, bool) else None,
        "status": _str(v.get("SalesStatusValue")),
        "reserved": reserved(v),
        "dealer": dealer(v),
        "url": car_url(v, site_url),
    }


# --------------------------------------------------------- equipment flags

FLAGS = {
    "heat_pump": re.compile(r"warmtepomp|heat\s*-?\s*pump|pompe\s+[aà]\s+chaleur|w[aä]rmepumpe", re.I),
    "tow_hitch": re.compile(r"trekhaak|attelage|tow\s*(bar|hitch)|anh[aä]ngerkupplung|crochet\s+d", re.I),
    "camera_360": re.compile(
        r"(camera|cam[eé]ra|cam\b|view|vision|zicht)[^\n.;|]{0,25}360|360\s*°?[^\n.;|]{0,25}(camera|cam[eé]ra|cam\b|view|vision|zicht)|around\s*view|surround\s*view",
        re.I,
    ),
}


def equipment(v: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for o in v.get("Options") or []:
        if not isinstance(o, dict) or o.get("Hide") is True:
            continue
        if o.get("VehicleId") not in (None, v.get("Id")):
            continue  # stock-list records carry options of other cars
        name = _str(o.get("Value")) or _str(o.get("Reference"))
        if name:
            out.setdefault(_str(o.get("Category")) or "Overig", []).append(name.strip('"'))
    return out


# A negation shortly before the item: "geen trekhaak", "sans pompe à chaleur", "no tow bar".
_NEGATION = re.compile(r"\b(geen|zonder|niet|sans|pas\s+de|no|not|without|kein\w*|ohne)\b[^.;|\n]{0,15}$", re.I)


def _snippet(line: str, start: int, end: int, width: int = 80) -> str:
    a, b = max(0, start - width), min(len(line), end + width)
    return ("…" if a else "") + line[a:b].strip() + ("…" if b < len(line) else "")


def equipment_flags(sources: list[tuple[str, str]]) -> dict[str, Any]:
    """`sources` are (source, line) pairs.

    A flag is True when a line mentions the item, False when the only mentions are
    negated ("geen trekhaak"), and None when nothing mentions it ("not listed").
    """
    out: dict[str, Any] = {}
    for name, rx in FLAGS.items():
        hits = []
        for src, line in sources:
            m = rx.search(line)
            if m:
                negated = bool(_NEGATION.search(line[: m.start()]))
                hits.append({"source": src, "text": _snippet(line, m.start(), m.end()), "negated": negated})
        hits.sort(key=lambda h: h["negated"])
        if any(not h["negated"] for h in hits):
            out[name] = True
        else:
            out[name] = False if hits else None
        out[f"{name}_evidence"] = hits[:5]
    return out


def warranty(v: dict[str, Any]) -> dict[str, Any]:
    months = v.get("WarrantyNumberOfMonths") or v.get("Warranty")
    months = months if isinstance(months, int) and not isinstance(months, bool) else None
    return {
        "months": months,
        "label": f"{months} maanden" if months else None,
        "end_factory_warranty": _date(v.get("EndFactoryWarranty")),
        "programme": CHARTER_NOTE,
        "programme_source": CHARTER_URL,
    }


def detail(v: dict[str, Any], site_url: str) -> dict[str, Any]:
    base = summarize(v, site_url)
    eq = equipment(v)
    sources = [("option", item) for items in eq.values() for item in items]
    if base["version"]:
        sources.append(("title", base["version"]))
    remarks = text(v.get("Remarks"))
    sources += [("remarks", line) for line in remarks.splitlines()]
    if len(remarks) > MAX_REMARKS:
        remarks = remarks[:MAX_REMARKS] + " …"
    base.update(
        {
            "vin": _str(v.get("ChassisNumber")),
            "price_excl_vat_eur": _num(v.get("PriceB2CVatExcluded")),
            "accident_free": v.get("IsAccidentFree") if isinstance(v.get("IsAccidentFree"), bool) else None,
            "previous_owners": _num(v.get("PreviousOwners")),
            "colour": _str(v.get("OuterColor")),
            "interior": " ".join(x for x in (_str(v.get("Upholstery")), _str(v.get("InnerColor"))) if x) or None,
            "doors": _num(v.get("NumberOfDoors")),
            "seats": _num(v.get("NumberOfPersons")),
            "co2_g_km": _num(v.get("Co2Emissions")),
            "towing_kg_braked": _num(v.get("TowingWeightWithBrakes")),
            "charging_kw": _num(v.get("ChargingPower")),
            "car_pass_url": _str(v.get("CarPassHistoryReportUrl")),
            "test_drive": v.get("AvailableForTestDrive") if isinstance(v.get("AvailableForTestDrive"), bool) else None,
            "published": _date(v.get("CreatedDate")),
            "modified": _date(v.get("ModifiedDate")),
            "warranty": warranty(v),
            "equipment": eq,
            **equipment_flags(sources),
            "remarks": remarks or None,
            "images": [u for u in (v.get("ImageUrls") or [])[:6] if isinstance(u, str)],
        }
    )
    return base
