# Decisions and gaps

## Decisions confirmed with the user

- **Scope:** the whole nation of Quebec (not the city), on 10 km hexes. "States" are the 17 administrative regions, "counties" the 98 MRC.
- **Language:** all user-visible output in Québec French; code, identifiers, comments and docs in English.
- **Data rules:** `null` = unknown, never 0; currency CAD; keep Karpathy's MIT copyright; StatCan Open Licence and CC BY sources are acceptable (credit via the Almanach); CC BY-NC data is not used.
- **Method:** vertical slice first (world → cities → states and counties → browser), then land cover, lenses, counties columns, infrastructure, wonders, resources, districts, then checks and docs. Weak-data layers last.
- **Honesty:** say what was and was not verified; flag a deviation before taking it.

## Differences from usaciv

| usaciv | quebecciv |
|---|---|
| 25 km hexes, lower 48 | 10 km hexes, nation of Quebec plus a 200 km margin |
| 3,100 counties, 50 states, ~380 CBSA | 98 MRC, 17 regions, 32 CMA/CA |
| ACS, BEA, BLS QCEW, NLCD, EIA, MSHA, FAA, USACE, NPS, IPEDS, ... | Statistics Canada, ISQ, NRCan, Transports Québec, MELCCFP, MCC (see data_sources.md) |
| Yields from ACS job counts; Gold = BEA GDP | Yields from Census 2021 employed residents; Or = ISQ regional GDP |
| 12 US-only builders (trade, military, disasters, citizens, ...) | Dropped or not ported (below) |

## Not produced, and why

| Layer | Reason | What would unblock it |
|---|---|---|
| `trade.json` (freight flows) | No Canadian equivalent of FAF5 by metro | An open origin-destination freight dataset |
| `military.json` | No open installation list or spending by region | An open dataset of DND sites |
| `disasters.json` | Canadian Disaster Database has no scriptable access found | A downloadable CSV with municipality or coordinates |
| `citizens.json` | Needs per RMR/AR: occupation, age groups, commuting, education, place of birth. The CMA-level 98-10 tables exist (e.g. 98-10-0384, 98-10-0302) but are not wired | Find the tables' coordinates through WDS metadata and add a source + builder |
| Port tonnage, airport passengers | Not in open data | Port-authority annual reports, Transport Canada statistics |
| University wonder rule | No per-institution open data | Open enrolment or research-funding data by institution |

## Known limits

- The Îles-de-la-Madeleine (MRC 2401) have one hex for the whole archipelago (hex 15074): their density (people ÷ a whole hex, 49,6/km²) reads lower than the islands' own (68,8), and their relief and cover are those of one island hex. Giving them more than one hex (the chain is about 60 km) would need a rule for splitting the MRC's samples.
- City `median_income`, `median_rent`, `home_value`, `rent_burden` are null. Cities do have CRA `earnings` (mean employment income, income mix): means of tax filers, not household medians, so they are not poured into `median_income`; none exists for MRC or regions.
- The Prosperity advisor's housing sections (home value, rent burden) are empty for Quebec; its earnings sections are the part with data.
- Median lenses (age, income) averaged over hexes that mix MRC are approximations; Nord-du-Québec is one huge MRC.
- Mines: only critical-minerals producers (10), size unknown; gold and iron mines that produce nothing critical are missing.
- Hydro: 40 stations of 100 MW or more are mapped at their main dam (the dam can be some km from the powerhouse); Romaine-4 has no dam in the repertoire and is not placed; no energy produced, only installed capacity. Hydro-Québec's page has no open licence (used with attribution, a decision of the project owner) and the dam repertoire states no licence and warns that it is not systematically validated.
- Census 2021 counts are randomly rounded to multiples of 5; the reference week (May 2021) was under pandemic restrictions; 2020 income includes pandemic benefits.
- The Culture advisor still contains usaciv sections (faith, amenities, disasters) that render nothing without their lenses/files.
- The browser's `fort`, `range` and `route` layers and the `university` wonder kind remain in the code with no Quebec data.
- `military` and `trade` are not requested by the browser, and the Armée advisor and the Militaire / Routes commerciales map switches were removed. The drawing code (forts, restricted land, trade arcs, `views/military.js`, `extendMilitary`) is dead code kept for when data exists. `citizens.json` and `disasters.json` still 404 when their views open.
- CI only deploys `web/` to GitHub Pages and GitLab Pages; nothing runs the tests or `pipeline check` automatically.

## Ideas

- Wire the CMA-level census tables: citizens, city incomes. Add the 2026 high-resolution land cover for the south.
- Sub-city detail (Montréal borough portraits, Québec city open data) for the City View.
- A time slider from the yearly population series already in `cities.json` (2011–2025) and ISQ GDP history.
