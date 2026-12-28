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
AVAILABILITY_NOTE = (
    "Touring CarSelect only lists cars that are for sale (every car had status 2 \"Te Koop\" on "
    "28 Dec 2026); reserved or sold cars disappear from the stock without a status. "
    "Always call the dealer to confirm the car is still available."
)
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


# ---------------------------------------------------------------- battery

_KWH = re.compile(r"(?<![\d.,])(\d{2,3}(?:[.,]\d{1,2})?)\s*kwh\b(?!\s*/)", re.I)
_BATTERY_WORD = re.compile(r"batter|accu|capacit", re.I)
_SOH_KEY = (
    r"soh|state\s+of\s+health|batterijgezondheid|[ée]tat\s+de\s+sant[ée]|sant[ée]\s+de\s+la\s+batterie"
    r"|battery\s+health|batterijconditie"
)
_PCT = r"(\d{2,3}(?:[.,]\d{1,2})?)\s*%"
_SOH = [
    re.compile(rf"(?:{_SOH_KEY})[^%\n]{{0,60}}?{_PCT}", re.I),
    re.compile(rf"{_PCT}\s*\(?\s*(?:{_SOH_KEY})", re.I),
]
_BATTERY_WARRANTY = re.compile(
    r"garantie[^\n]{0,40}?batter|batter[^\n]{0,25}?garantie|warranty[^\n]{0,25}?batter"
    r"|batter[^\n]{0,25}?warranty|waarborg[^\n]{0,25}?batter",
    re.I,
)


def _dec(s: str) -> int | float:
    return _num(float(s.replace(",", "."))) or 0


def _lines(v: dict[str, Any]) -> list[tuple[str, str]]:
    out = [("title", t)] if (t := _str(v.get("Description"))) else []
    return out + [("remarks", ln) for ln in text(v.get("Remarks")).splitlines()]


def battery(v: dict[str, Any]) -> dict[str, Any]:
    """Battery data from the API, else from the title or the dealer's remarks (with the matched text)."""
    out: dict[str, Any] = {
        "kwh": _num(v.get("BatteryCapacity")) or None,
        "kwh_source": None,
        "kwh_text": None,
        "soh_pct": None,
        "soh_text": None,
        "warranty_until": None,
        "warranty_text": None,
        "range_km": _num(v.get("ElectricRange")),
        "charging_kw": _num(v.get("ChargingPower")),
    }
    if out["kwh"]:
        out["kwh_source"] = "api"
    for src, line in _lines(v):
        if not out["kwh"] and (src == "title" or _BATTERY_WORD.search(line)):
            for m in _KWH.finditer(line):
                kwh = _dec(m.group(1))
                if 10 <= kwh <= 250:
                    out.update(kwh=kwh, kwh_source=src, kwh_text=_snippet(line, m.start(), m.end(), 40))
                    break
        if out["soh_pct"] is None:
            for rx in _SOH:
                m = rx.search(line)
                if m and 50 <= _dec(m.group(1)) <= 100:
                    out.update(soh_pct=_dec(m.group(1)), soh_text=_snippet(line, m.start(), m.end(), 40))
                    break
        if out["warranty_text"] is None and (m := _BATTERY_WARRANTY.search(line)):
            out["warranty_text"] = _snippet(line, m.start(), m.end(), 60)
            rest = line[m.start() : m.end() + 60]
            if d := re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", rest):
                out["warranty_until"] = f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}"
            elif d := re.search(r"\b(\d{1,2})/(\d{4})\b", rest):
                out["warranty_until"] = f"{d.group(2)}-{int(d.group(1)):02d}"
    return out


def car_url(v: dict[str, Any], site_url: str) -> str:
    seo = _str(v.get("SEOUrl"))
    if seo and seo.startswith("/"):
        return site_url + seo
    return f"{site_url}/detail/?vehicleid={v.get('Id')}"


def summarize(v: dict[str, Any], site_url: str) -> dict[str, Any]:
    bat = battery(v)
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
        "battery_kwh": bat["kwh"],
        "battery_kwh_source": bat["kwh_source"],
        "battery_soh_pct": bat["soh_pct"],
        "range_km": bat["range_km"],
        "warranty_months": warranty if isinstance(warranty, int) and not isinstance(warranty, bool) else None,
        "status": _str(v.get("SalesStatusValue")),
        "sales_status_code": _num(v.get("SalesStatus")),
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
            "battery": battery(v),
            "car_pass_url": _str(v.get("CarPassHistoryReportUrl")),
            "test_drive": v.get("AvailableForTestDrive") if isinstance(v.get("AvailableForTestDrive"), bool) else None,
            "published": _date(v.get("CreatedDate")),
            "modified": _date(v.get("ModifiedDate")),
            "warranty": warranty(v),
            "availability_note": AVAILABILITY_NOTE,
            "equipment": eq,
            **equipment_flags(sources),
            "remarks": remarks or None,
            "images": [u for u in (v.get("ImageUrls") or [])[:6] if isinstance(u, str)],
        }
    )
    return base
