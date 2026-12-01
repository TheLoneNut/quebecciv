# Builders

Run order (from `python -m pipeline list`): world → cities → counties → districts → infrastructure → lenses → resources → states → wonders → catalog.

| Builder | Requires | Produces | What it does |
|---|---|---|---|
| `world` | statcan_boundaries, natural_earth, etopo, nrcan_landcover | `_world`, `world.json` | Grid, ownership (7 samples per hex), water classes, relief from ETOPO1, land cover (19 NRCan classes → 11 cover ids; `pct` shares; pasture null), rivers, tables with French names and rules |
| `cities` | _world, statcan_boundaries, statcan_population, isq_gdp, statcan_industry, cra_sipr, statcan_citizens, mamh_profil_financier | `cities.json`, `nation.json` | 32 cities; position = centroid of the largest population centre inside the CMA/CA; footprint = hexes with ≥4/7 samples inside the outline; yields from the census, Or from ISQ GDP; `earnings` from the CRA; ranks, peers, growth, `pop_series`; nation.json |
| `states` | same | `states.json` | 17 regions: census yields summed over MRC, ISQ GDP, ranks, label anchors, land shares |
| `counties` | + statcan_census_cd, mamh_profil_financier, cities.json | `counties.json` | 98 MRC, column-oriented: population, density, growth, employment, 7 census columns (same formulas as the lenses), `home_value` (MAMH), land shares, city, representative hex |
| `lenses` | _world, statcan_boundaries, statcan_population, statcan_census_cd, mamh_profil_financier | `lenses.json` | 18 lenses (the `home` lens is MAMH's average assessment, not a census topic). Each MRC value is spread over its hexes with the MRC's population (counted once); a hex mixing MRC shows the population-weighted mean (medians are approximations); an unsampled MRC goes to the hex of its centre (none today: every MRC has a hex) |
| `districts` | statcan_industry, _world, cities.json, world.json | `districts.json` | 8 districts from the 20 census sectors: location quotient vs Quebec, appearance rule, strength ranking, city-type badge, Port needs water (see the file's `rule` text) |
| `infrastructure` | _world, mtq_*, statcan_boundaries, cities.json | `infrastructure.json` | Lines sampled every 4 km and turned into links between neighbouring hexes (never polylines); ports and airports placed by `Locator` |
| `wonders` | _world, melccfp_parks, mcc_heritage, statcan_boundaries, cities.json | `wonders.json` | 4 rules: 15 largest national parks, 5 other park units, 14 declared heritage sites (by area), 12 hand-picked classified buildings |
| `resources` | _world, nrcan_wind, nrcan_mines, hydroquebec_stations, cehq_dams, ... | `resources.json` | Hydro stations ≥ 100 MW at their main dam, wind farms ≥ 100 MW (mean position of turbines) and critical-minerals mines (size unknown → value null) |
| `catalog` | none (runs last) | `sources.json` | Almanach bibliography from the registry and manifests |

Helpers (no `build()`): `yields.py` (the five yields, industry lines, ISQ GDP lines; Or = GDP), `growth.py` (`rate`, 25 % cap),
`locator.py` (`Locator`: lon/lat → x, y, land cell within 2 rings, MRC, city, region; `covered_cells(shapes)`).

## Rules and limits worth remembering

- **Yields:** Nourriture (agriculture), Production (manufacturing + construction + mining), Or (GDP, null for AR), Science (professional/scientific/technical + information), Culture (arts, entertainment and recreation).
  All but Or count employed *residents* (place of residence). See `yields.py` `YIELDS` and `nation.json` `yields`.
- **Cities:** `median_rent` and `rent_burden` are always null. `median_income` is the city's Census median household income (98-10-0061, via `statcan_citizens`); `home_value` is the MAMH average assessment of a single-dwelling residence, the mean of the MRC over the footprint weighted by population inside it (`footprint_mean` in `cities.py`; an estimate). The CRA tax data is a different measure and is **not** put in `median_income`. They have `earnings` instead (CRA, tax year 2024): `average_employment` (employment income ÷ returns with employment income), `average_total`, and `mix` (each source's share of total income). Means, not medians; the nation (all of Quebec) has the same object. The CRA publishes nothing for MRC or regions, so `states.json` and `counties.json` have no earnings. The browser ranks cities on `average_employment` only when they have 5,000 returns or more (Campbellton's and Hawkesbury's Quebec parts do not). `cities.py` has its own `check()` for the object.
- **Îles-de-la-Madeleine (MRC 2401):** too small to win a hex by the vote of the 7 sample points, so `world.py` gives it the hex under most of its islands (`island_cell`, `free_water_cell`; hex 15074): the water hex becomes land of region 11 with all 7 samples in the MRC. Its 12,883 people are on that hex, so its density is people ÷ the whole hex (49,6/km², the islands' own is 68,8) and its relief and cover are those of one island hex. The same rule applies to any MRC left without a hex. The Cap-aux-Meules port and the airport of the islands are placed on it.
- **Nord-du-Québec (2499)** is one MRC and covers a large part of the map: its value dominates the northern hexes of every census lens.
- **Region of a site** is the owner of its hex, which can differ from the real region of a building near a boundary.
- **Districts:** employment by place of residence, 20 sectors, no pay or growth (`avg_pay`, `oty_pct` null). "Campus" includes primary and secondary schools (sector 61); "Port" is all transport and warehousing (48-49).
- **Infrastructure:** no tonnage, no passengers; ports/airports are classified, not ranked by activity.
- **Wonders:** parks are ranked by legal area, not visits (no open data). No university rule.
- **Resources:** hydro stations of 100 MW or more (40 sites; capacity from `hydroquebec_stations`, position = the station's main dam in `cehq_dams`, via the hand-made `HYDRO_SITES` table: station name → dam number plus a name `hint`, so a renamed or renumbered dam is reported instead of silently moving a station). Stations on one dam are one item with their MW added (Robert-Bourassa + La Grande-2-A, Manic-5 + Manic-5-PA, Eastmain-1 + Bernard-Landry, Shawinigan-2 + 3). The dam can be some km from the powerhouse. Romaine-4 (245 MW) has no registered dam: reported by the builder, not placed. Installed capacity only, no energy produced. Sites under 100 MW are not mapped (the closest are Rapides-Farmer, 98 MW, and Chute-des-Chats, 92 MW).
- **Each builder has `check(web_dir)`** (missing output = NOTE) and tests with small synthetic data (`tests/test_<area>.py`).
