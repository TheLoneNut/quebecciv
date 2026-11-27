# Contributing to quebecciv

Forks and experiments are welcome. This file covers the workflow and the rules that keep the Python pipeline and the browser app in agreement. See `README.md` for what the project is and how to run it, and `docs/DATA_CONTRACTS.md` for data shapes.

## Setup
You need Python 3.11+ (the commands below also work as `uv run python …` if you use [uv](https://docs.astral.sh/uv/)). Nothing else is installed: the pipeline uses only the standard library and the browser app has no build step.

```bash
python -m pipeline serve                  # http://127.0.0.1:8765
python -m unittest discover -s tests      # run the tests
```
`web/data/` is committed, so you can work on the browser without downloading anything. To rebuild data you need network access (or a warm cache with `--offline`). See `README.md`.

## Ground rules
- **No new dependencies.** Python stays standard library only. The browser stays framework-free ES modules.
- **Unknown is `null`.** Never write `0` as a stand-in for missing data. `pipeline check` fails on violations.
- **Contract first.** Change `docs/DATA_CONTRACTS.md` before changing a data file, then update the builder, its check, and the browser code that reads it.
- **Every number needs a public source.** Sources must need no API key. Provenance is recorded automatically when you download through `Source.download()`.
- **Honest caveats.** A lens or layer that can mislead must state its caveat (`lens.note`, or a published `rule`).
- **Original art only.** All glyphs, icons and textures are drawn in code. Do not add images copied from games.
- **User-visible text is Québec French** (labels, descriptions, notes, source titles and descriptions). Code, comments and docs are English.
- **Keep the credit:** Karpathy's MIT copyright stays in `LICENSE`, and CC BY sources must keep appearing in the Almanach.

## Pull request checklist
1. `python -m unittest discover -s tests` passes.
2. If you touched builders or sources, run `python -m pipeline build --deps <builder>` and then `python -m pipeline check`. A FAIL blocks the change. Explain any new WARN.
3. If you changed a data file shape, `docs/DATA_CONTRACTS.md` is updated in the same change.
4. If you changed hex math, both `pipeline/core/hexgrid.py` and `web/js/hex.js` changed, and `tests/test_hexgrid.py` passes with a regenerated fixture (`tests/make_hex_fixture.py`).
5. If you changed art, check it in the gallery at `/dev/art.html`.
6. Regenerated `web/data/*.json` files are committed with the code that produced them.

## Common tasks

### Add a data source
1. Create `pipeline/sources/<name>.py` with a `Source` subclass and a `SourceInfo` (title, publisher, license, description, what it is used for).
2. Implement `fetch()` with `self.download(url, filename)` and `process()` returning a dict. Add `vintage` and `_files` when useful.
3. Respect `--offline`: skip discovery requests when `self.offline` is true.
4. Use the source from a builder (see below).
5. Run `fetch`, `process`, `build --deps <builder>` and `check` for the new names.
6. Add tests for the parsing and rules, using small fixtures.

### Add or change a builder
- Module in `pipeline/build/` with `REQUIRES`, `PRODUCES`, `build()`. Interim outputs start with `_`. Use `RUN_LAST = True` only for builders that describe everything else (the catalog).
- Add `check(web_dir)` in the same module. Rules: read only `web_dir`, report a missing output as NOTE, validate keys, types, null rules and cell ranges, and add a short data-quality summary.
- Put reusable computation in a helper module (no `build()`), like `yields.py`. Editing a helper marks dependent builders stale.
- A new lens is another entry in `lenses.json`. Categorical lenses need `categories` and integer values.

### Add a browser extension or map layer
- Create `web/js/ext/<name>/index.js` exporting `install(app)` and add it to `MODULES` in `web/js/ext/index.js`.
- Use `app.registerStaticLayer` for cached art, `app.registerOverlay` for per-frame drawing, `app.registerMode` for a docked screen, `app.ui.addMapToggle` for a Map menu switch, and `app.loadData(name)` for lazy files. The API is documented in `docs/DATA_CONTRACTS.md`.
- Performance: no continuous animation, precompute geometry, cull to the viewport, stay under about 3 ms per cache render.
- Keep `{kind, data}` hit items stable. Advisors link the map to dashboards through them.

## Code style
No formatter or linter is configured. Match the surrounding code:
- Python: type hints and `from __future__ import annotations`, module docstrings that explain the contract, `pathlib` paths, atomic writes through `core/store.py`.
- JavaScript: plain ES modules, no globals beyond `window.__app`, DOM built with the shared helpers where they exist.

## Tests
Tests use `unittest` and live in `tests/`, one file per area. Builder rule tests use small synthetic data and call each module's `check`. Network behavior is tested against a local HTTP handler (`tests/test_fetch.py`), so tests never need internet access.

## Packaging
`python -m pipeline package` writes `quebecciv.zip` (site plus `quebecciv-source.zip`). Before publishing your own copy, check the addresses in `web/index.html`, `SITE_URL` in `web/js/app/share.js`, and `web/dev/trailer/storyboard.js`.

## License
Code is MIT (original copyright: Andrej Karpathy). Contributions are accepted under the same license. Data keeps its publishers' terms.
