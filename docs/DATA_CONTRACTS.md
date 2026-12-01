# Data contracts (v3, quebecciv)

The pipeline (Python) and the browser (`web/js`) agree on the files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map km**: Albers equal-area for Quebec, origin top-left, y **down** (see
`pipeline/core/geo.py`). Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top,
odd-r layout, see `pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a
stand-in for "unknown".

This repository is the Quebec port of usaciv. The file and field names kept their usaciv spelling so the browser code
could stay the same; read them as follows.

| usaciv term | quebecciv meaning |
|---|---|
| state (`owner >= 0`, `states.json`) | administrative region (17), ordered by official number; `abbr` is that number ("06" = Montréal), `fips` is the 4-digit economic-region code (ERUID) |
| county (`county`, `counties.json`) | MRC or equivalent territory (census division, 98), id = 4-digit CDUID ("2466") |
| CBSA, metro / micro | census metropolitan area (RMR, `metro: true`) / census agglomeration (AR, `metro: false`), id = 5-digit CMA/CA code ("24462") |
| nation (`nation.json`) | the nation of Quebec |
| Albers of the lower 48 | Albers equal-area for Quebec (parallels 46 and 60 N, origin 44 N, 68.5 W), parameters in the `_world` interim |
| dollars (`usd` format) | Canadian dollars; `usd` stays the format id, the values are CAD |

Hex radius is 10 km. All text meant for readers (names, rules, notes, descriptions, source titles) is Québec French; keys,
ids and this document are English. A city's figures cover the Quebec part only for Ottawa–Gatineau, Campbellton and
Hawkesbury. The sources are listed in `docs/SOURCE_MAPPING.md`.

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanach cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (`yields.py`,
  `growth.py`, `locator.py`) are fine.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs), `owner`, `county`,
  `county_samples` (7 MRC indices per land cell, `[]` for other cells; sample 0 = centre), `states` (ERUID list, same order
  as world.json states), `counties` (CDUID list), `water`, `cover`, `pct` (same as world.json). Builders that need to
  know whether a cell is land must use `owner[cell] >= 0`.
* Python is **standard library only**. Downloads go through `Source.download()` (or `Source.download_prefix()`), which
  cache them and record provenance in `data/raw/<id>/manifest.json`; `Source.discard(rel_path)` forgets a cached file that
  turned out to be bad. All three wrap `core.fetch`. A source that builds its raw file itself (the census cells fetched
  one by one through the Statistics Canada Web Data Service) records it with `fetch._download_with`.
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks, so a new builder never
  edits `pipeline/check.py`. Rules: read only `web_dir` (tests point it at a tiny synthetic dataset); report a **missing
  output as a NOTE** (never WARN/FAIL: the unit tests run every discovered check against a dataset without your files);
  a check that raises is reported as a FAIL. Validate your file's shape against this document (keys, types, null rules,
  cell ranges against world.json) and add a short data-quality summary as PASS/NOTE lines.
* `store.replace_file` retries `os.replace` (Windows can refuse while the file is being served).

## world.json

```jsonc
{
  "version": 2,
  "grid": {"radius": 10.0, "cols": 118, "rows": 160},
  "width": 2010.0, "height": 2384.1, "margin": 200.0,
  "owner":  [int],   // -1 water, -2 land outside Quebec (Ontario, the Maritimes, Labrador, Nunavut, the US; shown in the fog), >=0 index into states
  "county": [int],   // index into counties, -1 if none. Every MRC owns at least one hex: one too small to win a hex by the
                     // vote of the 7 sample points (the Îles-de-la-Madeleine, 2401) takes the hex under most of its islands,
                     // which becomes land of its region with all 7 samples in that MRC
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the ETOPO1 samples below sea level (<= 0)
  "elev_max": [int], // metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast, 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks. 0 for water
  "cover":  [int],   // land-cover id (see tables.cover). 0 = no land-cover samples (water, land outside Quebec)
  "pct": {           // share of the hex's land samples, 0..100 ints (Quebec cells; 0 elsewhere); pasture is null on land: no such class
    "forest": [int], "crop": [int], "pasture": [int|null], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int]
  },
  "tables": {
    "water":  [{"id": 0, "name": "Terre", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Plat", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "Forêt feuillue", "color": "#4f7a35", "rule": "..."}, ...]
  },
  "states":   [{"fips": "2415", "abbr": "01", "name": "Bas-Saint-Laurent"}],
  "counties": [{"geoid": "2401", "name": "Communauté maritime des Îles-de-la-Madeleine"}],
  "rivers":   [{"name": "Churchill", "rank": 6, "pts": [x0, y0, x1, y1, ...]}]   // clipped to the map; no lake centerlines
}
```

Cover ids (fixed): 0 none · 1 forest_deciduous · 2 forest_evergreen · 3 forest_mixed · 4 scrub · 5 grassland · 6 pasture ·
7 cropland · 8 wetland · 9 urban · 10 barren · 11 ice. Dominant cover per hex = the largest group among its land samples
(about 268 per hex, from the 1 km NRCan 2020 land cover). A hex is **urban** if the developed class is at least 30 % of
its land samples. Pasture is not a class of the NRCan map (it is counted with cropland): cover 6 is rare and `pct.pasture`
is null. Mapping of the 19 NRCan classes to the cover ids is in `pipeline/build/world.py`.

## cities.json

A list sorted by population, descending (32 cities: 7 RMR and 25 AR):

```jsonc
{
  "id": "24462",                  // 5-digit CMA/CA code
  "name": "Montréal", "full": "Montréal (RMR)",
  "states": ["06", "16", "15", "14", "13"],   // region numbers the city touches
  "metro": true, "capital": false,            // capital: true only for Québec (the national capital)
  "x": 625.8, "y": 2117.7,        // position of the largest population centre inside the CMA/CA (map km)
  "cell": 16674,                  // land cell (owner >= 0), unique per city where possible; banners anchor here
  "population": 4597837,          // latest July 1st estimate (2025), 2021 boundaries
  "employed": 2117370,            // Census 2021, employed residents
  "yields": {"food": 9955, "production": 325600, "gold": 3.1e11, "science": 284415, "culture": 32115},  // any may be null
  "jobs": {"agriculture": 9955, "mining": 3745, "...": null},   // 20 census sectors by key, null where withheld
  "median_income": 76000,         // Census median total income of households in 2020 (table 98-10-0061); null for a state
  "home_value": 611446,           // average standardized assessment of a single-dwelling residence (see counties.json); null for a state
  "median_rent": 880, "rent_burden": 0.1389,   // median monthly shelter cost of renter households (98-10-0253) and rent × 12 ÷ median_income; both null for Ottawa–Gatineau, Campbellton, Hawkesbury and the states
  "earnings": {                   // personal income tax returns of the residents, tax year 2024 (CRA SIPR table 4); null if the CRA has no such area
    "year": 2024,
    "returns": 3540690,           // returns filed (counts rounded to 10 by the CRA)
    "earners": 2471700,           // returns with employment income
    "average_employment": 60233,  // employment income ÷ earners, CAD: a mean, not a median, and it includes part-year and part-time workers
    "average_total": 65310,       // total income ÷ returns, CAD (also a mean, over every return)
    "mix": {"employment": 0.64, "pension": 0.18, "investment": 0.07, "self_employment": 0.03, "benefits": 0.04, "other": 0.03}
                                  // each source's dollars ÷ total income, 0..1; the six need not add up to exactly 1 (rounding, and
                                  // deductions netted out of pension income); null for a source the CRA withholds
  },
  "unemployment": 0.0836,
  "gdp": 3.1e11, "gdp_year": 2024,      // ISQ regional GDP, current CAD; null for census agglomerations (no GDP published)
  "gdp_by_industry": {"manufacturing": 3.6e10, "finance_real_estate": 6.1e10, "...": null},   // 18 keys; null where withheld
  "gdp_undisclosed": null,              // total minus the published industries when some stay null, else null
  "gdp_estimated": null,                // always null (kept for the browser)
  "growth": 0.0618, "growth_years": [2021, 2025],
  "counties": ["2455", "2456", "..."],  // member MRC (CDUID) of the CMA/CA, sorted
  "footprint": [16674, "..."],          // land cells of the city, sorted
  "pop_series": {"2011": 4001097, "...": null, "2025": 4597837},   // July 1st estimates, or null
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": 2, "growth": 8,
            "food": 1, "production": 1, "gold": 1, "science": 1, "culture": 1},     // 1 = top; null if value null
  "peers": ["24421", "24505", "..."]    // ids of the 5 cities closest in population
}
```

* **`footprint`**: a land cell belongs to a city when at least 4 of its 7 MRC-sample points fall inside the CMA/CA
  outline (Statistics Canada boundary file). The city's own `cell` is always included, so `footprint` is never empty.
* **`yields`**: `food`, `production`, `science`, `culture` count employed residents by industry (Census 2021, table
  98-10-0594-01, randomly rounded to a multiple of 5); `gold` is the GDP. See `nation.json` `yields` for the industry
  groups. A yield is `null` when a sector it needs is withheld for the area.
* **`ranks`** and **`peers`**: as in usaciv (rank among all cities, 1 = highest, permutation of 1..N, ties by population).
* **`earnings`**: from the Canada Revenue Agency's "Statistiques sur l'impôt des particuliers par région" (CMA/CA level,
  table 4: returns and dollars per source of income), joined on the 5-digit city id (province code + CRA area code). It is
  the income of the tax filers living in the area: not the household median of the Census, which is `median_income`.
  `average_employment` is the mean over the returns that report employment income; small areas are noisy (Campbellton's
  Quebec part has 2,330 returns). The browser ranks cities on it but leaves out those with fewer than 5,000 returns.
  `nation.nation.earnings` has the same shape for the whole province (all 7.1 M returns, not only the 32 cities).

**Growth** (cities, states and `nation.nation`): `growth = population(latest) / population(2021) - 1`, a fraction, over
`growth_years = [2021, latest]`, both numbers from the same Statistics Canada estimate series on the 2021 boundaries (no
border change in between). `growth` is **null** when |growth| > 25 % (a sanity cap). `check` fails if a region or the
nation has none while `growth_years` is set, or if rows disagree on `growth_years`. See `pipeline/build/growth.py`.

## states.json

A list in the same order as world.json `states` (17 regions), each with the same economic fields as a city
(`population`, `employed`, `yields`, `jobs`, `unemployment`, `gdp`, `gdp_by_industry`, `growth`, ...; the medians are
null) plus `fips`, `abbr`, `name`, `ranks: {yieldKey: 1..17}` and `label: {x, y, angle, size}` (a suggested anchor for the
big region name: `angle` in degrees clockwise, `size` a font height in map km). A region's census yields are the sums of
its MRC; a sector withheld by any MRC makes the region's value null.

Also, per region:

```jsonc
"land": {"forest": 0.867, "crop": 0.11, "pasture": null, "grass": 0.006, "shrub": 0.008, "wetland": 0.001,
         "developed": 0.007},   // 0..1 fractions: the mean of world.json pct over the region's cells that have land-cover samples
"energy": {"unit": "MW", "total": 12345, "by_type": {"hydro": 12000, "wind": 345},   // installed MW of the mapped power sites
           "sites": {"hydro": 5, "wind": 2}, "note": "..."}   // (resources.json items of every MW type; a region with
                                                              //  none gets zeros); null if resources.json is not built
```

## nation.json

```jsonc
{
  "vintage": "Recensement de 2021 (semaine de référence de mai 2021); Estimations au 1er juillet 2025, limites de 2021",
  "year": 2021,
  "gdp_vintage": "PIB régional, 2024 (estimation)",
  "nation": { /* same economic shape as a city: the nation of Quebec */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Nourriture", "color": "#7fbf3f",
              "unit": "workers", "industries": ["agriculture"], "description": "..."}],
  "industries": {"agriculture": "Agriculture, foresterie, pêche et chasse"},       // 20 job keys
  "gdp_industries": {"agriculture": "Agriculture, foresterie, pêche et chasse"}    // 18 GDP keys
}
```

## lenses.json

Produced by `pipeline/build/lenses.py`. Seventeen lenses; each census lens is a number per MRC (Census 2021, ten tables
for the 98 MRC), spread over the hexes with the MRC's population (see the module docstring).

```jsonc
{
  "vintage": "Recensement de 2021",
  "groups": [{"id": "people", "name": "Population"}, {"id": "language", "name": "Langue"}, {"id": "prosperity", "name": "Prospérité"},
             {"id": "knowledge", "name": "Savoir"}, {"id": "life", "name": "Vie quotidienne"}, {"id": "faith", "name": "Religion"},
             {"id": "land", "name": "Territoire"}],
  "lenses": [{
    "id": "median_age", "group": "people", "name": "Âge médian", "icon": "l-age", "emoji": "🎂",
    "unit": "années", "format": "int|usd|pct|float|minutes|years|category",   // pct values are 0..1 fractions
    "scale": "log|linear", "domain": [29, 55],   // 2nd-98th percentile of the hex values, computed at build time
    "sparse": true,          // optional: many hexes are null on purpose (`check` notes it instead of warning); only `cellular` today
    "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "statcan_census_cd", "description": "...",
    "values": [number|null],       // per cell; null off land (and where no MRC value exists)
    "note": "..."                  // optional: a short caveat the legend always shows
  }]
}
```

Lens ids: `density` (source `statcan_population`), `median_age`, `immigrants`, `visible_minority`, `indigenous`, `french`,
`english`, `bilingual`, `income`, `lowincome`, `bachelors`, `homeownership`, `catholic`, `no_religion` (all
`statcan_census_cd`), and `forest`, `farmland` (crop only), `developed` (`nrcan_landcover`). Every MRC owns a hex, the
Îles-de-la-Madeleine (2401) included (see `county` under world.json): its people are on that one hex, so its density is
people ÷ the whole hex, lower than the real density of the islands.

**Categorical lenses** (`"format": "category"`; `faith_tradition` is the one for Quebec): each value is an integer index into `categories` (or null); `"categories": [{"id", "name", "color",
"description"?}]` (≥ 2), `ramp` = the categories' colours in the same order, `"scale": "linear"`, `"domain": [0, n - 1]`.

## resources.json

```jsonc
{
  "types": [{"id": "wind", "name": "Parcs éoliens", "category": "energy|mineral|agri",
             "emoji": "🌬️", "icon": "r-wind", "color": "#9fd8cb",
             "unit": "MW|mines", "description": "...", "source": "nrcan_wind"}],
  "items": [{"type": "wind", "name": "Rivière-du-Moulin", "x": 1234.5, "y": 2345.6, "cell": 4321,
             "value": 350.0, "detail": "175 éoliennes de 2 MW · mis en service 2014/2015",
             "state": "03", "cbsa": null}],
  "summary": {
    "note": "...",
    "national": {"wind": {"count": 20, "value": 3355, "unit": "MW"}, "nickel": {"count": 2, "value": null, "unit": "mines"}},
    "states":   {"03": {"wind": {"count": 3, "value": 850, "unit": "MW"}}}      // only types present
  }
}
```

Types today: `hydro` (Hydro-Québec stations of at least 100 MW, `value` = the installed MW of the station, or of the
stations that share one dam, which are one item with their MW added; placed at the main dam of the Répertoire des barrages,
so the position can be a few km from the powerhouse; a station with no registered dam is left out), `wind` (farms of at
least 100 MW, `value` = the whole farm's MW) and seven mine types (`lithium`, `niobium`,
`nickel`, `titanium`, `graphite`, `gold`, `iron`; `value: null`, the size is not published). `state` is the region
number of the hex; `cbsa` is the id of the cities.json city whose member MRC contain the MRC at the hex's centre, or
null. `summary.national` has every type in `types`; `value` is the sum of the items' values, or `null` for a type whose
items have no value.

## counties.json

One row per MRC on the map (98, world.json `counties` order), **column-oriented**:

```jsonc
{
  "vintage": "Estimations au 1er juillet 2025, limites de 2021; Recensement de 2021",
  "fields": [{"key": "population", "label": "Population", "format": "int", "unit": "personnes", "higher_is": "neutral",
              "source": "statcan_population", "description": "..."}],   // one entry per column, in column order
  "columns": ["geoid", "name", "state", "population", "land_km2", "density", "growth", "employed", "unemployment",
              "median_age", "income", "lowincome", "bachelors", "immigrants", "french", "homeownership",
              "home_value", "faith", "faith_tradition", "cellular", "forest", "crop", "pasture", "developed", "cbsa", "cell"],
  "rows": [["2401", "Communauté maritime des Îles-de-la-Madeleine", "11", 12883, 187.3, 68.8, 0.0131, 5900, 0.1214, 54.4, 75500.0, ...]]
}
```

`rows[i][j]` is column `columns[j]` of MRC i. `format` is one of the lens formats plus `text` (geoid, name, state, cbsa)
and `km2`; `pct` values are 0..1 fractions, except `growth` which is a signed fraction (−0.25..0.25). The census columns
use the same formulas as the matching lenses (`pipeline/build/lenses.py` `COUNTY_LENSES`). `state` is the region
number. Land shares are the mean of the hex shares over the MRC's sample points, `null` for `pasture`. `cbsa` is the cities.json id of the city that covers most of the MRC's hexes, or `null`. `cell`
is a representative land cell (the one nearest the centre of the MRC's largest piece; for the Îles-de-la-Madeleine, their one hex).

`faith` is residents per 100 who report a religion (Census 2021 table 98-10-0354: 100 minus those with none), and `faith_tradition`
the id of the most reported tradition (`catholic`, `protestant` = other Christians, `orthodox`, `muslim`, `jewish`, `other`, `none`;
the names and colours are the categories of the `faith_tradition` lens): a plurality, and a declared religion is not a practised one. The
census withholds the small groups of a small MRC; a withheld cell counts as 0 for the ranking only. `cellular` is the share of the
MRC's municipal territory where a cellular device can be used (area, from the MSP's 9-1-1 layers, sampled on 19 points per hex);
unorganized territories and water are unknown, not uncovered.

`home_value` (dollars) is the **average standardized assessment of a single-dwelling residence**, condominiums included, from
the municipal assessment rolls (MAMH financial profile, data of 2025; `mamh_profil_financier`): an assessed average that lags the
market, not a median sale price. An MRC's own value comes from the ministry's MRC file; the 13 territories that are one
municipality or an agglomeration without an MRC are the mean of their municipalities weighted by population. A **city's**
`home_value` (cities.json) is the mean of the MRC values over the city's footprint, each MRC weighted by its population times
the share of its hexes inside the footprint: an estimate, since a city rarely follows MRC borders. `nation.nation.home_value`
is the ministry's value for the province. A city's `median_income` is its own Census median household income (the Quebec part
for Ottawa–Gatineau, Campbellton and Hawkesbury); the nation's is Quebec's. The lens `home` (lenses.json, group `prosperity`)
spreads the MRC values over their hexes like the census lenses.

## Optional map-layer files

Every file below is **optional**: the app and `check` work without it, and each owning builder validates its own file with
a `check(web_dir)`. Shared rules:

* Top level always has `"version": 1`, `"vintage"` (a human string, or `{part: string}`), and `"sources": [source ids]`
  (sources.json ids, so the Almanach can cite them).
* `cell` = a world.json cell index; a site's `cell` is a land cell (`owner >= 0`). `x`, `y` = map km. `county` = 4-digit
  CDUID from world.json `counties` (or null), `cbsa` = a cities.json `id` (or null), `state` = region number.
* Money is **Canadian dollars** unless the key says otherwise; shares are 0..1 fractions; `null` = unknown, never `0`.
  A value that is a **lower bound** (suppressed parts left out) says so (`lower_bound: true` or a `suppressed` count).
* Rules that pick things (districts, wonders) are published inside the file as text (`rule` / `rules`) so the UI and the
  Almanach can quote them.
* **Loading** (browser): `infrastructure` and `wonders` load eagerly right after the first frame (keep each
  **under ~300 kB**); `citizens`, `districts`, `disasters` load on demand with `app.loadData(name)`.
* **Not produced for Quebec** (no open data, or not wired yet): `trade.json`, `military.json`.
  The browser never requests `military` or `trade` (they are not in `EAGER_DATA` in `main.js`; to bring one back, add it
  there and to `ext/layers/index.js`).
  Their usaciv shapes are in the usaciv repository.

### citizens.json (lazy)

Who lives in each city (Census 2021), as rows of categories that the City View draws as figures, built by
`pipeline/build/citizens.py` from `statcan_citizens` (tables 98-10-0020, 0300, 0302, 0309, 0455, 0457, 0594).

```jsonc
{
  "version": 1, "vintage": "Recensement de 2021", "year": 2021, "sources": ["statcan_citizens"],
  "rows":   {"workforce": "personnes en emploi", "age": "résidents", "commute": "personnes en emploi",
             "education": "adultes de 25 ans et plus", "nativity": "résidents", "birthplace": "résidents"},
  "groups": {"workforce": [{"key": "executive", "label": "Gestion", "noc": "0"}, ...],      // categories, in display order
             "age": [{"key": "child", "label": "Moins de 18 ans"}, ...], ...},
  "figures": {"workforce": 20, "age": 10, "commute": 10, "education": 10, "nativity": 10, "birthplace": 10},
  "rule": {"specialist_high": 1.5, "specialist_low": 0.67, "specialist_min_share": 0.01, "specialist_min_total": 1000,
           "reliable_max": 0.10, "text": "..."},
  "national": {"workforce": ROW, "age": ROW, ...},           // Quebec as a whole, same row shape as a city's
  "cities": {"24462": {"workforce": ROW | null, "age": ROW | null, "commute": ..., "education": ..., "nativity": ...,
                       "birthplace": ROW | null, "reliable": true,
                       "specialists": [{"row": "nativity", "key": "immigrant_early", "share": 0.1, "national": 0.07, "ratio": 1.7}]},
             "24468": {...}, "24330": null}                  // null: no row at all
}
// ROW = {"total": 3516000, "counts": {key: int}, "shares": {key: 0..1}, "figures": {key: int}, "reliable": true|false|null,
//        "ci": 0.0017 | null, + extras}
```

* Categories: `workforce` = `executive` (NOC 0), `engineer` (2), `scholar` (4 and 5), `healer` (3), `service` (6),
  `clerk` (1), `farmer` (8), `builder` (7), `maker` (9); `age` = `child` (under 18), `young` (18–34), `midlife` (35–64),
  `elder` (65+); `commute` = `drove_alone`, `carpool`, `transit`, `walk`, `other` (bicycle, motorcycle, rest), `home`;
  `education` = `less_than_hs`, `high_school`, `some_college` (apprenticeship, trades, CEGEP and university below the
  bachelor's), `bachelors`, `graduate`; `nativity` = `non_immigrant`, `immigrant_early` (before 2001), `immigrant_recent`
  (2001 to 2021), `non_permanent`; `birthplace` = `born_in_state` (Quebec), `other_state` (elsewhere in Canada),
  `foreign_born`. The keys are those of `web/js/render/art/people.js`; the labels are Quebec French.
* Only the seven RMR have `birthplace` (table 98-10-0302 has no agglomerations); the other cities have `null`.
* `figures` of a row add up to its N in `figures`. `reliable` is `ci <= rule.reliable_max` (`ci` = half the 95 % confidence
  interval of the row's total, as a share of it); `null` and `ci: null` for `age` (100 % data). A city's `reliable` is
  `false` as soon as one of its rows is `false`.
* **A row with any unknown (suppressed) category is `null`** for that city, never zero-filled. Today that is only
  Campbellton and Hawkesbury, the two smallest agglomerations.
* Extras: `age.median` (years), `education.bachelors_plus` (share of the adults 25+), `nativity.immigrants` (share of
  all residents), `commute.avg_minutes` (average duration, people with a usual place of work).
* `specialists` are the categories (never from `age`) whose share is at least `specialist_high` times Quebec's, or at most
  `specialist_low` times it, with at least `specialist_min_share` of the row and a row of at least
  `specialist_min_total` people; sorted by `ratio`, descending.
* The census counts people where they live, including the Quebec part only for Ottawa–Gatineau, Campbellton and
  Hawkesbury. `cities.json` `population` is an estimate and can differ from the census total of the `age` row (for
  Campbellton, 2 967 against 1 350).

### disasters.json (lazy)

Two halves for the Culture advisor's "Sinistres" section, built by `pipeline/build/disasters.py`:
`events` (civil security events of the ministère de la Sécurité publique, since June 2020, from `msp_securite_civile`) and
`costly` (disasters of the Canadian Disaster Database that touched Quebec and cost at least 50 M$, from `cdd`). The
halves have neutral names; the usaciv file had `fema` and `noaa`.

```jsonc
{
  "version": 1, "vintage": {"events": "Événements de sécurité civile, depuis juin 2020", "costly": "BDC, extrait jusqu'en 2022"},
  "sources": ["msp_securite_civile", "cdd"],
  "events": {
    "window": ["2020-01-22", "2026-11-26"], "as_of": "2026-11-26", "recent_days": 365, "rule": "...",
    "types": [{"id": "flood", "name": "Inondations et eaux"}, ...],           // 8 hazard groups, in display order
    "national": {"total": 1005, "by_type": {"flood": 141, ...}},               // distinct events
    "regions":  {"16": {"total": 157, "by_type": {"flood": 20, ...}}},         // keyed by region number
    "counties": {"columns": ["geoid", "total", "flood", ..., "other", "last_date"], "rows": [["2494", 57, 12, ..., "2026-09-17"]]},
    "recent": [{"id": "9d1cbc4c", "date": "2026-11-26", "state": "16", "type": "hazmat", "title": "Incendie - ...",
                "incident_type": "Matières dangereuses", "areas": 5, "statewide": false, "counties": ["2457"], "severity": "Mineure"}],
    "placed": 3985, "unplaced": 0                                              // rows put on the map / dropped
  },
  "costly": {
    "years": [1983, 2022], "unit": "dollars canadiens de l'année de l'événement, non ajustés", "threshold": 50000000,
    "final": false, "rule": "...",
    "national": {"events": 16, "cost": 6304340260,
                 "by_year": [{"year": 1983, "events": 1, "cost": 54000000}, ...],            // every year of `years`, zeros included
                 "costliest": [{"name": "Tempête hivernale – ... (1998)", "year": 1998, "cost": 4635720433, "deaths": 35,
                                "shared": true, "regions": ["16"]}]},
    "regions": {"16": {"count": {"Inondation": 2}, "cost": {"Inondation": 150000000}}}       // keyed by the CDD's event type
  }
}
```

* An **event** is one operational file (`dossier`) of the ministry; it has one row per affected municipality. It counts once in
  the total, once per hazard group, and once per region or MRC it touches, so regions and MRC do **not** add up to the total.
  A hazard the table `TYPES` of the builder does not list falls into `other`. Rows are placed on the hex at their point; a row
  with no point on Quebec land is dropped (`unplaced`). Only finished events are published; minor ones are included.
* `recent`: events reported in the last `recent_days` before `as_of`, newest first, at most 60. `state` is the region where most
  of its rows are, `type` the hazard group of most rows, `areas` the number of municipalities, `counties` the 4-digit MRC ids.
* `costly`: costs are the database's total estimate **in dollars of the year of the event, not adjusted**; an event with no
  published cost is not counted (the totals are minimums; the rule text says how many are left out). An event that also touched
  other provinces keeps its whole cost and has `shared: true`. A region's `count` and `cost` are those of the events whose point
  or polygon falls in it (an event whose point lies outside Quebec has no region), so they overlap between regions.
* The CDD extract ends in 2022 (`final: false`: the database is updated now and then); the ministry's file is current.
* A county lens `disasters` (events per MRC) is not produced yet: the advisor only offers it if `lenses.json` has it.

### districts.json (lazy)

Real industry specialisation (Census 2021, 20 NAICS sectors, employed residents) as strategy-game districts, built by
`pipeline/build/districts.py`.

```jsonc
{
  "version": 1, "vintage": "Recensement de 2021", "year": 2021, "sources": ["statcan_industry"],
  "rule": {"min_lq": 1.25, "min_jobs": 500, "min_share": 0.02, "specialty_lq": 3.0, "max_per_city": 5,
           "harbor_needs_water": true, "badge_lq": 4.0, "badge_share": 0.05, "text": "...", "county_note": "..."},
  "catalog": [{"id": "industrial_zone", "name": "Zone industrielle", "icon": "d-industrial-zone", "color": "#c2643a",
               "naics": ["31-33", "21"], "sub": {"31-33": "Fabrication", "21": "Extraction minière, ..."},
               "badge": {"id": "industrial", "label": "Ville d'usines", "labels": {"21": "Ville minière"}},
               "description": "...", "caveat": null}],
  "industries": {"31-33": {"title": "Fabrication", "us_emp": 100000, "qc_emp": 100000}},   // sectors; both counts are the nation's
  "national": {"emp": 4100450, "avg_pay": null},
  "cities": {"24462": null | {
      "emp": 2117370, "avg_pay": null, "counties": [20, 20],     // [sectors published, sectors]
      "top": [{"naics": "51", "emp": 66185, "lq": 1.43, "avg_pay": null, "oty_pct": null, "suppressed": 0, "lower_bound": false}],
      "districts": [{"id": "theater_square", "lq": 1.29, "emp": 98300, "share": 0.046, "avg_pay": null,
                     "sub": "71", "sub_lq": 1.1, "sub_emp": 30000, "sub_lower_bound": false, "via": "broad",
                     "strength": 22000, "suppressed": 0, "lower_bound": false}],
      "badge": {"id": "cultural", "label": "Ville culturelle", "district": "theater_square", "text": "...", "basis": "recensement"} | null}},
  "counties": {"2466": {"emp": 1000000, "districts": [["commercial_hub", 1.4, 30000]]}}   // MRC
}
```

Eight districts: `campus` (54, 61), `commercial_hub` (52), `industrial_zone` (31-33, 21), `harbor` (48-49, needs a hex on or
next to water or a mapped river), `theater_square` (51, 71), `entertainment_complex` (72), `government_plaza` (91),
`aqueduct` (22). There is no Aerodrome or Encampment district. `lq` is the area's share of jobs in the district's sectors
over the nation's share; `strength` is `emp - emp / lq` (jobs above the national norm); districts are ranked by
strength. A withheld sector is left out of the sum, so `lower_bound` is true; a district whose sectors are all withheld
is absent. The `badge` is the strongest district's, unless another is extreme (`lq` ≥ `badge_lq` and `share` ≥
`badge_share`); the label is the sector's own when its LQ is at least `specialty_lq`; Québec's government district is
labelled "Capitale nationale". `avg_pay` and `oty_pct` exist for the browser and are always null.

### infrastructure.json (eager)

```jsonc
{
  "version": 1,
  "vintage": {"roads": "RTSS du 2026-11-25", "rail": "...", "ports": "...", "airports": "..."},
  "sources": ["mtq_roads", "mtq_rail", "mtq_ports", "mtq_airports"],
  "rules": {"roads": "...", "rail": "...", "ports": "...", "airports": "..."},
  "road_classes": [{"id": "autoroute", "name": "Autoroute"}, {"id": "nationale", "name": "Route nationale"}],
  "rail_tiers": [{"id": "main", "name": "Voie principale"}, {"id": "secondary", "name": "Voie secondaire"}],
  "hubs": {"M": "Aéroport majeur", "N": "Autre aéroport"},
  "roads": [[10447, 10448, 1, "R-389"]],       // [cellA, cellB, class, route name|null], cellA < cellB, neighbours, both land
  "rail":  [[10448, 10565, 0]],                // [cellA, cellB, tier]
  "ports": [{"id": "4", "name": "Saint-Ignace-de-Loyola", "type": "Traverse", "designation": null,
             "x": 672.0, "y": 2061.4, "cell": 16204, "county": "2452", "cbsa": null, "state": "14"}],
  "airports": [{"id": "CYBC", "name": "Aéroport de Baie-Comeau", "hub": "M", "runways": 1, "runway_m": 1829,
                "customs": true, "owner": "Municipal", "x": 1050.3, "y": 1729.7, "cell": 13630, "county": "2496",
                "cbsa": "24406", "state": "09"}]
}
```

Lines are never shipped as polylines: each line is sampled every 4 km, mapped to hexes, and every step between two
neighbouring cells becomes a link (`pipeline/build/infrastructure.py`). A sample in a water or foreign hex that touches Quebec
land is moved onto the nearest of those land hexes (a coast road often sits in a hex that is mostly sea), and a link may cross
up to 3 non-land cells between two land cells (a bridge, a causeway); a longer stretch, or a line leaving the province, is
cut at the shore. A line that ends as a dead end within 20 km of another road, and within 2 hexes of one of its cells, is joined to it
(an interchange whose ramps are not drawn, a route ending on a highway), never to another segment of its own route. Roads: all open autoroutes (class 0) and
national routes (class 1) of the ministry's RTSS network (status A active, T transitional, R under works; F closed is left out); a national-route link that already carries an autoroute is
dropped. Rail: operating main tracks; tier 0 = essential or important sections and any passenger line. Ports: vocation
commercial, industrial, regional distribution or ferry (`type` is the ministry's vocation), or a federal `designation`
(port authority, public port, ...). Airports: the ministry's "airport" infrastructure type (`hub` "M" = major in its
cartographic classification). **There is no traffic data**: no `tons`, `enplanements`, `cargo_lbs`; the browser ranks
nothing by activity. A site's `cell` is the land cell at its point, or the nearest one within 2 rings.

### wonders.json (eager)

```jsonc
{
  "version": 1, "vintage": {"parks": "...", "heritage": "..."}, "sources": ["melccfp_parks", "mcc_heritage"],
  "rules": [{"id": "national_park", "kind": "natural", "year": null, "text": "..."},
            {"id": "landmark", "kind": "landmark", "curated": true, "text": "..."}],
  "national": {"parks": 39, "declared_sites": 14, "classified_buildings": 621},
  "wonders": [{"id": "parc-tursujuq", "name": "Parc national Tursujuq", "short": "Tursujuq", "kind": "natural",
               "rule": "national_park", "rank": 1,
               "metrics": {"area_km2": 26106.7, "created": 2013, "designation": "Parc national", "manager": "..."},
               "x": 643.6, "y": 904.0, "cell": 7117, "county": "2499", "cbsa": null, "state": "10",
               "cells": [6404, 6521],      // the park's land cells (null for a point site)
               "curated": false, "listed_as": "..."}]    // listed_as only on curated wonders
}
```

Four rules: `national_park` (the 15 largest national parks, by legal area), `park_unit` (the 5 largest park reserves, marine
park and Gatineau Park), `heritage_site` (the 14 declared heritage sites, by area; metrics `area_km2`, `declared`,
`municipality`, `region`, `url`) and `landmark` (12 hand-picked classified buildings, alphabetical; metrics `classified`,
`built`, `municipality`, `region`, `url`; `curated: true`). Kinds are `natural` (parks) and `landmark`; the browser also
knows `university` but no Quebec rule produces it. Ranks are 1..n within a rule. Each wonder's `rule` must exist in
`rules` and its `kind` must equal the rule's.

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, ports, airports and wonders; the fort, restricted-land and trade-route layers stay in the code but have no data for Quebec and no switch). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. `infrastructure`, `military`,
  `wonders`, `trade` are requested automatically right after the first frame (`military` and `trade` answer 404 for Quebec,
  which the app treats as "no data"); `citizens`, `districts`, `disasters` (and `counties`) only when something calls `loadData`. `app.loadCounties()` = `app.loadData("counties")`.

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 restricted ground / protected land hatching, **65 sites** (ports, airports,
  forts, wonders, plaques), **85 trade routes** (above resources, under state names).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail,military`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads, rail and forts" button; false if no toggle has that id (yet).

**URL.** Core keys: `lens`, `city` (CMA/CA id, e.g. `24462`), `state` (region), `at`, plus extension keys (`advisor`, `layers`, ...).
* `#state=` accepts a region number (`06`, `6`), an economic-region code or a region name; a link keeps the form it
  was opened with.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the **destination** right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Filled by `ext/cityView` from districts.json; absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `installations`, `ports`,
  `airports`, `wonders`, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "fort"|"range"|"port"|"airport"|"wonder"|"route", data}` (route items: `data.route` with `a`/`b`); the
  advisors rely on that shape for map-to-dashboard links, so keep it.

**Who reads which fields.** The advisors read every counties.json column, districts.json `cities` and `counties`,
infrastructure.json, wonders.json and resources.json; the City View reads districts.json, resources.json and
infrastructure.json `cbsa`. Update `web/js/ext/advisors` and `web/js/ext/cityView` when renaming a field in those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, $, min, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("part de la population"), not part of the number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).
