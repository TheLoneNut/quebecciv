# Data sources (19)

Every source is public and needs no API key. Titles and descriptions shown to the user are in French (`SourceInfo`).
The Almanach lists exact files, URLs, checksums and caveats from `sources.json`.

| id | Publisher (licence) | What it gives | Feeds |
|---|---|---|---|
| `statcan_boundaries` | Statistics Canada (OGL–Canada) | 2021 cartographic boundaries (generalised 0.004°): 17 economic regions (ER), 98 census divisions (CD = MRC), 32 CMA/CA, 275 population centres, `PRUID=24` | world, cities, states, counties, locator |
| `statcan_population` | Statistics Canada (OGL–Canada) | July 1st estimates 2001–2025 on 2021 boundaries: tables 17-10-0148 (CMA/CA), -0150 (regions), -0152 (MRC), 17-10-0005 (Quebec as a whole) | cities, states, counties, lenses |
| `statcan_industry` | Statistics Canada (OGL–Canada) | Census 2021 employed/unemployed and 20 NAICS sectors: 98-10-0594 (CMA/CA + Quebec as a whole), 98-10-0592 (CD) | yields, jobs, districts |
| `statcan_citizens` | Statistics Canada (OGL–Canada) | Census 2021, cells read through the WDS: age 98-10-0020, education 0309, immigrant status 0300, place of birth 0302 (RMR only), commuting 0457 + place of work 0455, occupation (NOC broad) 0594, median household income 0061, renters' median shelter cost 0253; counts rounded to 5, 95 % intervals kept | `citizens.json` (City View, Explorer), cities' `median_income` |
| `msp_couverture_cellulaire` | MSP Québec (CC BY 4.0) | 9-1-1 service layers: municipal territory with cellular coverage (209 MB) and without (226 MB), EPSG:32198, rasterized to 1 km | `cellular` lens and MRC column |
| `mamh_profil_financier` | MAMH Québec (CC BY 4.0) | Financial profile 2024-2025: average standardized assessment of a single-dwelling residence per municipality, MRC and province (assessment rolls; an average that lags the market) | `home_value` of MRC, cities, nation; the `home` lens |
| `msp_securite_civile` | Ministère de la Sécurité publique du Québec (CC BY 4.0) | Civil security events since June 2020 (WFS CSV: hazard, municipality, severity, dates, point, operational file) | `disasters.json` `events` |
| `cdd` | Public Safety Canada, Canadian Disaster Database (OGL–Canada) | French .xlsx extract to 2022, events touching Quebec (cost in dollars of the event year, point or polygon), read with `core/xlsx.py` | `disasters.json` `costly` |
| `statcan_census_cd` | Statistics Canada (OGL–Canada) | Ten Census 2021 tables for the 98 MRC: 98-10-0022 age, -0173 language, -0307 immigration, -0387 education, -0057 household income, -0103 low income, -0232 tenure, -0293 Indigenous identity, -0352 visible minorities, -0354 religion; 23 values per MRC | lenses, counties |
| `isq_gdp` | Institut de la statistique du Québec (CC BY 4.0) | Regional GDP by industry 2011–2024 (2024 estimated), 17 regions + 7 CMAs, 18 industry lines | Or yield, gdp_by_industry |
| `nrcan_landcover` | Natural Resources Canada (OGL–Canada) | Land Cover of Canada 2020, 19 classes, 1 km, EPSG:3978 | world cover, pct, lenses |
| `nrcan_wind` | Natural Resources Canada (OGL–Canada) | Canadian Wind Turbine Database, Quebec layer (2,005 turbines, 43 projects) | resources |
| `nrcan_mines` | Natural Resources Canada (OGL–Canada) | Critical-minerals "mines and other primary producing sites", Quebec (10 mines) | resources |
| `hydroquebec_stations` | Hydro-Québec (© all rights reserved; no open licence, used with attribution) | The page's table of hydroelectric stations: 62 stations, installed MW (36,810 MW), type, river, units, head, years; no coordinates | resources (hydro capacity) |
| `cehq_dams` | Centre d'expertise hydrique du Québec (no licence stated) | Répertoire des barrages, binary `.xls`: about 8,600 rows, 6,258 dams; the 699 dams of Hydro-Québec's 91 aménagements are kept (NAD83 coordinates, height, year, reservoir); no power | resources (hydro position) |
| `cra_sipr` | Canada Revenue Agency (OGL–Canada) | Individual tax statistics by area, table 4 (tax year 2024, edition 2026): per RMR/AR and for the province, the returns and dollars of total income and of each source (employment, pension, investment, self-employment, social benefits, other); counts rounded to 10, dollars to 1,000 | cities (earnings) |
| `mtq_roads` / `mtq_rail` / `mtq_ports` / `mtq_airports` | Ministère des Transports et de la Mobilité durable (CC BY 4.0) | RTSS road network, rail network, port installations, airports (WFS GeoJSON) | infrastructure |
| `melccfp_parks` | Environment ministry (CC BY 4.0) | Protected-areas registry: Quebec national parks and reserves, marine park, federal parks (ArcGIS REST, generalised 0.005°) | wonders |
| `mcc_heritage` | Culture ministry (CC BY 4.0) | Répertoire du patrimoine culturel: declared heritage sites (polygons + points), classified buildings | wonders |
| `etopo` | NOAA (public domain) | ETOPO1 elevation/depth via ERDDAP, window lat 42–66, lon −88…−50, every 3rd point (~5.5 km) | relief, ocean depth |
| `natural_earth` | Natural Earth (public domain) | 1:50m neighbouring countries, lakes, rivers (release v5.1.2) | water, rivers, neighbouring land |

## How each is reached (and the traps)

- **Statistics Canada boundaries:** ArcGIS REST `https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/MapServer`; layers 2 = ER, 4 = CD, 6 = CMA, 7 = population centres. Ask GeoJSON with a `maxAllowableOffset`.
  `www12.statcan.gc.ca` file downloads return 403 to scripts; REST, WDS and `www150` CSV zips work.
- **Statistics Canada tables (WDS):** `https://www150.statcan.gc.ca/t1/wds/rest`. `getCubeMetadata` (POST list) describes dimensions and
  members; `getDataFromCubePidCoordAndLatestNPeriods` returns single cells by coordinate (member ids dot-separated, padded to 10).
  **Answers come back in any order: key them by the coordinate they echo, never by request position.** A coordinate with no
  published value answers `FAILED` with `responseStatusCode` 2: store `null`. The helpers are in `pipeline/sources/_wds.py`.
  In every 98-10 table the Quebec CDs are the children of the "Quebec" member (`classificationCode` = CDUID); members are
  found by English name (`find_member`; a leading `~` matches by prefix; curly apostrophes and en dashes are normalised).
  Census counts are randomly rounded to multiples of 5 and small areas have withheld sectors (null yields).
- **Ottawa–Gatineau, Campbellton, Hawkesbury:** the tables give a "Quebec part" row; figures are for the Quebec part only (ids 24505, 24330, 24502).
- **ISQ GDP:** two xlsx workbooks `https://statistique.quebec.ca/docs-ken/multimedia/pib-regional-ensemble-{ra,rmr}.xlsx` (the site refuses some scripted
  requests; `urllib` is fine). `X` = withheld → null. Finance, real estate and management of companies are one line (`finance_real_estate`).
  GDP exists for CMAs only (no AR). The ISQ and StatCan 36-10-0468 differ on CMAs, so the ISQ alone is used.
- **NRCan land cover:** WCS 1.1.1 `https://datacube.services.geo.ca/ows/landcover`, layer `landcover-2020`, EPSG:3978, 1 km nearest-neighbour, 20 tiles of
  600 km, `image/geotiff`. The server snaps the box to its own grid: positions always come from the GeoTIFF tags, never from the request.
- **NRCan wind / mines:** ArcGIS REST under `https://maps-cartes.services.geo.ca/server_serveur/rest/services/NRCan/` (`wind_turbine_database2_en` layer 9;
  `critical_minerals_en` layer 2 filtered `ProvincesEN LIKE '%Quebec%'`). `open.canada.ca`'s own API answers scripted calls with HTML: do not use it.
- **Transports Québec:** WFS `https://ws.mapserver.transports.gouv.qc.ca/swtq?service=wfs&version=2.0.0&request=getfeature&srsname=EPSG:4326&outputformat=geojson&typename=ms:<layer>`;
  layers `bgr_v_sous_route_res_sup_act` (roads, 40 MB), `reseau_chfer_qc` (rail, 15 MB), `port_installation`, `aeroport`. No traffic, tonnage or passenger data exists in open data.
- **Protected areas:** ArcGIS REST `https://geo.environnement.gouv.qc.ca/donnees/rest/services/Biodiversite/Aires_protegees/MapServer`, layers 4 (national parks of Quebec), 3 (marine park), 18 (federal parks); `HA_LEGAL` is hectares.
- **Heritage:** Données Québec CKAN resources (`sites_declares_pg/pt.geojson`, `immeubles_classes_pt.geojson`).
- **CRA tax statistics (SIPR):** `https://www.canada.ca/content/dam/cra-arc/prog-policy/stats/itsa-stats/2024-tax-year/tbl4all2024.csv` (tables 1 to 4: 1 = all returns by total-income bracket, 2 = men, 3 = women, 4 = income by source; only 4 is used). Windows-1252 CSV with a few junk lines and a bilingual header; the parser checks every column label, so a layout change fails loudly.
  **The server stalls (no error, just a timeout) unless the request has a browser-style `Accept` header** (`text/html,application/xhtml+xml,…`); the source sends one through `Source.download(headers=…)`. Without it both `curl` and Python's `urllib` hang. The Quebec rows are keyed `24` + the CRA area code, which is exactly our 5-digit city id, including the Quebec parts of Ottawa–Gatineau (505), Campbellton (330) and Hawkesbury (502). Licence: the open-data catalogue lists it as OGL–Canada (the CRA page itself states none). Next year's edition has another URL: change `YEAR`/`EDITION` in `sources/cra_sipr.py`.
- **Hydro-Québec stations:** one HTML page, `https://www.hydroquebec.com/generation/generating-stations.html` (English; the table has "Watersheds" in its header, which is how the parser finds it). Footnote marks are `<sup>`; head can be `88,54` (decimal comma) or `8.7 to 16.1` (the largest is kept); capacity is `1,864`. A page with fewer than 40 stations is an error.
  The "Open data" station list on Données Québec was **not** used (no MW, CC BY-NC).
- **Dam repertoire:** `https://www.cehq.gouv.qc.ca/depot/Barrages/bd/repertoire_des_barrages.xls` (5 MB; the dam page is `.../barrages/default.asp`, because `.../barrages/` over https answers 500). A real BIFF8 `.xls`, read by `pipeline/core/xls.py`.
  One row per dam **and use** (2,373 repeated rows): de-duplicate on `Numéro du barrage`. Hydro-Québec dams are those whose `Aménagement` starts "Aménagement Hydro-Québec", or owned by Hydro-Québec or the Manicouagan partnership (McCormick). The coordinates are the dam's, not the powerhouse's. The publisher warns the download is refreshed irregularly and not systematically validated.
- **Données Québec CKAN API:** `https://www.donneesquebec.ca/recherche/api/3/action/package_search?q=...` and `package_show?id=...` work for discovery.

## Looked at and not used

- Hydro-Québec's open-data portal list of stations (no capacity; licence CC BY-NC, non-commercial). Its web page table is used instead (see above).
- Wikidata (about four stations in the Quebec window; the SPARQL transitive query times out).
- MERN mines API (mines without coordinates) and the SIGEOM file server (was in maintenance).
- Montréal and Québec city portals (sub-city detail only; nothing nation-wide).
- Open datasets for trade flows, military installations, per-university data, port tonnage, airport passengers: none found.
- "Carte de couverture terrestre à haute résolution du Québec méridional, édition 2026" (GeoTIFF): a candidate to refine land cover in the populated south.
