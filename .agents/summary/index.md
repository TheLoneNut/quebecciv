# quebecciv: documentation index

This directory is the knowledge base for people and AI assistants working on **quebecciv**: the province of Quebec drawn as
a hex strategy map from real open data. It is a Quebec translation of Andrej Karpathy's MIT-licensed usaciv (the United
States version). Read `AGENTS.md` first for the rules; the files here give the detail.

| File | Read it for |
|---|---|
| [architecture.md](architecture.md) | The flow (source → interim → builder → web/data), the repository layout, the hex grid and projection, how the browser app is organised |
| [data_sources.md](data_sources.md) | Every source: publisher, URL pattern, licence, what it feeds, and the traps found when fetching it |
| [builders.md](builders.md) | Every builder: inputs, outputs, the rule it applies, and its known limits |
| [browser.md](browser.md) | The browser code: module map, extensions, how the French text is done, how to check a page in headless Chrome |
| [decisions_and_gaps.md](decisions_and_gaps.md) | What differs from usaciv and why, what is missing (and why), and the open follow-ups |
| [workflows.md](workflows.md) | Commands, how to add a source / builder / lens, tests, Windows pitfalls |

Other documents in the repository:
- `README.md`: what it is, quick start, the sources table.
- `CONTRIBUTING.md`: workflow and ground rules.
- `docs/DATA_CONTRACTS.md`: the authoritative shape of every `web/data/*.json` file and the browser extension API.
- `docs/SOURCE_MAPPING.md`: the usaciv → Quebec decisions and the findings made while porting, with dates.

Facts worth knowing before anything else:
- "State" means one of the **17 administrative regions** (id = official number "01".."17"); "county" means one of the
  **98 MRC** (census divisions, 4-digit CDUID); a city id is a **5-digit CMA/CA code** (e.g. 24462 = Montréal). Currency is CAD.
- The hex radius is **10 km**: 118 × 160 cells, 5,720 of them Quebec land.
- Everything the user sees is **Québec French**, written directly in the JS and in the pipeline's published text. Code,
  identifiers, comments and documentation are English.
- `null` means unknown and is never written as 0.
- Python is standard library only (3.11+); the browser has no npm and no build step.
