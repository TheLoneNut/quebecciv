# quebecciv source mapping

Working document for translating usaciv (USA) into quebecciv (nation of Quebec).
Internal documentation is English. Everything the user sees (UI, data text, tooltips, Almanac) must be French.

Status legend: VERIFIED = endpoint was called from Python (stdlib urllib) and returned data. LISTED = found in a catalog or search result, not downloaded yet. TODO = no candidate confirmed.

## Decisions (2026-11-26)
- Hex radius much smaller than usaciv's 25 km, still covering the whole nation (including Nord-du-Quebec and Nunavik). Exact radius to be chosen from measured cell count and file size (target about 4,000 to 6,000 cells).
- Output language: French. Code, identifiers, comments and docs: English.
- "States" layer = the 17 administrative regions. "Counties" layer = MRC (census divisions, 98 in Quebec).
- Unknown stays `null`, never `0`. Canadian tables suppress small counts, so this matters more here.
- Currency: CAD. Number format: French (space thousands separator, comma decimal).
- Licence: usaciv code is MIT (keep Karpathy's notice). StatCan Open Licence and CC-BY (Donnees Quebec) need attribution.

## Access findings (important for the pipeline)
- `www12.statcan.gc.ca` file downloads (boundary zips) return **403** to scripted requests (bot protection). Do not rely on them.
- StatCan ESRI REST service works without a key and returns GeoJSON/JSON. VERIFIED:
  `https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/MapServer`
  Layers: 0 PR, 1 CAR, 2 ER, 3 FED, 4 CD, 5 CCS, 6 CMA, 7 PC, 8 DPL, 9 CSD, 10 ADA, 11 CT, 12 DA, 13 DB, 14 FSA.
  With `PRUID='24'`: 98 CD, 32 CMA/CA rows, 1282 CSD. maxRecordCount 6000, so page with `resultOffset`.
  CMA fields: CMAUID, CMAPUID, DGUID, CMANAME, CMATYPE, LANDAREA, PRUID.
- StatCan table CSV zips work: `https://www150.statcan.gc.ca/n1/tbl/csv/<pid>-eng.zip` (VERIFIED for 17100142, 2.4 MB). Use the French variant `-fra.zip` where we want French labels.
- StatCan WDS `getCubeMetadata` (POST JSON list of `{"productId": n}`) works and needs a long timeout (~60 s+). VERIFIED.
- Donnees Quebec CKAN API works: `https://www.donneesquebec.ca/recherche/api/3/action/package_search?q=...`. VERIFIED. Licence mostly CC-BY.
- Natural Earth S3 works (`naturalearth.s3.amazonaws.com`). VERIFIED.
- Python output on this machine defaults to cp1252. Use `PYTHONIOENCODING=utf-8` when printing French text.

## Mapping

| usaciv source | Quebec candidate | Status |
|---|---|---|
| `census_boundaries` (state, county polygons) | StatCan cartographic boundary REST: CD (98 MRC/equivalents), CMA, CSD, PR. Regions: Donnees Quebec "Decoupages administratifs" (`decoupages-administratifs`, MRNF, CC-BY) | CD/CMA/CSD VERIFIED, regions LISTED |
| `census_gazetteer` (city points) | Derive from CMA/CSD centroids or population-weighted points; StatCan Population Centre layer (PC, layer 7) | LISTED |
| `cbsa_delineation` (metro to counties) | StatCan Census Division/CSD to CMA relationship via the Dissemination Geographies Relationship File (www12, 403 risk) or spatial join of CSD into CMA polygons | TODO (spatial join is the fallback) |
| `acs_1yr`, `acs_5yr` (yields, citizens, lenses) | 2021 Census tables (98-10-xxxx, CMA and CD levels). Candidates seen: 98-10-0595-01 work activity by industry, 98-10-0448-01 industry groups by class of worker, 98-10-0341-01 religion, 98-10-0292-01 Indigenous identity, 98-10-0302-01 immigrants | LISTED, need exact table per yield |
| `pep_population` (growth) | 17-10-0148-01 CMA/CA estimates July 1, 2021 boundaries, to 2025. 17-10-0152-01 CD, 2021 boundaries. 17-10-0155-01 CSD, 2021 boundaries | CMA metadata VERIFIED (to 2025); CD and CSD LISTED |
| `bea_gdp` (gold yield) | 36-10-0468-01 GDP at basic prices by CMA (VERIFIED, **ends 2022**, so vintage lags). Regional GDP by industry: ISQ (TODO) | VERIFIED/TODO |
| `bls_qcew` (districts, badges) | SEPH 14-10-0201 is Quebec-wide only. Use 2021 Census industry by CMA/CD for location quotients. Coarser than QCEW. | TODO |
| `etopo` | Reuse (global) | reuse |
| `nlcd` | NRCan 2020 Land Cover of Canada, 30 m (open.canada.ca dataset `ee1580ab-a23d-4f86-a09b-79763677eb47`; REST `geoappext.nrcan.gc.ca/arcgis/rest/services/FGP/LandCover_EN/MapServer`) | LISTED |
| `natural_earth`, `natural_earth_roads` | Reuse for lakes, rivers, neighbours. Roads: MTQ "Referentiel quebecois du transport terrestre" (`referentiel-quebecois-du-transport-terrestre`) | NE VERIFIED, MTQ LISTED |
| rail (in natural_earth_roads) | MTQ `reseau-ferroviaire` | LISTED |
| `faa_airports` | MTQ `aeroport` and `aeroport-piste`; passengers from StatCan 23-10-0253-01 (VERIFIED metadata, to 2025) | LISTED / VERIFIED |
| `usace_ports` | MTQ `port-installation` | LISTED |
| `eia_860m` (power plants) | Hydro-Quebec open data portal `donnees.hydroquebec.com` (production by source, stations). Need a dataset with plant location and MW; wind farms and private producers may need NRCan Canadian Energy Atlas | LISTED, TODO for point data |
| `eia_coal` | Not applicable (no coal mining in Quebec). Drop. | n/a |
| `eia_shale_plays` | Utica shale (Saint-Lawrence Lowlands), from MRNF / Natural Resources Canada geological data | TODO |
| `msha_mines` | MRNF SIGEOM mines and quarries; NRCan Canadian mines | TODO |
| `faf5` (trade) | No equivalent. StatCan trucking origin-destination data is coarse. Candidate to defer or replace by interprovincial/export flows (StatCan 12-10-0099 style tables). | TODO, low priority |
| `mirta`, `dmdc_personnel`, `oldcc_spending` | DND bases (Valcartier, Bagotville, Saint-Jean, Montreal, Farnham...). Little open spending data. Probably a reduced military layer, or omit. | TODO, low priority |
| `nps_boundaries`, `nps_visits`, `nhl_landmarks` (wonders) | Sepaq national parks (visits), Parks Canada, National Historic Sites, Quebec cultural heritage register (Donnees Quebec: `sites-patrimoniaux-*`, `immeubles-patrimoniaux-classes-*`, CC-BY), UNESCO | heritage LISTED |
| `ipeds`, `herd` | StatCan PSIS/enrolment tables, R&D by university (27-10-0273 is national). Quebec: MES / ISQ lists of universities | TODO |
| `usrc_2020` (faith) | 2021 Census religion (98-10-0341-01 and CD-level tables). No ARDA credit needed; StatCan attribution instead | LISTED |
| `cdc_places` (wellbeing) | CCHS by health region (13-10-0113 is inactive; find current table), INSPQ | TODO |
| `openfema`, `noaa_billion` (disasters) | `msp_securite_civile` (events of the ministère de la Sécurité publique, CC BY 4.0, since June 2020) and `cdd` (Canadian Disaster Database, open.canada.ca `1c3d15f9-9cfa-4010-8462-0d67e493d9b9`, OGL-Canada, extract to 2022) | DONE |

## New lenses specific to Quebec
- Mother tongue, language spoken at home, French/English bilingualism (Census 2021).
- Immigration (98-10-0302-01), Indigenous identity (98-10-0292-01), Indigenous territories (Nunavik, Eeyou Istchee, Nord-du-Quebec).
- Hydro-electric production by region (Hydro-Quebec).

## Open design questions
1. Choose hex radius (see measure step below).
2. Projection: Quebec Lambert (EPSG:32198) vs Albers fitted to Quebec. `geo.py` has `Albers` and `AlbersEllipsoid`; check whether a Lambert conformal conic class is needed.
3. How to define "state" ownership for water, Ontario, New Brunswick, Newfoundland and Labrador and US neighbours (usaciv uses `owner` -1 water, -2 foreign).
4. Ottawa-Gatineau: only the Quebec part belongs on the map. Decide how to handle the metro (Gatineau side only vs whole CMA).
5. French typography and strings: where the UI text lives (`web/js/*`, `help.js`, `pedia.js`, builder `rule`/`note` text) and how to centralize it.

## Hex radius measurement (2026-11-26)
Method: Quebec polygon from the StatCan REST service (layer 0, PRUID 24, simplified at 0.02 degrees, rings under 5 km2 ignored), projected with an Albers equal-area conic (parallels 46 and 60, lat0 44, lon0 -68.5), margin 200 km, cell counted as land when its center is inside the polygon. The polygon includes inland water, so "land" cells include lakes.

Bounding box of Quebec: about 1,610 km wide by 1,984 km tall. Land cells are only about 31% of the grid because of the bounding box shape.

| Radius | Cell area | Grid (cols x rows) | Land cells | Estimated `world.json` |
|---|---|---|---|---|
| 6 km | 94 km2 | 195 x 266 = 51,870 | 16,075 | ~2.7 MB |
| 8 km | 166 km2 | 147 x 200 = 29,400 | 9,046 | ~1.6 MB |
| 10 km | 260 km2 | 118 x 160 = 18,880 | 5,769 | ~1.0 MB |
| 12 km | 374 km2 | 98 x 134 = 13,132 | 4,013 | ~0.7 MB |
| 15 km | 585 km2 | 79 x 107 = 8,453 | 2,570 | ~0.45 MB |

(Correction, after the land-cover step: the cell areas above first read 346, 222, ... because they used 2*sqrt(3)*R^2; a pointy-top hex of circumradius R has area 3*sqrt(3)/2*R^2, so 260 km2 at 10 km. The cell counts were measured, not derived from the area, and are right. The Montreal CMA (4,670 km2) covers 20 hexes once the 4-of-7-samples rule is applied.)

Reference, usaciv at 25 km: grid 117 x 90 = 10,530 cells, `world.json` about 556 kB (about 53 bytes per cell). Size estimates above use that ratio.

Montreal CMA (about 4,300 km2) covers about 12 cells at 10 km and about 19 at 8 km. Small census agglomerations cover 1 to 3 cells at 10 km.

Recommendation: **10 km**. It gives about 1.5 times usaciv's land cell count, so per-frame cost and the 3 ms layer budget stay manageable, and Montreal still gets a visible footprint. 8 km is the fallback if cities look too small. 6 km is too heavy for a no-build Canvas app.

## Next steps
1. Confirm the radius (10 km proposed).
2. Add `pipeline/core` support for the chosen projection and grid; update both `hexgrid.py` and `web/js/hex.js`; regenerate the hex fixture.
3. Replace `census_boundaries` with a StatCan REST source and build `world.json`.

## Port status (2026-11-26)

| Piece | State |
|---|---|
| `statcan_boundaries` (17 regions, 98 MRC, 32 CMA/CA, 275 population centres) | done, replaces `census_boundaries` for `world` and `cities` |
| `world` builder (grid 10 km, projection, ownership, relief, land cover) | done |
| `nrcan_landcover` (2020 Land Cover of Canada, WCS of NRCan data cube, 1 km sampling) | done: 20 GeoTIFF tiles of 600 x 600 km in EPSG:3978, 19 classes. Hex cover and shares from ~268 samples per hex. Pasture is not a class (counted with cropland): its share is null |
| `statcan_population` (17-10-0148-01 CMA/CA, 17-10-0150-01 regions, 17-10-0152-01 MRC, 17-10-0005-01 Quebec) | done, July 1 estimates 2001 to 2025, 2021 boundaries |
| `isq_gdp` (Statistique Québec, regional GDP by industry, 2 xlsx workbooks) | done, replaces `statcan_gdp`: 2011 to 2024 (2024 estimated), 17 regions and 7 CMAs, 18 industry lines, current dollars. No AR |
| `statcan_industry` (98-10-0594-01 CMA/CA + Quebec, 98-10-0592-01 MRC, via the WDS API) | done, Census 2021 employed by NAICS sector for 32 areas, Quebec and the 98 MRCs |
| `cities` builder | done: 32 cities (7 RMR, 25 AR), footprints from CMA/CA outlines, ranks and peers |
| `states` builder (17 regions) | done: population and growth, ISQ GDP with industry detail, census yields summed over the MRCs, ranks, label anchors; `land` and `energy` null |
| `counties` builder (98 MRC) | done: population, land area, density, growth, employed, unemployment, 7 census columns (median age, median income, low income, bachelors, immigrants, French mother tongue, homeownership), `home_value` (MAMH), land-cover shares (pasture null), city, representative hex (2401, Îles-de-la-Madeleine, has the one hex it was given: see the findings of 2026-12-01 below) |
| `statcan_census_cd` (ten 98-10 tables for the 98 MRC, via the WDS) + `lenses` builder | done: 21 lenses (density, 13 census lenses, `home` from `mamh_profil_financier`, `faith` and `faith_tradition` from the religion table, `cellular` from `msp_couverture_cellulaire`, 3 land lenses) |
| `msp_couverture_cellulaire` (MSP 9-1-1 layers, CC BY 4.0) + `coverage` helper | done: municipal territory split into covered and uncovered (two layers of 435 MB, filled on a 1 km grid by `core/rasterize.py`); lens `cellular` and counties column `cellular`; unorganized territories are unknown (35 % of the land hexes). No broadband source was found: the ISED/CRTC National Broadband Data is pseudo-household level (millions of points, behind a page that does not serve scripts) |
| `statcan_citizens` table 98-10-0253 | done: median shelter cost of renters per RMR/AR and Quebec (cities' `median_rent`, `rent_burden`); the table has no "parts" |
| `mamh_profil_financier` (MAMH financial profile, CC BY 4.0) + `statcan_citizens` table 98-10-0061 | done: average standardized assessment of a single-dwelling residence per MRC / city / province, and each city's Census median household income; fills `home_value` and `median_income` of cities.json and nation.json (states stay null) |
| `mtq_roads`, `mtq_rail`, `mtq_ports`, `mtq_airports` + `infrastructure` builder | done: autoroutes and national routes, main railways, ports, airports; no traffic, tonnage or passenger data |
| `melccfp_parks`, `mcc_heritage` + `wonders` builder | done: national parks, other park units, declared heritage sites, hand-picked classified buildings; no university rule, no visitor counts |
| `nrcan_wind`, `nrcan_mines`, `hydroquebec_stations`, `cehq_dams` + `resources` builder | done: hydroelectric stations of 100 MW or more (capacity from Hydro-Québec's table, position from the dam repertoire; Romaine-4 has no registered dam, so it is not placed), wind farms of 100 MW or more, mines of the critical-minerals list (size unknown: null) |
| `districts` builder | done on the 20 census sectors (8 districts, no Aerodrome or Encampment, no pay) |
| `trade`, `military` | not ported: no open data |
| `msp_securite_civile`, `cdd` + `disasters` builder | done: `events` (FEMA declarations' counterpart, neutral name) are the ministry's civil security events by hazard group, region and MRC; `costly` (NOAA billion-dollar events' counterpart) are the CDD events of 50 M$ or more, unadjusted. `pipeline/core/xlsx.py` reads the CDD workbook |
| `statcan_citizens` + `citizens` builder | done: 2021 Census, seven 98-10 tables read cell by cell through the Web Data Service (age 0020, education 0309, immigrant status 0300, place of birth 0302, commuting 0457 and 0455, occupation 0594); the rows keep the usaciv keys (`drove_alone`, `born_in_state`, ...) so the figures need no new art |
| `check.py`, browser (`web/js`), contract text | done: `check` passes (0 WARN since 2026-12-01; the 2 earlier WARN were the Îles-de-la-Madeleine, which now have a hex); browser in Québec French |

### Findings from this step
- WDS `getDataFromCubePidCoordAndLatestNPeriods` returns answers in any order. Key them by the coordinate echoed in each answer, never by request position. A coordinate with no published value answers `FAILED` with `responseStatusCode` 2: store `null`.
- Ottawa–Gatineau, Campbellton and Hawkesbury: the estimates, GDP and census tables all give a "Quebec part" row, so the figures are for the Quebec part only (code 505, 330, 502).
- GDP exists only for the seven CMAs (the six entirely in Quebec plus the Quebec part of Ottawa–Gatineau). Granby, Saint-Hyacinthe, Rimouski and the other CAs have `null` Gold; this is a data limit, not a bug.
- The ISQ and Statistics Canada (36-10-0468-01) agree on the Quebec total (512.82 G$ in 2022) but not on the CMAs (2022: Montréal 281.1 vs 279.5 G$, Québec 56.2 vs 59.0, Sherbrooke 13.3 vs 11.2, Saguenay 9.5 vs 11.4). The ISQ is used because it is two years more recent, has industry detail and covers the regions; `statcan_gdp` was removed so the two methods are not mixed.
- The ISQ publishes finance, real estate and management of companies as one line (NAICS 52, 53, 55), so `gdp_by_industry` has 18 keys (`finance_real_estate`) against the 20 job keys. A cell the ISQ withholds ("X") is `null`; `gdp_undisclosed` is the total minus the published industries.
- The ISQ site refuses some scripted requests. The workbooks are at `https://statistique.quebec.ca/docs-ken/multimedia/pib-regional-ensemble-{ra,rmr}.xlsx` and download fine with `urllib`; found by reading the site's own code (its dynamic tables use `statistique.quebec.ca/pls/ken/ken411_data_explt_v2.*`, e.g. `p_retrn_header?p_id_tabl=2299`).

### Municipal portals explored (Montréal, Québec)
- Ville de Québec (35 datasets, Données Québec): addresses, trees, zoning, land use, canopy 2015/2020, building footprints, railways, boroughs, cycling network, flood zones. Nothing on population, income, rents or GDP.
- Ville de Montréal (390 datasets): municipal operations and urbanism (3D buildings, roads, parks, libraries, heritage buildings, cultural venues, commercial premises survey 2025, collisions, borough portraits from the 2021 census, a census custom order by "quartiers de référence en habitation"). Detail below the 10 km hex; the census content is the same Statistics Canada source at a finer scale.
- Verdict: neither fills the Quebec-wide gaps (income, rent, GDP of the AR). Useful later only for sub-city detail in the City View (borough portraits) and, if wanted, wonders (Montréal heritage and cultural venues; the Quebec heritage register covers the whole nation more consistently). Not integrated.
- Also listed by the ISQ on Données Québec and not yet checked: "Carte de couverture terrestre à haute résolution du Québec méridional, édition 2026" (GeoTIFF), a candidate for land cover in the populated south.
- Census 2021 counts are randomly rounded to multiples of 5 and small areas have unpublished sectors (`null` yields). The reference week (May 2021) was still under pandemic restrictions.
- "usd" stays the internal format id for dollars until the browser is localised; the values are Canadian dollars.
- Fields with no Quebec source yet (GDP by industry for agglomerations, rents of the three border cities, everything but population for the regions) are `null`; `median_income`, `home_value`, `median_rent` and `rent_burden` are filled for cities and the province. Still without data and hidden in the advisors: broadband subscriptions, the amenities index and mental health/loneliness (no Quebec equivalent found).
### Findings from the states and counties step
- Land cover: `https://datacube.services.geo.ca/ows/landcover` (WCS 1.1.1, `image/geotiff`, layers `landcover-2010/2015/2020`) answers with real class codes under nearest-neighbour resampling and takes a GridOffsets of 1000 m. The server snaps the box to its own grid (pixel size 1,016.67 m for a 60-pixel request), so positions always come from the GeoTIFF tags, never from the request. Verified on Montréal: downtown = 17 urban, the south-shore plain = 15 cropland, the St. Lawrence = 18 water.
- Region population: the 17 region estimates add up to 9,058,297 in 2025, the 98 MRC estimates to the same number, and the province table says 9,051,022 (0.08% apart: the tables are not revised together). Regions and MRCs are used as published.
- A region's census yield is the sum of its MRCs. A sector is `null` for the region if any MRC does not publish it (mostly NAICS 55 and 22, which no yield uses).
- ISQ region GDP adds up to the province: 571.02 G$ (2024).
- The Îles-de-la-Madeleine MRC (2401) originally owned no hex at 10 km (the islands cover less than half of any hex), so its `cell` was null and it could not be highlighted on the map. **Changed 2026-12-01:** `world.py` now gives every MRC without a hex the hex under most of its islands (here hex 15074, which holds 183 of the 197 km² of islands). That hex becomes land of the region Gaspésie–Îles-de-la-Madeleine with all 7 samples in the MRC, so the 12,883 people are on the map (5,721 land hexes), `counties.cell` is set, the 2 `check` WARN are gone, and the Cap-aux-Meules port and the airport of the islands are placed. Its density is people ÷ the whole hex (49,6/km², the islands' own is 68,8).
- Windows quirk fixed twice: `os.replace` can fail for a few milliseconds (WinError 5). `store.replace_file` now retries, and `fetch` and `package` use it. The staleness check read Python sources with the system code page; it now reads UTF-8.

## Final port notes (2026-11-26)

- **Lenses.** The ten Census 2021 tables are asked cell by cell through the WDS (`statcan_census_cd`): 98 MRC, 23 values each, `null` where unpublished. Members are found by English name; the census divisions are the children of the Quebec member in each table (`classificationCode` = CDUID). An MRC no sample hits was placed at the hex of its centre or lost if no land hex is within 8 rings (2401 was lost then: 12,883 people missing, 99.86 % placed; since 2026-12-01 it has its own hex, so 100 % are placed).
- **Median of medians.** A hex that mixes several MRC shows the population-weighted mean of their medians (age, income), an approximation. Nord-du-Québec is one MRC and covers a large share of the map.
- **Transport.** The Transports Québec WFS (`ws.mapserver.transports.gouv.qc.ca/swtq`, GeoJSON, EPSG:4326) gives roads (RTSS, 12,596 segments), rail (12,653), ports (188) and airports (239). There is no open traffic data: no tonnage, no passengers. Natural Earth roads/rail only cover the US in this project and were dropped.
- **Wonders.** Provincial parks come from the MELCCFP protected-areas registry (ArcGIS REST, layers 4, 3 and 18), heritage from Données Québec (declared sites, classified buildings). The hex's region can differ from the building's real region (a 10 km hex has one owner).
- **Resources.** The Canadian Wind Turbine Database (43 Quebec projects, 20 of 100 MW or more) and NRCan's critical-minerals layer (10 Quebec mines). The MERN mines API gives mines without coordinates; the SIGEOM file server was in maintenance. Hydro-Québec's open-data station list (Données Québec) has no capacity and is CC BY-NC (non-commercial), so it is not used; Wikidata has about four stations. Hydroelectric stations come from two other places instead: the installed MW of each station from the table on Hydro-Québec's own page (`hydroquebec_stations`, 62 stations, no coordinates; "© Hydro-Québec, all rights reserved", no open licence, used with attribution at the project owner's decision), and their positions from the dam repertoire of the Centre d'expertise hydrique du Québec (`cehq_dams`, a binary `.xls` read by `pipeline/core/xls.py`; its publisher warns the download is refreshed irregularly and not systematically validated). `HYDRO_SITES` in `pipeline/build/resources.py` links the two by hand (station name → dam number); a station is put at its main dam, which can be some km from the powerhouse, and Romaine-4 has no registered dam, so it is reported and not placed.
- **Districts.** 20 NAICS sectors, place of residence, Quebec as the reference; 30 of 32 cities get a type. The Port district needs a hex on or next to water.
- **Open-data gaps.** No trade flows (FAF5 has no Canadian equivalent by metro), no military installations or spending, no per-institution university data. The portal `open.canada.ca` answers scripted API calls with HTML unless the request has a browser-style `Accept` header, which `Source.download` sends.
- **Citizens.** Wired. Gaps: the place-of-birth table (98-10-0302) has only the census metropolitan areas, so the 25 agglomerations have no `birthplace` row; the education table without "parts" (98-10-0384) would have given the whole of Ottawa–Gatineau, so 98-10-0309 is used instead; Campbellton and Hawkesbury lose the rows with a suppressed small cell.
