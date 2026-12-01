# Interfaces

## CLI

`python -m pipeline <command>` (entry point `pipeline/__main__.py`).

| Command | Effect |
|---|---|
| `list` | Sources and builders in build order |
| `fetch [source ...]` | Download raw files into `data/raw/<source>/` (`--force` re-downloads) |
| `process [source ...]` | Raw to `data/interim/<source>.json` |
| `build [builder ...]` | Interim to `web/data` (`--force`, `--deps`) |
| `check` | Validate `web/data`; exit 1 on any FAIL |
| `all [--offline]` | fetch, process, build, check |
| `serve [--port N]` | Static server for `web/` (default 8765) |
| `package` | Produce `quebecciv.zip` |

`--offline` must never touch the network.

## Python plug-in interfaces (auto-discovered)

| Interface | Contract |
|---|---|
| `Source` subclass | `info = SourceInfo(...)` (French title, publisher, homepage, licence, description, `used_for`); `fetch()` uses `self.download(url, rel_path)`; `process()` returns a dict with optional `vintage` and `_files`. Skip discovery requests when `self.offline`. |
| Builder module | `REQUIRES`, `PRODUCES`, `build()`, optional `check(web_dir)` returning `(PASS|NOTE|WARN|FAIL, message)`, optional `RUN_LAST`. Names starting with `_` or a source id are interims; names ending `.json` are `web/data` files. |

## Data files (pipeline to browser)

The authoritative shapes are in `docs/DATA_CONTRACTS.md`. Summary in [data_models.md](data_models.md).

## Browser extension API (`window.__app`)

Documented in `docs/DATA_CONTRACTS.md`.

| Method | Use |
|---|---|
| `registerStaticLayer` | Cached map layer; cache key is `id`, `visible()`, `sig()` |
| `registerOverlay` | Per-frame overlay |
| `registerMode` | A map mode or advisor view |
| `addMapToggle` | Map toggle control |
| `loadData(name)` | Load an optional `web/data/<name>.json`; a 404 means no data |
| `setHighlight` | Highlight cells on the map |

Hit items on built-in layers have the shape `{kind, data}` with `kind` in `fort`, `range`, `port`, `airport`, `wonder`, `route` (`fort`, `range` and `route` are never produced: their data files are not requested).

## URL hash

`#city=<id>&view=city`, `#advisor=<id>`, `#lens=<id>`, `#state=<region number>`, `#at=x,y,z`, `#layers=...`.

## External services (read-only, no keys)

Statistics Canada (WDS and ArcGIS REST), ISQ, NRCan (WCS and downloads), Transports Québec, MELCCFP and MCC (Données Québec), Natural Earth, NOAA ETOPO. Details in [data_sources.md](data_sources.md).

## Deployment

- GitHub Pages: `.github/workflows/static.yml` uploads `web/` on a push to `main`.
- GitLab Pages: `.gitlab-ci.yml` copies `web/*` to `public` on the default branch.
