# Dependencies

## Code dependencies

| Layer | Dependency | Notes |
|---|---|---|
| Python | Standard library only | 3.11+. `dependencies = []` is deliberate. Do not add packages. |
| Browser | None | No npm, no bundler, no CDN. Plain ES modules. |
| Dev tooling | Node 22+ and Chrome | Only for `tools/browser_check.mjs`. Chrome path via `CHROME`. |
| Optional | `uv` | `uv run` also works; `[tool.uv] package = false`. |
| CI | `actions/checkout@v4`, `configure-pages@v5`, `upload-pages-artifact@v3`, `deploy-pages@v5` | GitHub Pages deploy only. |
| CI | `ubuntu:focal` image from an internal Ericsson registry | GitLab Pages deploy only. |

## Data dependencies

All public and keyless.

```mermaid
graph LR
    SC[Statistics Canada] --> world
    SC --> cities
    SC --> counties
    SC --> lenses
    SC --> districts
    ISQ[ISQ regional GDP] --> cities
    ISQ --> states
    NRCan --> world
    NRCan --> resources
    MTQ[Transports Québec] --> infrastructure
    MELCCFP --> wonders
    MCC --> wonders
    NE[Natural Earth] --> world
    ETOPO --> world
```

| Source id | Publisher | Feeds |
|---|---|---|
| `statcan_boundaries`, `statcan_population`, `statcan_industry`, `statcan_census_cd` | Statistics Canada (Open Licence) | cities, states, counties, lenses, districts |
| `isq_gdp` | Institut de la statistique du Québec (CC BY) | Or yield, GDP |
| `nrcan_landcover`, `nrcan_wind`, `nrcan_mines` | Natural Resources Canada | world land cover, resources |
| `mtq_roads`, `mtq_rail`, `mtq_airports`, `mtq_ports` | Transports Québec (CC BY) | infrastructure |
| `melccfp_parks` | MELCCFP | wonders |
| `mcc_heritage` | Ministère de la Culture et des Communications | wonders |
| `natural_earth`, `etopo` | Natural Earth, NOAA | water, relief |
| `hydroquebec_stations` | Hydro-Québec (© all rights reserved, used with attribution) | Resources: hydro capacity |
| `cehq_dams` | Centre d'expertise hydrique du Québec (no licence stated) | Resources: hydro position |
| `cra_sipr` | Canada Revenue Agency (OGL–Canada) | Cities: earnings |

Full URLs, licences and fetch traps: [data_sources.md](data_sources.md).

## Licensing constraints

- Keep Karpathy's MIT copyright in `LICENSE`.
- CC BY and StatCan Open Licence sources are credited through the Almanach (`sources.json`).
- CC BY-NC data is not used (the Hydro-Québec open-data station list is CC BY-NC, so the station table on Hydro-Québec's web page is used instead; that page has no open licence and is used with attribution, a decision of the project owner).

## Build order

world, cities, counties, districts, infrastructure, lenses, resources, states, wonders, catalog. Confirm with `python -m pipeline list`.
