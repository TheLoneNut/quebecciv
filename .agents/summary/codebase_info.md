# Codebase info

quebecciv draws the real nation of Quebec as a hex strategy map. It is a Quebec translation of Andrej Karpathy's MIT-licensed usaciv.

## Languages and stack

| Area | Language | Constraint |
|---|---|---|
| `pipeline/`, `tests/` | Python 3.11+ | Standard library only (`dependencies = []` in `pyproject.toml`). `uv` is optional. |
| `web/` | JavaScript (ES modules), HTML, CSS | Canvas 2D. No framework, no npm, no build step. |
| `tools/browser_check.mjs` | Node.js 22+ | Headless Chrome through the DevTools protocol. No dependencies. |
| Data | JSON | `web/data/*.json` is generated and committed. |

Unsupported or absent: TypeScript, a bundler, a JavaScript test runner (the only JS test is `web/dev/trailer/mp4.test.js`), a linter, a formatter.

## Top-level layout

```mermaid
graph TB
    subgraph Pipeline[Python pipeline]
        S[sources/ 19 sources in 15 modules] --> I[(data/interim)]
        I --> B[build/ 10 builders]
        B --> W[(web/data/*.json)]
        W --> C[check.py]
    end
    subgraph Browser[Browser app]
        M[web/js/main.js] --> R[render/ + render/art/]
        M --> U[ui/ and app/]
        M --> E[ext/ cityView, advisors, layers]
    end
    W --> M
    D[docs/DATA_CONTRACTS.md] -.contract.-> B
    D -.contract.-> E
```

| Path | Purpose |
|---|---|
| `pipeline/` | CLI (`python -m pipeline`), core helpers, sources, builders, data check |
| `web/` | Static site; `web/dev/` has the art gallery and trailer maker (excluded from the public package) |
| `tests/` | `unittest` suite, 16 test files, no network |
| `docs/` | `DATA_CONTRACTS.md` (authoritative), `SOURCE_MAPPING.md` |
| `tools/` | `browser_check.mjs` |
| `data/raw`, `data/interim` | Git-ignored caches |
| `.github/workflows/static.yml`, `.gitlab-ci.yml` | Deploy `web/` to GitHub Pages and GitLab Pages. Neither runs tests or the pipeline. |

## Scale of the map

- Hex radius 10 km, 118 x 160 cells, 5,721 land cells in Quebec.
- 17 regions ("states"), 98 MRC ("counties"), 32 cities (7 RMR and 25 AR).
- 19 `Source` classes (in 15 modules), 10 builders (`catalog` runs last), 3 builder helpers (`yields`, `growth`, `locator`).

See [index.md](index.md) for the other documents.
