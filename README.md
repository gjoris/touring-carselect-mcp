# touring-carselect-mcp

[![tests](https://github.com/gjoris/touring-carselect-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gjoris/touring-carselect-mcp/actions/workflows/tests.yml?query=branch%3Amain)
[![live canary](https://github.com/gjoris/touring-carselect-mcp/actions/workflows/canary.yml/badge.svg)](https://github.com/gjoris/touring-carselect-mcp/actions/workflows/canary.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25%20lines%20%2B%20branches-brightgreen)](https://github.com/gjoris/touring-carselect-mcp/blob/main/pyproject.toml)
[![release](https://img.shields.io/github/v/release/gjoris/touring-carselect-mcp)](https://github.com/gjoris/touring-carselect-mcp/releases/latest)
[![python](https://img.shields.io/badge/python-%E2%89%A53.12-blue)](https://github.com/gjoris/touring-carselect-mcp/blob/main/pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/touring-carselect-mcp)](https://github.com/gjoris/touring-carselect-mcp/blob/main/LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the stock of
**Touring CarSelect** — <https://carselect.touring.be>, the Belgian marketplace of used, demo and
new cars from professional dealers that sign Touring's
[quality charter](https://carselect.touring.be/kwaliteitscharter/) (checked cars, at least one
year of legal warranty).

The site is built on **Carflow Manager** (CFM). Its pages load the stock from CFM's public
function API as JSON; this server calls the same API. No login, no browser, no JavaScript is
ever executed.

## Tools

| Tool | What it does |
| --- | --- |
| `search_cars` | Filters: `brand`, `model`, `fuel` (`elektrisch`, `benzine`, `diesel`, `hybride`, `lpg`, `cng`, `waterstof`), `price_min`/`price_max`, `year_min`/`year_max`, `km_max`, `postcode` + `radius_km`, `limit`. Returns price, first registration, km, power, battery kWh (with its source) and state of health, range, warranty months, sales status, dealer and `distance_km`, plus the details URL. |
| `list_dealers` | Dealers with matching cars (filters: `fuel`, `brand`, `price_max`, `postcode` + `radius_km`): name, dealer group, address, phone, e-mail, number of cars, cheapest price, brands and `distance_km`. Built from the stock, so filter by fuel or brand. |
| `get_car` | One car by id (`1664726`) or details URL: equipment by category, flags `heat_pump`, `tow_hitch`, `camera_360` (`true`/`false`/`null`) with the lines that triggered them, battery (capacity, state of health, battery warranty, range, charging power, each with the text it came from), the dealer's remarks as plain text, warranty, VIN, Car-Pass link, accident-free flag, dealer address, phone and e-mail. |

Fuel, brand, price, year and km go to the site's own filters; model and radius are applied
locally. Every filter is also re-checked locally.

Some cars are listed twice, at the same or another branch of a dealer group. A search returns
them once, with the other ids in `also_listed_as`: same VIN, or the same dealer, title, km,
first registration and price while the VINs don't contradict each other (often only one of
the two listings has a VIN). `duplicates_collapsed` counts them.

Example: electric cars of at most € 35,000 within 50 km of 2800 Mechelen. A search over all
electric cars (~1,600 on 28 Dec 2026) takes 16 requests and about 40 s.

```json
{"fuel": "elektrisch", "postcode": "2800", "radius_km": 50, "price_max": 35000}
```

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12.

```bash
git clone https://github.com/gjoris/touring-carselect-mcp.git ~/Development/touring-carselect-mcp
cd ~/Development/touring-carselect-mcp && uv sync
claude mcp add --scope user touring-carselect -- uv run --directory ~/Development/touring-carselect-mcp touring-carselect-mcp
```

Settings (environment variables):

| Variable | Default | Meaning |
| --- | --- | --- |
| `TCS_MIN_INTERVAL_S` | `1.2` | Seconds between requests (never below 1). |
| `TCS_CACHE_TTL_S` | `900` | How long a cached answer counts as fresh (memory and disk). |
| `TCS_CACHE_DIR` | `$XDG_CACHE_HOME/touring-carselect-mcp` or `~/.cache/touring-carselect-mcp` | Disk cache; `off` or empty disables it. |
| `TCS_STALE_MAX_S` | `86400` | Max age of a cached answer served when the API fails. |
| `TCS_MAX_PAGES` | `40` | Max stock pages (100 cars each) per search. |
| `TCS_API_BASE`, `TCS_SITE_URL`, `TCS_CULTURE`, `TCS_STOCK_FUNCTION`, `TCS_SEARCH_FUNCTION`, `TCS_DETAILS_FUNCTION` | Touring CarSelect | Point the client at another Carflow Manager site. |

## How the API works

CFM sites embed plugins as `<div class="api-plugin" data-function-code="…">`. Each plugin runs at

```text
GET https://function.touringcarselect.be/v1/Functions/{function_code}/run/data/culture/nl-BE[/{query}]
Templates: 1
Filter-{function_code}: {"FuelTypeIds":["3"],"BrandIds":["78"],"PriceTo":"35001"}
```

- `query` sits in the path as `PageIndex=2&ItemsPerPage=100` (stock) or `vehicleid=1664726`
  (details).
- The stock plugin (`ab86ecba-…`) returns `Body.Data.Vehicles` with the dealer's address on
  every car. The details plugin (`3eec878b-…`) returns `Body.Data.Vehicle` with the full option
  list. The search plugin (`ff475b0f-…`), rendered as HTML, gives the brand ids.
- Range filters are strict (`>` / `<`), so the bounds are widened by one and re-checked locally.
- No key or cookie is needed (checked 28 Dec 2026).

## Politeness and safety

- One request at a time, at least 1 s apart.
- Answers are cached in memory and on disk for 15 minutes, so a new MCP session does not read
  the stock again. When the API fails (network error, 403/429, 5xx), a cached copy up to a day
  old is served instead. Error answers such as "Vehicle Not Found!" are never cached. Files
  older than a day are removed at start-up. The disk cache holds JSON and is only read back with
  a JSON parser.
- `robots.txt` of carselect.touring.be disallows `PageIndex=` on the *site*; this server never
  requests site pages with it. The API host has no `robots.txt`.
- Downloaded content is untrusted. It is only parsed as JSON; HTML in dealer text is reduced to
  plain text and never rendered.

## What is fragile

- **Function codes** come from the public pages and may change when the site is rebuilt. The
  weekly canary catches that.
- **Distance** is computed locally between postcode centroids. The site's own postal-code filter
  is not used: on 28 Dec 2026 it returned SOCO cars more than 100 km away and missed 24 cars
  within 50 km of a test postcode.
- **Dealer addresses** are typed in by the dealer. Some have postcode and town swapped
  (`"Brussel"` / `"1000"`); the 4-digit value is taken from either field, else the town name is
  looked up.
- **The stock list's `Options`** belong to other cars (only 2% matched the car's id on
  28 Dec 2026). They are ignored; equipment comes from `get_car`.
- **Equipment is dealer-entered.** A flag is `true` when an option, the title or the dealer's
  remarks mention it, `false` only when every mention is negated ("geen trekhaak", "sans pompe à
  chaleur"), and `null` when nothing mentions it: "not listed", not "not present". Each piece of
  evidence has its `source` (`option`, `title`, `remarks`) and a text snippet. Remarks are often
  dealer boilerplate in two languages, so read the evidence.

- **Battery data.** `BatteryCapacity` is empty for about three quarters of the electric cars.
  `battery_kwh` then comes from the title ("BEV 58kWh") or from a remarks line about the battery
  ("Batterijcapaciteit: 61 kWh"); consumption such as "kWh/100 km" and values outside 10–250 kWh
  are ignored. `battery_kwh_source` says which (`api`, `title`, `remarks`). The state of health
  is only taken from a remarks line with a percentage near "SOH", "State of Health",
  "batterijgezondheid" or "état de santé" (50–100%); boilerplate such as "State of
  Health-batterijrapport bij EV/PHEV" gives nothing. A battery warranty date ("GARANTIE OP
  BATTERIJ TOT 07/11/2030") is returned as `warranty_until` with the text.
  For about half of the cheaper electric cars the capacity stays `null` (28 Dec 2026: 160 of
  304 at most € 35,000), because the title gives it in another form ("120Ah", "Enyaq iV 60",
  "Long Range") or not at all. The server never guesses it from the model; look the model and
  year up in a specs source such as [ev-database.org](https://ev-database.org).

- **Reservations.** Every car in the stock had `SalesStatus` 2 ("Te Koop") on 28 Dec 2026 and
  the site has no reservation plugin. Reserved and sold cars disappear from the stock, so
  `reserved: false` only means "listed as for sale". `get_car` returns `sales_status_code` and an
  `availability_note`; a car that is gone is reported as "not found: probably sold or reserved".
  Call the dealer before you go.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow: test first (BDD scenarios in
`tests/features`, unit tests next to them), 100% line and branch coverage enforced, Conventional
Commits, and the release process. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

```bash
uv run pytest                          # unit + BDD tests on saved fixtures, 100% coverage gate
uv run python scripts/smoke_stdio.py   # live test over stdio (hits the API)
uv run python scripts/canary.py        # live structure check, independent of the stock
```

GitHub Actions runs the tests on every push and pull request. Every Monday it also runs the
canary: it checks that the list and details pages still carry the three function codes, that the
stock and details plugins still answer with the fields the parser reads, and that the search
plugin still lists the brands. On failure it opens an issue "Live canary failed" (or comments on
the open one).

## Licence and data

Code: MIT. Postcode coordinates: © [GeoNames](https://www.geonames.org/), CC BY 4.0. Car data
belongs to Touring CarSelect and its dealers. This project is not affiliated with Touring or
Carflow Manager.
