# Data models

The authoritative reference is `docs/DATA_CONTRACTS.md`. This file is a map of it. Change the contract first, then the builder, then the browser readers.

## Files in `web/data/`

| File | Builder | Shape | Main readers |
|---|---|---|---|
| `world.json` | `world` | Grid, ownership, water, relief, land cover, rivers, state/county tables | Everything |
| `cities.json` | `cities` | List of 32 cities sorted by population (descending) | City View, banners, advisors |
| `states.json` | `states` | 17 regions in the same order as `world.json` `states` | State panel, advisors |
| `counties.json` | `counties` | 98 MRC, column-oriented | Explorer, lens dock |
| `lenses.json` | `lenses` | 17 lenses with per-hex values, ramp and percentile domain | Lens dock |
| `districts.json` | `districts` | 8 districts, location-quotient rules published as text | City View |
| `infrastructure.json` | `infrastructure` | Roads and rail as hex links; ports; airports | Layers, Commerce advisor |
| `wonders.json` | `wonders` | Parks and heritage sites by rule | Layers, Culture advisor |
| `resources.json` | `resources` | Wind farms and critical-minerals mines | Energy advisor |
| `nation.json` | `cities` | Nation totals, yield definitions | Yield report |
| `sources.json` | `catalog` | Almanach bibliography | Pedia, all source citations |

Optional files with no Quebec data: `trade`, `military`. A 404 means "no data". The browser no longer requests them at all. `disasters.json` (built by `pipeline/build/disasters.py`) has `events` (ministry civil security events since 2020) and `costly` (CDD events of 50 M$ or more, unadjusted dollars); see `docs/DATA_CONTRACTS.md`. `citizens.json` (built by `pipeline/build/citizens.py` from `statcan_citizens`) has the Census 2021 rows per city: workforce, age, commute, education, nativity, and birthplace for the 7 RMR; see `docs/DATA_CONTRACTS.md`.

## Core identifiers

```mermaid
erDiagram
    CELL ||--o| STATE : "owner[cell] >= 0"
    STATE ||--|{ COUNTY : "contains"
    CELL }o--o{ COUNTY : "county_samples (7 per cell)"
    CITY }o--|{ COUNTY : "CMA/CA covers"
    CITY ||--o{ DISTRICT : "has"
    CELL {
        int index "row*cols+col"
    }
    STATE {
        string abbr "01..17"
    }
    COUNTY {
        string cduid "4 digits"
    }
    CITY {
        int id "5-digit CMA/CA"
    }
```

## Conventions that apply to every file

- Cell index is `row * cols + col`, pointy-top, odd-r. Coordinates are map km (Albers equal-area), y down.
- `owner[cell]`: -1 water, -2 land outside Quebec, 0 or more is the region index. Land test is `owner[cell] >= 0`.
- `null` is unknown. Never write 0 for missing data. `check` enforces this where it can.
- Currency is CAD. `pct` lens values are 0..1 fractions.
- Rates use `growth.rate` (25 % cap); `growth_years` must agree across rows.
- Selection rules (wonders, districts) are published as text inside the JSON.

## Interim files

`data/interim/<source>.json` has `{name, processed, vintage, data, files}`. Names starting with `_` (for example `_world`) are builder interims, including the shared projection parameters.
