# Review notes

Checked on 2026-12-01 against the repository. `python -m unittest discover -s tests` ran 160 tests, all passing, which matches `workflows.md`.

## Inconsistencies found

| # | Where | Problem | Status |
|---|---|---|---|
| 1 | `AGENTS.md` ("Things not in the repo") | Said there is no CI config. `.github/workflows/static.yml` (GitHub Pages) and `.gitlab-ci.yml` (GitLab Pages) exist. Both only deploy `web/`; neither runs tests or the pipeline. | Fixed in `AGENTS.md` |
| 2 | `decisions_and_gaps.md` ("Known limits") | Said the folder is not a git repository. `.git` exists with history. | Fixed |
| 3 | `pyproject.toml` | `description` still reads "A Civilization-style visualizer of the real United States". | Fixed (also the download User-Agent, which still said `civ-usa-visualizer`, and "US land" wording in check and build messages). |
| 4 | `.gitlab-ci.yml` | Uses an internal Ericsson registry image. Outside readers cannot pull it. | Noted in `dependencies.md` |

## Gaps in detail

- No per-function documentation for the large render files (`render/art/terrain.js`, `city.js`, `sites.js`, `icons.js`). `browser.md` describes them only by role.
- The truncated overview hid some files. Only `web/js/ext/*`, `render/*` and `ui/*` were summarised from function lists. `web/js/app/*` and `web/js/camera.js` were not read.
- `data_models.md` summarises `DATA_CONTRACTS.md` but does not copy field lists. Read the contract for exact fields.
- Wire shapes for `lenses.json`, `counties.json` and `infrastructure.json` were not independently checked against the builders.
- No sequence for the `check` run, or for how `RUN_LAST` is applied.
- Statistics Canada table ids per census topic are in code (`TOPICS` in `sources/statcan_census_cd.py`), not in the docs.

## Language-support limits

- Analysis relied on function and class lists. The tree-sitter overview covered Python and JavaScript; the `.mjs` tool, HTML and CSS were not analysed.
- There is no type information for the JavaScript (no TypeScript, no JSDoc check), so argument shapes of the extension API come only from `DATA_CONTRACTS.md`.
- No JavaScript test runner exists, so browser behaviour is checked only by `tools/browser_check.mjs` and `node --check`.

## Recommendations

1. Update the `pyproject.toml` description.
2. Add a CI job that runs `python -m unittest discover -s tests` and `python -m pipeline check --offline` (the data is committed, so `check` needs no network).
3. Document `TOPICS` table ids in `data_sources.md`.
4. When `citizens`, `trade`, `military` or `disasters` land, update `decisions_and_gaps.md`, `data_models.md` and `AGENTS.md` together.
