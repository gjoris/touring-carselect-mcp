# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-28

First stable release.

### Added

- `search_cars`: brand, model, fuel, price, year, km and postcode + radius filters over the
  Touring CarSelect stock through the Carflow Manager function API. Fuel, brand, price, year and
  km are filtered by the API itself and re-checked locally; distance is computed locally.
- `get_car`: equipment by category, flags for heat pump, tow hitch and 360° camera with evidence,
  warranty with the quality-charter minimum, VIN, Car-Pass link and dealer contact.
- Equipment evidence from the dealer's remarks, and `false` flags on an explicit negation (#1).
- Battery capacity from the title or remarks with `battery_kwh_source`, state of health and
  battery warranty date from the remarks (#2).
- Duplicate listings collapsed into `also_listed_as` (#4).
- Disk cache with stale-if-error (#5).
- `list_dealers` tool (#6).
- Weekly live canary for the function codes and the API shape (#7).
- `sales_status_code` and an `availability_note` in `get_car` (#8).
- Contributing guide, changelog and a tag-driven release workflow (#9).

### Notes

- Battery capacity is not guessed from the model; the README describes the limit (#21).

### Fixed

- Dealers with postcode and town swapped get a distance again (#3).
- Duplicates are collapsed when only one listing has a VIN (#19).
