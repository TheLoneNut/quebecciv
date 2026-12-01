# Architecture

## The flow

```
publisher files ──fetch──▶ data/raw/<source>/ (+ manifest.json: url, sha256, bytes, date)
                 process ─▶ data/interim/<source>.json  {name, processed, vintage, data, files}
                 build ───▶ web/data/*.json             (what the browser loads)
                 check ───▶ PASS / NOTE / WARN / FAIL report (any FAIL exits 1)
```

- **Sources** (`pipeline/sources/*.py`) know nothing about hexes. A source is any `Source` subclass with
  `info = SourceInfo(...)`; the registry discovers it automatically. `fetch()` calls `self.download(url, rel_path)`;
  `process()` returns a dict (optionally `vintage` and `_files`, the raw files actually used, which the Almanach cites).
- **Builders** (`pipeline/build/*.py`) declare `REQUIRES` and `PRODUCES` and `build()`. Names starting with `_` are
  interims, names ending `.json` are `web/data` files, anything else is a source id. They run in dependency order and are
  skipped when their outputs are newer than their inputs and their own code (including sibling modules they import).
  A builder may define `check(web_dir)`; `pipeline check` runs it and prefixes each line with the module name.
- **`catalog`** (`RUN_LAST`) writes `sources.json` from the registry plus the download manifests: the Almanach's bibliography.
- **`check.py`** validates `web/data` against `docs/DATA_CONTRACTS.md` and prints a data-quality report (density
  conservation, lens null shares, cities on water, null yields, growth coverage, rivers, ...).

## Repository layout

```
pipeline/core/      fetch.py (cached downloads + manifest), source.py, geo.py (projections, Shape/ShapeIndex, GeoJSON helpers),
                    geotiff.py (stdlib GeoTIFF reader), xls.py (stdlib reader for the old binary .xls: OLE2 + BIFF8), hexgrid.py, store.py (atomic JSON IO, replace_file), paths.py
pipeline/sources/   one module per publisher (19 sources) + _wds.py (Statistics Canada WDS helpers) + _resource_util.py
pipeline/build/     world, cities, states, counties, lenses, districts, infrastructure, wonders, resources, catalog;
                    helpers without build(): yields, growth, locator
pipeline/check.py   the data gate
pipeline/__main__.py  CLI: list | fetch | process | build | check | all | serve | package
tests/              unittest, standard library only (160 tests, no network)
tools/browser_check.mjs   headless-Chrome driver (DevTools protocol, no dependencies)
web/                static site: index.html, css/, js/, data/ (generated, committed), dev/ (art gallery, trailer maker)
docs/               DATA_CONTRACTS.md, SOURCE_MAPPING.md
.agents/summary/    this knowledge base
```

## Geometry

- **Projection:** Albers equal-area for Quebec (standard parallels 46° and 60° N, origin 44° N, central meridian 68.5° W).
  The parameters live in the `_world` interim (`projection`) so every builder uses the same one. The land-cover source reads
  NRCan's EPSG:3978 (Lambert conformal conic) through `LambertConformal` in `geo.py`.
- **Map coordinates:** map km, origin top-left, y down. The map is 2010 × 2384 km including a 200 km margin around the nation.
- **Hex grid:** pointy-top, odd-r, index = `row * cols + col`; radius 10 km, 118 columns × 160 rows (18,880 cells, 5,721
  Quebec land). The hex math exists twice: `pipeline/core/hexgrid.py` and `web/js/hex.js`; change both together
  (`tests/test_hexgrid.py` compares them with a fixture from `tests/make_hex_fixture.py`).
- **Ownership:** `owner[cell]` is -1 water, -2 land outside Quebec (drawn in the fog), ≥0 index of the region. A hex belongs
  to the region holding the majority of its 7 sample points (centre + 6). `county_samples` keeps the 7 MRC indices per hex,
  and builders use them to spread MRC values over hexes (each MRC's population is counted once).
- **Samples vs polygons:** `Shape`/`ShapeIndex` do point-in-polygon with a ring-bounding-box grid and y-bucketed edges
  (this took world.py from 1,200 s to about 4 s; see `tests/test_shape.py`).

## The browser app

Plain ES modules and Canvas 2D. `web/js/main.js` is the app shell (state, input, draw loop; builds `window.__app`). Core
files are loaded first (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`); optional files
(`infrastructure`, `wonders` eagerly after the first frame; `districts`, `citizens`, `disasters`, `counties` on demand)
come through `app.loadData(name)` and a missing file (404) simply means "no data". `military` and `trade` are never
requested (no Quebec data); only `disasters` still 404s when the Culture advisor opens (`citizens.json` exists since the 2021 Census citizen rows).
Extensions (`web/js/ext/`: `cityView`, `advisors`, `layers`) use the app API documented in `docs/DATA_CONTRACTS.md`.
See [browser.md](browser.md).

## Provenance and honesty rules

- Every number traces to a source in the Almanach; downloads go through `Source.download()` so they are cached and recorded.
- `null` is unknown; `check` fails on a 0 that stands in for missing data where it can tell.
- Selection rules (wonders, districts) are published as text inside the JSON and quoted by the UI. Keep the text in sync with the code.
- A lens or layer that can mislead states its caveat (`lens.note`, a `rule`, or the description).
