# [quebecciv](https://thelonenut.github.io/quebecciv/): the nation of Quebec as a strategy game, built from real data

A visualizer (not a game) that draws the **real** nation of Quebec like a turn-based strategy map. It is a
translation, into Quebec data and into Québec French, of Andrej Karpathy's MIT-licensed
[usaciv](https://karpathy.ai/usaciv) (the United States version). The code is the same idea; the data, the geography
and every word the user sees are Quebec's.

Hex terrain comes from elevation and land-cover data. Cities have yield banners built from GDP and job counts.
Resources are real hydroelectric stations, wind farms and mines. Roads, railroads, ports, airports and wonders sit on the tiles. There are
lenses, a City View with districts, and a council of Advisors for slicing the data. Every number traces back to a
public source in the in-app **Almanach**.

It is a static site: plain ES modules and Canvas 2D, with no framework, no npm and no build step. The data is built
by a small Python pipeline that uses only the standard library, from public downloads that need no API keys.

**Language.** Everything the user sees is in Québec French. Code, identifiers, comments and the documentation in
this repository are in English.

## What's in it

- **The map.** The whole nation on 10 km hexes (5,721 land hexes): forest, farmland, tundra, wetland, relief,
  lakes and rivers, with the 17 administrative regions as "states" and the 98 MRC (census divisions) as "counties".
- **Yields.** The top bar and the city banners show Nourriture, Production, Or, Science and Culture. Or is regional
  GDP (Institut de la statistique du Québec). The others are job counts by industry from the 2021 Census.
- **Cities.** The 32 census metropolitan areas and agglomerations of Quebec (7 RMR + 25 AR), with their footprint
  of hexes, GDP, population history and rankings.
- **Tile improvements.** Autoroutes and national routes, main railways, ports and airports (Transports Québec).
  Turn them on and off from the **Carte** menu.
- **Wonders.** 46 wonders, each chosen by a published rule: the largest national parks, the other park units, the
  declared heritage sites and a hand-picked set of classified buildings.
- **Resources.** The 40 hydroelectric stations of 100 MW or more, the 20 wind farms of 100 MW or more and the 10 mines of the critical-minerals list.
- **Lenses.** Colour the map by population density, median age, immigrants, visible minorities, Indigenous identity,
  mother tongue (French, English), bilingualism, income, low income, degrees, homeownership, religion, forest,
  farmland and built-up land. The legend is a histogram you can brush, and it states the caveats.
- **City View.** Click a city for its districts (real industry specialisation by location quotient, with a
  city-type badge such as "Ville d'usines" or "Capitale nationale"), GDP by industry, workforce, resource sites and peers.
- **Advisors.** Docked dashboards for Énergie et ressources, Économie, Population, Prospérité et logement, Savoir,
  Territoire, Commerce and Culture, each linked both ways with the map. The **Explorateur** turns any column of
  regions, cities or MRC into a table and a scatter plot.
- **Sharing and navigation.** Every view has a link (the URL hash holds it); search with `/`; press `?` for help.

### What Quebec does not have (yet)

Some usaciv layers have no open data for Quebec, and are absent rather than faked:

- **Trade routes, military sites:** no open dataset.
- **Disasters:** civil security events since 2020 (ministère de la Sécurité publique) and the costly events of the Canadian Disaster Database, whose extract ends in 2022; costs are unadjusted and unknown for many events.
- **Citizens (the person icons of the City View):** from the 2021 Census tables by metropolitan area and agglomeration (`statcan_citizens`); the place of birth is only available for the seven metropolitan areas.
- **Ports and airports:** located and classified, but there is no tonnage or passenger count in open data, so
  nothing is ranked by activity.
- **Hydroelectric stations,** Quebec's largest resource: the 40 stations of 100 MW or more are placed at their main dam
  (capacity from Hydro-Québec's own table, positions from the dam repertoire), so a position can be some km from the
  powerhouse and Romaine-4 is not placed. There is no production (energy) figure, only installed capacity.
- **Earnings** (City View, Prosperity advisor, Explorer) come from the tax returns of the people living in each city
  (Canada Revenue Agency, tax year 2024): means over tax filers, not medians, and not the Census household median income.
  There is nothing for MRC or regions, and cities with fewer than 5,000 returns are not ranked.
- **Wonders:** no university rule (no per-institution open data) and no visitor counts.
- **Îles-de-la-Madeleine** get one hex for the whole archipelago (about 200 km² of islands in a 60 km chain), chosen as the hex under most of the islands. Its density therefore reads lower than the islands' own (people ÷ a whole hex), and its relief and land cover are those of one island hex.

`docs/SOURCE_MAPPING.md` records every decision and what was verified.

## Quick start

You need Python 3.11 or later. Nothing else needs installing.

```bash
python -m pipeline serve        # http://127.0.0.1:8765
```

(`uv run python -m pipeline serve` works too if you use [uv](https://docs.astral.sh/uv/).) The built data
(`web/data/`) is included, so that is all it takes to run it. `web/` is a self-contained static site that you can
upload to any static host.

To make a deploy package: `python -m pipeline package`.

To rebuild the data from the original publishers:

```bash
python -m pipeline all          # download (cached) → process → build web/data/*.json → check
```

The first full run downloads a few hundred MB into `data/raw/` (not included in the source). Later runs reuse the
cache. `python -m pipeline all --offline` never touches the network.

## How it works

```
pipeline/
  core/       shared plumbing: cached downloads with a provenance manifest (fetch.py), the Source base class,
              projections (geo.py), GeoTIFF reader (geotiff.py), old .xls reader (xls.py), hex grid (hexgrid.py), atomic JSON IO (store.py)
  sources/    one module per data source: fetch() raw files, process() → data/interim/<id>.json
  build/      builders that put the sources onto the hex map → web/data/*.json
  check.py    validates web/data against docs/DATA_CONTRACTS.md and prints a data-quality report
tests/        unittest suite (standard library only)
tools/        browser_check.mjs: drives headless Chrome through the DevTools protocol (no dependencies)
web/          the static site (js/, data/, dev/)
docs/         DATA_CONTRACTS.md (shape of every web/data file), SOURCE_MAPPING.md (usaciv → Quebec decisions)
.agents/summary/   architecture, sources, builders, browser, decisions and workflows notes for people and AI assistants
```

The flow is always **source → interim → builder → web/data**:

- **Sources** know nothing about hexes or the UI. Each one turns a publisher's files into tidy JSON. Any `Source`
  subclass with a `SourceInfo` is discovered automatically.
- **Builders** put that data onto the shared 10 km hex grid (an Albers equal-area projection centred on Quebec).
  They declare `REQUIRES` and `PRODUCES`, run in dependency order and are skipped when they are up to date. A
  builder may define `check(web_dir)` to add its own lines to the data-quality report.
- **`catalog`** writes `sources.json` from the source registry and the download manifests (URL, sha256, size and
  date of every file): the Almanach's bibliography.
- **`check`** is the gate: every line is PASS, NOTE, WARN or FAIL, and any FAIL exits 1.

### Commands

```bash
python -m pipeline list                        # sources and builders (in build order)
python -m pipeline fetch [source …]            # download raw files (cached; --force re-downloads)
python -m pipeline process [source …]          # raw → data/interim/<source>.json
python -m pipeline build [builder …]           # interim → web/data; up-to-date builders are skipped
python -m pipeline build cities --deps         # …also run the builders `cities` depends on
python -m pipeline check                       # validate web/data + data-quality report (exit 1 on FAIL)
python -m pipeline all [--offline]             # fetch + process + build + check
python -m pipeline serve [--port 8765]         # serve web/
python -m pipeline package                     # one zip to upload
python -m unittest discover -s tests           # tests
```

### Adding a data source

1. Create `pipeline/sources/<name>.py` with a `Source` subclass. Give it a `SourceInfo` (title, publisher,
   license, description, what it's used for; in French, as they are shown to the user), a `fetch()` that calls
   `self.download(url, filename)`, and a `process()` that returns a dict.
2. Use it from a builder: extend an existing one or add a module to `pipeline/build/` with `REQUIRES`, `PRODUCES`
   and `build()`. Document any new file shape in `docs/DATA_CONTRACTS.md`.
3. Run `fetch`, `process`, `build --deps <builder>` and `check` for the new names.

## Data sources

All are public and none needs an API key. The Almanach (open it from the top bar) lists the exact files, URLs,
checksums and caveats.

| Source | Publisher | Licence | Used for |
|---|---|---|---|
| Cartographic boundary files, 2021 Census | Statistics Canada | Open Government Licence – Canada | Regions, MRC, metropolitan areas |
| Population estimates (tables 17-10-0005, -0148, -0150, -0152) | Statistics Canada | OGL – Canada | Population, growth |
| Employed labour force by industry (98-10-0592, -0594) | Statistics Canada | OGL – Canada | Job yields, districts |
| 2021 Census profile of the 98 MRC (ten 98-10 tables) | Statistics Canada | OGL – Canada | Lenses, county columns |
| Regional GDP by industry | Institut de la statistique du Québec | CC BY 4.0 | Or yield, GDP by industry |
| Land Cover of Canada 2020 | Natural Resources Canada | OGL – Canada | Land cover |
| ETOPO1 | NOAA NCEI | Public domain | Relief, ocean depth |
| Natural Earth 1:50m | Natural Earth | Public domain | Neighbouring land, lakes, rivers |
| Road, rail, port and airport layers | Ministère des Transports et de la Mobilité durable | CC BY 4.0 | Infrastructure |
| Protected areas registry | MELCCFP | CC BY 4.0 | Park wonders |
| Répertoire du patrimoine culturel | Ministère de la Culture et des Communications | CC BY 4.0 | Heritage wonders |
| Canadian Wind Turbine Database; critical minerals | Natural Resources Canada | OGL – Canada | Resources |
| Hydroelectric stations table | Hydro-Québec | © Hydro-Québec, no open licence (used with attribution) | Resources: capacity |
| Répertoire des barrages | Centre d'expertise hydrique du Québec | none stated | Resources: station positions |
| Individual tax statistics by area (SIPR), table 4 | Canada Revenue Agency | OGL – Canada | Cities: average employment income and income mix |

### Reading the map honestly

- **Yields are names given to real figures.** Or is GDP. Nourriture, Production, Science and Culture are job counts
  by industry, counted where people live (2021 Census, randomly rounded to a multiple of 5).
- **Positions are schematic.** Each hex is about 260 km² and shows the place it covers. District plaques show what a
  city specialises in, not where in the city those jobs are.
- **Missing data stays missing:** it is `null`, never 0. Where a publisher suppresses a figure, the map says so.
- **Selections are rules, not opinions.** Wonders and districts are picked by rules published inside the data files
  and shown in the app.
- **Every lens states its caveat.**

### Credits and terms

The code is MIT-licensed (see [LICENSE](LICENSE)); the original copyright of Andrej Karpathy is kept. The licence
covers the code only, not the data, which keeps its publishers' terms (see the table above; attribution is required
for the CC BY sources, and the Almanach carries it).

The look is inspired by turn-based 4X strategy games, but every glyph, icon and texture here is original and drawn
in code. This project is not affiliated with or endorsed by any game publisher, nor by the author of usaciv.
