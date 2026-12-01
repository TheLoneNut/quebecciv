# Components

## Pipeline

| Component | Location | Responsibility |
|---|---|---|
| CLI | `pipeline/__main__.py` | Commands `list`, `fetch`, `process`, `build`, `check`, `all`, `serve`, `package`. Plans builders, decides staleness (outputs vs inputs and the builder's own code and relative-import siblings). |
| Fetch | `pipeline/core/fetch.py` | Cached downloads, retries on 5xx, no retry on 4xx, HTML guard, truncated-body detection, provenance `manifest.json`, `OfflineError`. |
| Source base | `pipeline/core/source.py` | `Source` and `SourceInfo`. `download()` and `download_prefix()` are the only way to get a file. |
| Geometry | `pipeline/core/geo.py` | `Albers`, `AlbersEllipsoid`, `LambertConformal`, `Shape`, `ShapeIndex`, KML and GeoJSON helpers. |
| GeoTIFF | `pipeline/core/geotiff.py` | Stdlib reader for NRCan land cover (`read_geotiff`, `Raster`, `UnsupportedTiff`). |
| Excel `.xls` | `pipeline/core/xls.py` | Stdlib reader for the old binary Excel format (OLE2 container, BIFF8 records, shared strings with CONTINUE): `read_xls(path, sheet)` → rows of str / float / None; `UnsupportedXls`. Used by `cehq_dams`. |
| Hex grid | `pipeline/core/hexgrid.py` | `HexGrid`; mirror of `web/js/hex.js`. |
| Store | `pipeline/core/store.py` | Atomic JSON writes, `replace_file` (Windows safe), interim load/save, `write_web` (rejects NaN). |
| Sources | `pipeline/sources/` | One module per publisher: StatCan (boundaries, population, industry, census CD), ISQ GDP, NRCan (landcover, wind, mines), MTQ (roads, rail, airports, ports), MELCCFP parks, MCC heritage, Hydro-Québec stations table, CEHQ dam repertoire, Natural Earth, ETOPO. `_wds.py` and `_resource_util.py` are helpers. |
| Builders | `pipeline/build/` | `world`, `cities`, `states`, `counties`, `lenses`, `districts`, `infrastructure`, `wonders`, `resources`, `catalog`. Details in [builders.md](builders.md). |
| Data gate | `pipeline/check.py` | `Report` plus checks for every `web/data` file; also runs each builder's `check(web_dir)`. |
| Packaging | `pipeline/package.py` | Builds `quebecciv.zip` (site plus source, without `web/dev`). |

## Browser

| Component | Location | Responsibility |
|---|---|---|
| App shell | `web/js/main.js` | State, input, draw loop, camera fly-to, lens and band handling, builds `window.__app`. |
| World prep | `web/js/world.js`, `terrain.js`, `hex.js`, `format.js` | Lens colouring, state labels, terrain tables, hex math, French number formats. |
| Map rendering | `web/js/render/map.js`, `overlays.js`, `banners.js`, `snapshot.js` | Static layers (cached by `id`, `visible()`, `sig()`), banners, highlights, off-screen snapshots. |
| Procedural art | `web/js/render/art/` | `terrain`, `water`, `city`, `sites`, `improvements`, `people`, `sprites`, `lod`. |
| Icons | `web/js/icons.js` | Code-drawn icon set. |
| UI panels | `web/js/ui/` | Lens dock, info/city/state panels, yield report, Almanach (`pedia.js`), tooltip, minimap, top bar. |
| App API | `web/js/app/` | Extension API (`api.js`), URL hash (`urlstate.js`), search, share, help. |
| City View | `web/js/ext/cityView/` | Docked per-city screen: citizens, districts, economy (with the CRA earnings block), workforce, resources, peers, map layer. |
| Advisors | `web/js/ext/advisors/` | Nine data views: energy, economy, people, prosperity (earnings by city and income mix, plus housing sections with no Quebec data), knowledge, land, commerce, culture, explorer (`views/military.js` exists but is not registered). `core/` has shared widgets. `web/js/earnings.js` holds the income-source labels and colours shared by the three earnings views. |
| Layers | `web/js/ext/layers/` | Roads, rail, ports, airports and wonder art placed from the JSON. |
| Dev tools | `web/dev/` | `art.html` gallery, `trailer.html` maker. |

## Interaction

```mermaid
sequenceDiagram
    participant Main as main.js
    participant Ext as ext/index.js
    participant API as window.__app
    participant View as advisors / cityView / layers
    Main->>API: build app API
    Main->>Ext: installExtensions(app)
    Ext->>View: install(app)
    View->>API: registerStaticLayer / registerMode / loadData
    API-->>Main: layers and modes join the draw loop
```
