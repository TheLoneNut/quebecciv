# Workflows

## Commands

```powershell
python -m pipeline list                         # sources and builders in build order
python -m pipeline fetch [source ...]           # download raw files (cached; --force re-downloads)
python -m pipeline process [source ...]         # raw -> data/interim/<source>.json
python -m pipeline build [builder ...]          # interim -> web/data (up-to-date builders are skipped; --force; --deps)
python -m pipeline check                        # validate web/data + data-quality report (exit 1 on FAIL)
python -m pipeline all [--offline]              # fetch + process + build + check
python -m pipeline serve [--port 8765]          # serve web/
python -m pipeline package                      # quebecciv.zip: the site to upload, with the source inside
python -m unittest discover -s tests            # 160 tests, no network
```

`uv` is not installed on the main dev machine: use `python`. `--offline` never touches the network and uses the newest complete cached data.
`data/raw/` and `data/interim/` are git-ignored caches; `web/data/` is generated and committed.

## Add a data source

1. `pipeline/sources/<name>.py`: a `Source` subclass with a French `SourceInfo` (title, publisher, homepage, licence, description, `used_for`), `fetch()` via `self.download(url, rel)`, and `process()` returning a dict (`vintage`, `_files`).
2. Respect `--offline` (skip discovery requests when `self.offline`).
3. Use it from a builder (`REQUIRES`/`PRODUCES`/`build()`/`check(web_dir)`); document any new file shape in `docs/DATA_CONTRACTS.md` first.
4. `fetch`, `process`, `build --deps <builder>`, `check`; add tests with small fixtures (see `tests/test_landcover.py` for a binary fixture, `tests/test_lenses.py` for formulas).
5. Rebuild `catalog` so the Almanach cites the source; check the lens/field `source` ids exist in `sources.json`.

For Statistics Canada tables: add a topic to `TOPICS` in `sources/statcan_census_cd.py` (table id, fixed dimension members, measures by English member name) and the formula to `build/lenses.py` `COUNTY_LENSES`
(the keys are checked against `TOPICS` by `tests/test_lenses.py`).

## Add a lens

An entry in `COUNTY_LENSES` (census value per MRC) or `LAND_LENSES` (a `pct` share): French `name`, `unit`, `description` ending with the caveat, `ramp` of 6 colours, `format` (`pct` values are 0..1 fractions),
`higher_is`, an `icon` id that exists in `web/js/icons.js` (otherwise the emoji shows). The builder adds the percentile `domain` and the shared caveat. Add the key to `CENSUS` in `counties.py` if it should be a county column.

## Make the trailer

`web/dev/trailer.html` renders a 30 s, 1920×1080, 30 fps MP4 with sound, in the browser (WebCodecs H.264 + AAC and a small MP4 writer: no installs, nothing leaves the machine). Use desktop Chrome or Edge.

1. `python -m pipeline serve`, then open `http://127.0.0.1:8765/dev/trailer.html`. The status line says "Ready: 900 frames".
2. Scrub to preview any frame (the slider). Leave "2× supersampling" and "Sound" on for the final render.
3. Press **Render** and keep the tab open and in the foreground: frames are drawn one by one, not in real time (a heavy frame took up to 2,7 s in software-rendered headless Chrome; with a GPU it is much faster, and unchecking 2× supersampling is about four times faster again). Then **Download MP4**.
4. The words are French and come from `web/data`. The title, tagline and URL are at the top of `web/dev/trailer/storyboard.js` (`CONFIG`); the shots, places and timings are in `buildStoryboard`.

Things that are tied together: `score.js` finds shots by id (`title`, `terrain`, `cities`, `lenses`, `improvements`, `city`, `hydro`, `end`) and reads the `cues` of `lenses` (3), `improvements` (4) and `city` (2), so keep those ids and the cue counts if you re-time the storyboard. The framing distances were designed for 25 km hexes and are scaled by `stage.R / 25` (Quebec's are 10 km). Console API: `__trailer.preview(frame)`, `.render({save})`, `.audio()`, `.selfTest()`.

## Windows pitfalls (this project was built on Windows / PowerShell)

- PowerShell cannot pipe heredocs to `python -`; write a script file and run it. Non-ASCII through PowerShell stdin is corrupted: write scripts with the file tool, and read/write files as UTF-8 **without BOM** (`New-Object Text.UTF8Encoding $false`).
- `Get-Content` without `-Encoding UTF8` shows mojibake for French text: the files are fine.
- Use `python … 2>&1 | Select-Object -Last N` for long output; set `$env:PYTHONIOENCODING='utf-8'` and `[Console]::OutputEncoding=[Text.Encoding]::UTF8`.
- `os.replace` can fail with WinError 5 while a file is being served; use `core.store.replace_file` (retries).
- Long-running tool calls can be cancelled: run Chrome checks with `Start-Process node … -RedirectStandardOutput` and `WaitForExit(170000)`.
- A local server may be left running: `Stop-Process -Id (Get-Content $env:TEMP\serve.pid)`.

## Tests

`unittest`, one file per area, synthetic data only (no network): `test_check` (fixture dataset for `check.run`), `test_builder_checks`, `test_builders` (registry and planning),
`test_fetch` (local HTTP handler), `test_store`, `test_hexgrid` (against a fixture generated by `make_hex_fixture.py`), `test_shape`, `test_landcover` (+ GeoTIFF fixture),
`test_quebec_cities`, `test_city_view` (counties fields, resource summary, land shares), `test_lenses`, `test_districts`, `test_infrastructure`, `test_wonders`, `test_valley_floor`, `test_growth`.
Before a change is done: `node --check` on the JS you touched, the unit tests, `python -m pipeline check`, and a browser check of the affected view.
