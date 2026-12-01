# Browser

Static site: `web/index.html` (lang `fr-CA`) loads `web/js/main.js`. Plain ES modules and Canvas 2D; no framework, no npm, no build step.
The page must be served over http(s): opened from `file://` it fails (the browser blocks ES modules and `fetch` of the JSON files).
Use `python -m pipeline serve` (port 8765) or any static host.

## Module map (`web/js`)

| Path | Role |
|---|---|
| `main.js` | App shell: state, input, draw loop, builds `window.__app`, installs the extensions |
| `camera.js`, `hex.js`, `world.js`, `terrain.js`, `color.js`, `format.js`, `icons.js` | Camera, hex math (mirror of `pipeline/core/hexgrid.py`), world prep + lens colouring, terrain classes, colours, number/money/percent formatting (French), the icon set |
| `render/`, `render/art/` | Map layers, banners, off-screen snapshots, and all procedural art (terrain, cities, water, icons, sites) |
| `ui/` | DOM panels: lens dock and legend, city/state panels, Almanach (`pedia.js`), tooltip, minimap |
| `app/` | App API (`api.js`), URL hash state (`urlstate.js`), search, share |
| `ext/cityView/` | City View: a docked screen for one city (citizens, districts, economy, jobs, resources, peers) |
| `ext/advisors/` | Nine advisors (`index.js` lists them: energy, economy, people, prosperity, knowledge, land, commerce, culture, explorer; `views/military.js` is unreferenced); `core/` (data model, fields, charts, tables, scatter) and `views/` |
| `ext/layers/` | Map-art layers: roads, rail, ports, airports, wonders (the fort, restricted-land and trade-route layers stay in the code but have no switch and their files are never requested); `model.js` turns the JSON into placed sites, `tips.js` writes the tooltips |

`docs/DATA_CONTRACTS.md` documents the extension API (`registerStaticLayer`, `registerOverlay`, `registerMode`, `addMapToggle`, `loadData`, `setHighlight`) and which fields the extensions read.

## French text

There is **no i18n layer**: French is written directly in the JS (about 1,400 strings were translated by hand) and in the pipeline's published text.
Conventions: decimal comma, narrow/non-breaking spaces before `%`, `$`, `G$`, `k`, `M` (see `format.js`: `fixed()`, compact "73,9 k" / "9,1 M" / "2 G", money "310 G$", percent "8,4 %").
Rows with no data are hidden in the info panel. An advisor whose file is missing shows "pas encore disponibles pour le Québec" (Commerce has no freight part: it never requests `trade`).
`METRO_MIN` is 50 k (BIG 100 k) in the yield/economy/knowledge/people/prosperity views, because Quebec has no 1 M+ metro except Montréal.

## What the browser expects of the data (traps)

- A missing optional file is a 404 and means "no data": never an error.
- `ports[].tons`, `airports[].enplanements`, resource mine `value` are null/absent: the commerce view lists counts and runway lengths instead of ranking by activity;
  the energy view counts mines, and lists hydro stations by installed MW (Quebec's 40 stations of 100 MW or more).
- Wonders use only kinds `natural` and `landmark` (`WONDER_KINDS` in `render/art/sites.js`); motifs per wonder id are in `ext/layers/model.js` `WONDER_MOTIF_BY_ID` (Quebec ids: `parc-*`, `patrimoine-*`, `immeuble-*`).
- Districts: `cityView/districts.js` hides pay when `avg_pay` is null; the city badge text comes from the file.
- Source ids used by the advisors must exist in `sources.json` (`isq_gdp`, `statcan_*`, `nrcan_*`, ...); the Almanach shows them by title.
- The hash accepts `#city=<CMA/CA id>&view=city`, `#advisor=<id>`, `#lens=<id>`, `#state=<region number>`, `#at=x,y,z`, `#layers=...`.

## Checking a page headlessly

`tools/browser_check.mjs <url> <outDir> @steps.json` drives Chrome through the DevTools protocol (Node 22+, no dependencies; Chrome path via `CHROME`).
Steps: `{"wait": ms}`, `{"eval": "expr"}` (awaited), `{"click": "css"}`, `{"shot": "name.png"}`, `{"text": "css"}`, `{"size": [w, h]}`. It prints every console error and
failed request (the 404s for optional files are expected). It has a 150 s watchdog. On Windows launch it with `Start-Process … -RedirectStandardOutput` and `WaitForExit`, and write the steps file as
UTF-8 **without BOM**. Syntax check all modules with `node --check` before a run.

## Visit statistics

`web/index.html` loads GoatCounter (`thelonenut.goatcounter.com`, cookieless) before `main.js`. It counts page loads only: the `#` hash (lens, city, advisor) is not seen, and it ignores `localhost`. Per-lens or per-city events are not implemented; the natural hook is the `s !== entrySig` branch of `createHashState.write()` in `app/api.js` (it fires on lens, selection and extension-key changes, not on pans). The GitLab Pages deploy ships the same file.

## Art

All glyphs, icons and textures are drawn in code (original). The art gallery is `web/dev/art.html` and the trailer maker `web/dev/trailer.html` (both excluded from the public package).
