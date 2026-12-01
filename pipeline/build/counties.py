"""Counties = the 98 MRCs and equivalent territories (census divisions): one row each for the Explorer table
(column-oriented).

For now the columns are population, land area, density, growth, employment and unemployment (2021 Census), the cities.json
id of the metro area the MRC belongs to, a representative hex, and land-cover shares (null until a land-cover source is
wired in), and the average standardized assessment of a single-dwelling residence (`home_value`, MAMH financial profile).
"""

from __future__ import annotations

import json
from collections import Counter

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from .cities import largest_ring, nearest_land, ring_centroid
from .coverage import CoverageMap, hex_counts
from .lenses import COUNTY_LENSES, FAITH_TRADITIONS, faith_dominant, faith_share
from .growth import rate

REQUIRES = ["_world", "statcan_boundaries", "statcan_population", "statcan_industry", "statcan_census_cd", "mamh_profil_financier",
            "msp_couverture_cellulaire", "cities.json"]
PRODUCES = ["counties.json"]

START_YEAR = 2021  # growth = population(latest) / population(2021) - 1
LAND = {  # output key → (world pct key, label, description)
    "forest": ("forest", "Forêt", "Part de la terre de la MRC couverte de forêt"),
    "crop": ("crop", "Terres cultivées", "Part de la terre de la MRC en cultures, foin et pâturages"),
    "pasture": ("pasture", "Pâturage", "Part de la terre de la MRC en pâturages ou en foin (non distinguée des terres cultivées dans la carte de RNCan : toujours nulle)"),
    "developed": ("developed", "Bâti", "Part de la terre de la MRC qui est aménagée (bâti, routes)"),
}
# Census columns shared with the lenses (same formulas): key → (field label, format, unit, higher_is, description).
CENSUS = {
    "median_age": ("Âge médian", "float", "années", "neutral", "Âge médian des habitants (Recensement de 2021, tableau 98-10-0022)."),
    "income": ("Revenu médian", "usd", "$ CA par ménage (2020)", "good",
               "Revenu total médian des ménages en 2020, avant impôt (Recensement de 2021, tableau 98-10-0057)."),
    "lowincome": ("Faible revenu", "pct", "de la population", "bad",
                  "Prévalence du faible revenu selon la MFR-ApI en 2020 (Recensement de 2021, tableau 98-10-0103)."),
    "bachelors": ("Diplômes universitaires", "pct", "des 25 à 64 ans", "good",
                  "Part des 25 à 64 ans titulaires d'un baccalauréat ou plus (Recensement de 2021, tableau 98-10-0387)."),
    "immigrants": ("Immigrants", "pct", "de la population", "neutral",
                   "Part des habitants qui sont immigrants (Recensement de 2021, tableau 98-10-0307)."),
    "french": ("Langue maternelle française", "pct", "de la population", "neutral",
               "Part des habitants dont le français est la seule langue maternelle (Recensement de 2021, tableau 98-10-0173)."),
    "homeownership": ("Propriétaires", "pct", "des ménages", "neutral",
                      "Ménages propriétaires de leur logement ÷ ménages privés (Recensement de 2021, tableau 98-10-0232)."),
}
LAND_NOTE = (", moyenne sur les échantillons d'hexagones qui tombent dans la MRC (Couverture terrestre du Canada de 2020, "
             "Ressources naturelles Canada). Nulle pour les MRC qu'aucun échantillon ne touche.")


def _field(key, label, fmt, unit, higher_is, source, description):
    return {"key": key, "label": label, "format": fmt, "unit": unit, "higher_is": higher_is,
            "source": source, "description": description}


def fields() -> list[dict]:
    out = [
        _field("geoid", "Code", "text", None, "neutral", "statcan_boundaries",
               "Code à 4 chiffres de la division de recensement (24 pour le Québec + numéro de la MRC)."),
        _field("name", "MRC", "text", None, "neutral", "statcan_boundaries",
               "Nom de la municipalité régionale de comté ou du territoire équivalent (agglomération, communauté "
               "maritime, territoire équivalent)."),
        _field("state", "Région", "text", None, "neutral", "statcan_boundaries",
               "Numéro officiel de la région administrative qui contient la MRC (01 à 17)."),
        _field("population", "Population", "int", "personnes", "neutral", "statcan_population",
               "Population estimée au 1er juillet de la dernière année disponible, limites de 2021 "
               "(Statistique Canada, tableau 17-10-0152-01)."),
        _field("land_km2", "Superficie terrestre", "km2", "km²", "neutral", "statcan_boundaries",
               "Superficie terrestre de la division de recensement (Recensement de 2021)."),
        _field("density", "Densité", "float", "personnes / km²", "neutral", "statcan_population",
               "Habitants par km² de terre : population estimée ÷ superficie terrestre."),
        _field("growth", "Croissance", "pct", "depuis 2021", "neutral", "statcan_population",
               "Population estimée de la dernière année ÷ population de 2021 − 1. Nulle si la variation dépasse 25 %."),
        _field("employed", "Personnes occupées", "int", "personnes", "neutral", "statcan_industry",
               "Personnes occupées de 15 ans et plus, comptées là où elles habitent (Recensement de 2021)."),
        _field("unemployment", "Taux de chômage", "pct", "de la population active", "bad", "statcan_industry",
               "Chômeurs ÷ (chômeurs + personnes occupées), semaine de référence de mai 2021 (Recensement de 2021, "
               "encore touchée par la pandémie)."),
    ]
    for key, (label, fmt, unit, higher, desc) in CENSUS.items():
        out.append(_field(key, label, fmt, unit, higher, "statcan_census_cd", desc + " Nulle si la cellule n'est pas publiée."))
    out.append(_field("home_value", "Valeur des maisons", "usd", "$ CA par résidence", "neutral", "mamh_profil_financier",
                      "Évaluation moyenne uniformisée des résidences d'un logement, condominiums inclus, d'après les rôles "
                      "d'évaluation foncière (Profil financier des municipalités, données de 2025). C'est une moyenne foncière, "
                      "qui accuse un retard sur le marché, non une valeur médiane. Pour une MRC sans valeur propre (ville-MRC), "
                      "moyenne de ses municipalités pondérée par la population."))
    out.append(_field("faith", "Foi", "float", "résidents sur 100", "neutral", "statcan_census_cd",
                      "Résidents sur 100 qui déclarent une religion (100 moins ceux qui n'en déclarent aucune), Recensement de 2021, "
                      "tableau 98-10-0354. Déclarer une religion n'est pas la pratiquer. Nulle si une cellule n'est pas publiée."))
    out.append(_field("faith_tradition", "Tradition dominante", "text", None, "neutral", "statcan_census_cd",
                      "Identifiant de la tradition religieuse la plus souvent déclarée dans la MRC (catholic, protestant, orthodox, "
                      "muslim, jewish, other, none); un nom dans la lentille « Tradition dominante ». Peut n'être qu'une pluralité."))
    out.append(_field("cellular", "Couverture cellulaire", "pct", "du territoire municipalisé", "good", "msp_couverture_cellulaire",
                      "Part du territoire municipalisé de la MRC où un appareil cellulaire peut être utilisé (couches de la "
                      "desserte 9-1-1 du ministère de la Sécurité publique, mesurée en superficie sur des points échantillonnés dans la MRC). "
                      "Nulle si aucun point échantillonné de la MRC n'est en territoire municipalisé."))
    for key, (_, label, desc) in LAND.items():
        out.append(_field(key, label, "pct", "part de la terre", "neutral", "nrcan_landcover", desc + LAND_NOTE))
    out.append(_field("cbsa", "Ville (RMR ou AR)", "text", None, "neutral", "statcan_boundaries",
                      "Identifiant, dans cities.json, de la RMR ou de l'AR qui couvre le plus d'hexagones de la MRC; "
                      "nul si aucune ville ne la touche."))
    out.append(_field("cell", "Hexagone", "int", None, "neutral", "statcan_boundaries",
                      "Un hexagone de terre représentatif : celui le plus proche du centre de la MRC (dans sa propre "
                      "région si possible). Permet de repérer sur la carte une MRC plus petite qu'un hexagone."))
    return out


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("statcan_boundaries")
    pop = load_interim("statcan_population")
    census = load_interim("statcan_industry")["divisions"]
    profile = load_interim("statcan_census_cd")["divisions"]
    housing = load_interim("mamh_profil_financier")["divisions"]
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    pct, cover = world.get("pct"), world.get("cover")
    proj, grid, owner = MapProjection(**world["projection"]), HexGrid(**world["grid"]), world["owner"]
    state_idx = {fips: k for k, fips in enumerate(world["states"])}
    abbr = {s["fips"]: s["abbr"] for s in bounds["states"]}
    meta = {c["geoid"]: c for c in bounds["counties"]}
    years = pop["years"]
    i_end, i_start = len(years) - 1, years.index(START_YEAR)

    # The city covering most of each MRC's hexes (a city's footprint is its hexes inside the CMA/CA outline).
    mrc_index = {g: k for k, g in enumerate(world["counties"])}
    cells_of: dict[int, Counter] = {}
    for city in cities:
        for cell in city["footprint"]:
            k = world["county"][cell]
            if k >= 0:
                cells_of.setdefault(k, Counter())[city["id"]] += 1

    # Land shares: mean of each sample's hex share, per MRC (null without land-cover data).
    land_sum = [Counter() for _ in world["counties"]]
    land_n = Counter()
    if pct and cover:
        for cell, s in enumerate(world["county_samples"]):
            if not s or not cover[cell] or owner[cell] < 0:
                continue
            for k in s:
                if k >= 0:
                    for key, (pk, _, _) in LAND.items():
                        if pct[pk][cell] is not None:  # unknown (pasture) is not a 0
                            land_n[k, key] += 1
                            land_sum[k][key] += pct[pk][cell]

    # Cellular coverage per MRC: covered ÷ known sample points over the MRC's hexes.
    cov_c, cov_k = hex_counts(world, CoverageMap(load_interim("msp_couverture_cellulaire")))
    cover_sum, known_sum = Counter(), Counter()
    for cell, k in enumerate(world["county"]):
        if k >= 0 and owner[cell] >= 0:
            cover_sum[k] += cov_c[cell]
            known_sum[k] += cov_k[cell]

    fs = fields()
    columns = [f["key"] for f in fs]
    rows, no_pop, no_cell = [], [], []
    for geoid in world["counties"]:
        k, m = mrc_index[geoid], meta[geoid]
        series = pop["divisions"].get(geoid, {}).get("pop")
        population = series[i_end] if series else None
        if population is None:
            no_pop.append(geoid)
        area = m["land_km2"]
        c = census.get(geoid) or {}
        labour = c["employed"] + c["unemployed"] if c.get("employed") is not None and c.get("unemployed") is not None else None
        # Representative hex: the one nearest the centre of the MRC's largest piece.
        lon, lat = ring_centroid(largest_ring(m["rings"]))
        x, y = proj(lon, lat)
        cell = nearest_land(grid, owner, max(grid.cell_at(x, y), 0), x, y, state_idx.get(m["state_fips"], -9))
        if cell < 0:
            no_cell.append(geoid)
        row = {
            "geoid": geoid, "name": m["name"], "state": abbr.get(m["state_fips"]),
            "population": population,
            "land_km2": round(area, 1) if area else None,
            "density": round(population / area, 1) if population is not None and area else None,
            "growth": rate(series[i_end], series[i_start]) if series else None,
            "employed": c.get("employed"),
            "unemployment": round(c["unemployed"] / labour, 4) if labour else None,
            **{key: _round(COUNTY_LENSES[key][0](profile.get(geoid, {}))) for key in CENSUS},
            "home_value": (housing.get(geoid) or {}).get("home_value"),
            "faith": faith_share(profile.get(geoid, {})),
            "faith_tradition": (lambda d: None if d is None else FAITH_TRADITIONS[d][0])(faith_dominant(profile.get(geoid, {}))),
            "cellular": round(cover_sum[k] / known_sum[k], 4) if known_sum[k] else None,
            **{key: (round(land_sum[k][key] / land_n[k, key] / 100, 4) if land_n[k, key] else None) for key in LAND},
            "cbsa": cells_of[k].most_common(1)[0][0] if k in cells_of else None,
            "cell": cell if cell >= 0 else None,
        }
        rows.append([row[col] for col in columns])

    write_web("counties.json", {"vintage": pop_vintage(pop), "fields": fs, "columns": columns, "rows": rows})
    in_city = sum(1 for r in rows if r[columns.index("cbsa")])
    print(f"    {len(rows)} MRC, {in_city} dans une ville de cities.json"
          + (f"; sans population : {', '.join(no_pop[:5])}" if no_pop else "")
          + (f"; sans hexagone : {', '.join(no_cell[:5])}" if no_cell else ""))


def _round(v):
    return None if v is None else round(v, 4 if v < 1 else 1)


def pop_vintage(pop: dict) -> str:
    return f"Estimations au 1er juillet {pop['years'][-1]}, limites de 2021; Recensement de 2021"
