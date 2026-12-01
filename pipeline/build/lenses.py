"""Lenses = per-hex map overlays built from the census divisions (MRC) and land cover.

Each hex is sampled at 7 points (see world.py). An MRC's population is spread over the hexes in proportion to how many of
all its sample points fall in each hex, so every MRC's people are counted exactly once. An MRC that no sample point hits
is added in full to the hex holding its centre, or to the nearest land hex if that centre lies on water; if there is none
within reach it is not placed. (Today there is none: world.py gives every MRC a hex, the Îles-de-la-Madeleine included,
so this is a safety net.) Density = people ÷ the hex's land area; every other
census lens is the mean of the MRC values in the hex, weighted by those people.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .cities import largest_ring, nearest_land, ring_centroid
from .coverage import CoverageMap, hex_counts

REQUIRES = ["_world", "statcan_boundaries", "statcan_population", "statcan_census_cd", "mamh_profil_financier", "msp_couverture_cellulaire"]
PRODUCES = ["lenses.json"]

SOURCE = "statcan_census_cd"

GROUPS = [
    {"id": "people", "name": "Population"},
    {"id": "language", "name": "Langue"},
    {"id": "prosperity", "name": "Prospérité"},
    {"id": "knowledge", "name": "Savoir"},
    {"id": "life", "name": "Vie quotidienne"},
    {"id": "faith", "name": "Religion"},
    {"id": "land", "name": "Territoire"},
]

DOMAIN_NOTE = (" Les couleurs couvrent du 2e au 98e centile des hexagones; les valeurs au-delà sont dessinées avec "
               "les couleurs des extrémités.")
ROUNDING = " Les comptes du recensement sont arrondis aléatoirement à un multiple de 5."


def ratio(rec: dict, num: list[str], den: str) -> float | None:
    """sum(rec[num]) / rec[den], or None if anything is missing or the denominator is 0."""
    d = rec.get(den)
    vals = [rec.get(k) for k in num]
    if not d or any(v is None for v in vals):
        return None
    return sum(vals) / d


def value(rec: dict, key: str, scale: float = 1.0) -> float | None:
    v = rec.get(key)
    return None if v is None else v * scale


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


# Census lenses: id → (how to compute the MRC value from its census record {"topic.measure": value}, lens metadata).
COUNTY_LENSES = {
    "median_age": (
        lambda r: value(r, "age.median_age"),
        {
            "group": "people", "name": "Âge médian", "icon": "l-age", "emoji": "🎂",
            "unit": "années", "format": "years", "scale": "linear", "higher_is": "neutral",
            "ramp": ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"],
            "description": "Âge médian des habitants des MRC de chaque hexagone (Recensement de 2021, tableau 98-10-0022). "
            "Un hexagone qui mêle plusieurs MRC montre la moyenne de leurs médianes pondérée par la population, "
            "une approximation de la vraie médiane.",
        },
    ),
    "immigrants": (
        lambda r: ratio(r, ["immigration.immigrants"], "immigration.total"),
        {
            "group": "people", "name": "Immigrants", "icon": "l-foreign-born", "emoji": "🌍",
            "unit": "part des habitants nés à l'étranger et immigrants reçus", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"],
            "description": "Part des habitants des ménages privés qui sont immigrants, c'est-à-dire qui sont ou ont été "
            "résidents permanents (Recensement de 2021, tableau 98-10-0307)." + ROUNDING,
        },
    ),
    "visible_minority": (
        lambda r: ratio(r, ["visible_minority.minority"], "visible_minority.total"),
        {
            "group": "people", "name": "Minorités visibles", "icon": "l-people", "emoji": "🧑‍🤝‍🧑",
            "unit": "part de la population des ménages privés", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#0b0b1f", "#2a2470", "#5a3fa0", "#a35bb8", "#e68fa8", "#fde0c8"],
            "description": "Part des habitants qui font partie d'une minorité visible au sens de la Loi sur l'équité en "
            "matière d'emploi (Recensement de 2021, tableau 98-10-0352)." + ROUNDING,
        },
    ),
    "indigenous": (
        lambda r: ratio(r, ["indigenous.indigenous"], "indigenous.total"),
        {
            "group": "people", "name": "Autochtones", "icon": "l-people", "emoji": "🪶",
            "unit": "part de la population des ménages privés", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#0d1f14", "#1b4d3a", "#2f7d5f", "#6ab48a", "#b9dc9c", "#f7f3c2"],
            "description": "Part des habitants qui ont une identité autochtone : Premières Nations, Métis ou Inuit "
            "(Recensement de 2021, tableau 98-10-0293). Des réserves et des établissements n'ont pas participé au "
            "recensement; leurs habitants ne sont pas comptés." + ROUNDING,
        },
    ),
    "french": (
        lambda r: ratio(r, ["language.french"], "language.total"),
        {
            "group": "language", "name": "Français", "icon": "l-people", "emoji": "⚜️",
            "unit": "part dont le français est la langue maternelle", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#0a1530", "#12326b", "#1f5fb0", "#4f93d9", "#a4c9ee", "#eef5ff"],
            "description": "Part des habitants dont le français est la seule langue maternelle (Recensement de 2021, "
            "tableau 98-10-0173). Les réponses multiples ne sont pas comptées." + ROUNDING,
        },
    ),
    "english": (
        lambda r: ratio(r, ["language.english"], "language.total"),
        {
            "group": "language", "name": "Anglais", "icon": "l-people", "emoji": "🇨🇦",
            "unit": "part dont l'anglais est la langue maternelle", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#2a0a0d", "#5e1620", "#962433", "#cc4a50", "#ee9a8a", "#fde5d8"],
            "description": "Part des habitants dont l'anglais est la seule langue maternelle (Recensement de 2021, "
            "tableau 98-10-0173). Les réponses multiples ne sont pas comptées." + ROUNDING,
        },
    ),
    "bilingual": (
        lambda r: ratio(r, ["language.bilingual"], "language.total"),
        {
            "group": "language", "name": "Bilinguisme", "icon": "l-people", "emoji": "🗣️",
            "unit": "part qui connaît le français et l'anglais", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"],
            "description": "Part des habitants qui peuvent soutenir une conversation dans les deux langues officielles "
            "(Recensement de 2021, tableau 98-10-0173)." + ROUNDING,
        },
    ),
    "income": (
        lambda r: value(r, "income.median_income"),
        {
            "group": "prosperity", "name": "Revenu", "icon": "l-income", "emoji": "💵",
            "unit": "revenu total médian des ménages, $ CA (2020)", "format": "usd", "scale": "linear",
            "higher_is": "good",
            "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
            "description": "Revenu total médian des ménages en 2020, avant impôt, prestations de la PCU et autres "
            "mesures de soutien de la pandémie comprises, pondéré par la population (Recensement de 2021, "
            "tableau 98-10-0057).",
        },
    ),
    "lowincome": (
        lambda r: value(r, "lowincome.prevalence", 0.01),
        {
            "group": "prosperity", "name": "Faible revenu", "icon": "l-poverty", "emoji": "🥣",
            "unit": "part de la population sous la mesure de faible revenu", "format": "pct", "scale": "linear",
            "higher_is": "bad",
            "ramp": ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"],
            "description": "Prévalence du faible revenu selon la mesure de faible revenu après impôt (MFR-ApI) en 2020 : "
            "part des personnes dont le revenu du ménage, rajusté selon sa taille, est sous la moitié du revenu "
            "médian (Recensement de 2021, tableau 98-10-0103). Les prestations de la pandémie la font baisser.",
        },
    ),
    "bachelors": (
        lambda r: ratio(r, ["education.bachelor"], "education.total"),
        {
            "group": "knowledge", "name": "Diplômes", "icon": "l-degrees", "emoji": "🎓",
            "unit": "adultes de 25 à 64 ans titulaires d'un baccalauréat ou plus", "format": "pct", "scale": "linear",
            "higher_is": "good",
            "ramp": ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"],
            "description": "Part des 25 à 64 ans dont le plus haut diplôme est un baccalauréat, une maîtrise, un diplôme "
            "professionnel ou un doctorat (Recensement de 2021, tableau 98-10-0387)." + ROUNDING,
        },
    ),
    "homeownership": (
        lambda r: ratio(r, ["tenure.owner"], "tenure.total"),
        {
            "group": "life", "name": "Propriétaires", "icon": "l-homeownership", "emoji": "🔑",
            "unit": "ménages propriétaires de leur logement", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#1c1a05", "#45410f", "#76701d", "#a8a033", "#d4ce62", "#f8f6c4"],
            "description": "Taux de propriété : ménages propriétaires ÷ ménages privés (Recensement de 2021, "
            "tableau 98-10-0232)." + ROUNDING,
        },
    ),
    "catholic": (
        lambda r: ratio(r, ["religion.catholic"], "religion.total"),
        {
            "group": "faith", "name": "Catholiques", "icon": "l-faith", "emoji": "⛪",
            "unit": "part des habitants de religion catholique", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#1a1033", "#3d2466", "#6b3d8f", "#a5649c", "#d99a8f", "#f7dca0"],
            "description": "Part des habitants qui déclarent une religion catholique (romaine, orthodoxe ou autre) "
            "(Recensement de 2021, tableau 98-10-0354). Déclarer une religion n'est pas la pratiquer." + ROUNDING,
        },
    ),
    "no_religion": (
        lambda r: ratio(r, ["religion.none"], "religion.total"),
        {
            "group": "faith", "name": "Sans religion", "icon": "l-faith-tradition", "emoji": "🌐",
            "unit": "part sans appartenance religieuse", "format": "pct", "scale": "linear",
            "higher_is": "neutral",
            "ramp": ["#0d1a1f", "#1b3d4a", "#2f6b78", "#5fa1a3", "#a6d1c4", "#eef8e8"],
            "description": "Part des habitants qui ne déclarent aucune religion ou qui ont une perspective laïque "
            "(Recensement de 2021, tableau 98-10-0354)." + ROUNDING,
        },
    ),
}

# The home value lens: MAMH's average standardized assessment of a single-dwelling residence, per MRC (not a census topic).
HOME_LENS = {
    "group": "prosperity", "name": "Valeur des logements", "icon": "l-home", "emoji": "🏠",
    "unit": "évaluation moyenne d'une résidence d'un logement, $ CA", "format": "usd", "scale": "linear",
    "higher_is": "neutral",
    "ramp": ["#0b1d33", "#1a4a6b", "#2f7f8a", "#6fb58f", "#c9d97a", "#fff1b0"],
    "description": "Évaluation moyenne uniformisée des résidences d'un logement, condominiums inclus, d'après les rôles "
    "d'évaluation foncière (Profil financier des municipalités, MAMH, données de 2025). C'est une moyenne foncière, qui "
    "accuse un retard sur le marché (les rôles sont révisés tous les trois ans), et non une valeur médiane.",
}

# Faith lenses (Census 2021 religion, table 98-10-0354). `faith` = residents who report a religion, per 100 residents; the
# tradition lens colours each hex by the most reported tradition of its dominant MRC. Declaring a religion is not practising it.
FAITH_TRADITIONS = [  # (id, name, colour, [religion measures it adds up], measures it subtracts)
    ("catholic", "Catholique", "#c9a45c", ["catholic"], []),
    ("protestant", "Protestante et autres chrétiennes", "#5f9ac4", ["christian"], ["catholic", "orthodox"]),
    ("orthodox", "Chrétienne orthodoxe", "#9a7bc9", ["orthodox"], []),
    ("muslim", "Musulmane", "#4fa088", ["muslim"], []),
    ("jewish", "Juive", "#d0708a", ["jewish"], []),
    ("other", "Autres religions et spiritualités", "#e0884a", ["buddhist", "hindu", "sikh", "traditional", "other"], []),
    ("none", "Sans religion", "#7a8696", ["none"], []),
]
FAITH_NOTE = ("Le Recensement demande la religion que la personne déclare, non sa pratique : déclarer une religion n'est pas "
              "la pratiquer, et les réponses sont celles de 2021.")


def faith_counts(rec: dict) -> dict[str, float] | None:
    """{tradition id: residents} for one MRC's census record. The census withholds the small groups of a small MRC: a withheld
    cell counts as 0 here (it is too small to be the dominant tradition); None when the total, Catholics or no-religion cells
    are themselves missing."""
    if any(rec.get(f"religion.{m}") is None for m in ("total", "catholic", "none")):
        return None
    get = lambda m: rec.get(f"religion.{m}") or 0  # noqa: E731
    return {tid: sum(get(m) for m in plus) - sum(get(m) for m in minus) for tid, _, _, plus, minus in FAITH_TRADITIONS}


def faith_share(rec: dict) -> float | None:
    """Residents per 100 who report a religion (100 - those with none), or None."""
    total, none = rec.get("religion.total"), rec.get("religion.none")
    return None if not total or none is None else round(100 * (1 - none / total), 1)


def faith_dominant(rec: dict) -> int | None:
    """Index in FAITH_TRADITIONS of the most reported tradition, or None."""
    counts = faith_counts(rec)
    if not counts:
        return None
    best = max(range(len(FAITH_TRADITIONS)), key=lambda k: counts[FAITH_TRADITIONS[k][0]])
    return best


# Cellular coverage: the share of a hex's municipal territory where a cellular device can be used (9-1-1 layers of the MSP).
CELLULAR_LENS = {
    "group": "life", "name": "Couverture cellulaire", "icon": "l-broadband", "emoji": "📶",
    "unit": "part du territoire municipalisé couverte par un réseau cellulaire", "format": "pct", "scale": "linear",
    "higher_is": "good", "sparse": True,
    "ramp": ["#1a0d2e", "#3d2466", "#2f5fa0", "#3fa0b0", "#8fd6a0", "#f2f7b0"],
    "description": "Part du territoire des municipalités où un appareil cellulaire peut être utilisé, d'après les couches de la "
    "desserte 9-1-1 du ministère de la Sécurité publique (couverture déclarée par les fournisseurs, tous réseaux confondus; "
    "mesurée en superficie, non en population). Les territoires non organisés et l'eau n'y figurent pas : leurs hexagones "
    "restent sans données, jamais à zéro.",
}

# Land lenses from the world builder's per-hex land-cover shares (NRCan), 0..100 → 0..1.
LAND_LENSES = {
    "forest": (
        ["forest"],
        {
            "name": "Forêt", "icon": "l-forest", "emoji": "🌲",
            "ramp": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
            "description": "Part de la terre de l'hexagone couverte de forêt de feuillus, de conifères ou mixte "
            "(Couverture terrestre du Canada de 2020, Ressources naturelles Canada).",
        },
    ),
    "farmland": (
        ["crop"],
        {
            "name": "Terres agricoles", "icon": "l-farmland", "emoji": "🚜",
            "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
            "description": "Part de la terre de l'hexagone en terres cultivées, y compris le foin et les pâturages "
            "(Couverture terrestre du Canada de 2020, Ressources naturelles Canada : une seule classe).",
        },
    ),
    "developed": (
        ["developed"],
        {
            "name": "Bâti", "icon": "l-developed", "emoji": "🏙️",
            "ramp": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
            "description": "Part de la terre de l'hexagone qui est aménagée : bâti, routes et autres surfaces "
            "imperméables (Couverture terrestre du Canada de 2020, Ressources naturelles Canada).",
        },
    ),
}


def census_keys() -> set[str]:
    """Every 'topic.measure' key the census lenses read (checked against the source's TOPICS in the tests)."""
    import inspect
    import re

    return {k for f, _ in COUNTY_LENSES.values() for k in re.findall(r'"([a-z_]+\.[a-z_]+)"', inspect.getsource(f))}


def spread(weights: list, cvals: list, digits: int) -> list:
    """Population-weighted mean of the MRC values over each hex's parts (None where no part has a value)."""
    out = [None] * len(weights)
    for i, parts in enumerate(weights):
        vals = [(cvals[k], p) for k, p in parts if cvals[k] is not None]
        wsum = sum(p for _, p in vals)
        if wsum:
            out[i] = round(sum(v * p for v, p in vals) / wsum, digits)
    return out


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("statcan_boundaries")
    pop = load_interim("statcan_population")
    census_payload = load_interim_payload("statcan_census_cd")
    census = census_payload["data"]["divisions"]
    housing = load_interim("mamh_profil_financier")["divisions"]
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    samples = world["county_samples"]
    hex_area = 1.5 * math.sqrt(3) * grid.radius**2
    state_index = {fips: i for i, fips in enumerate(world["states"])}
    meta = {c["geoid"]: c for c in bounds["counties"]}

    total_hits = Counter(k for s in samples for k in s if k >= 0)

    county = []  # aligned with world["counties"]
    for geoid in world["counties"]:
        series = pop["divisions"].get(geoid, {}).get("pop")
        population = series[-1] if series else None
        rec = census.get(geoid, {})
        county.append(
            {"geoid": geoid, "pop": population, **{lid: f(rec) for lid, (f, _) in COUNTY_LENSES.items()}}
            if population
            else None
        )

    # Unsampled MRC go to the hex holding their centre (moved onto land if needed).
    small_by_cell: dict[int, list[int]] = {}
    moved, lost = [], []
    for k, c in enumerate(county):
        if not c or total_hits[k]:
            continue
        m = meta[c["geoid"]]
        x, y = proj(*ring_centroid(largest_ring(m["rings"])))
        cell = grid.cell_at(x, y)
        if cell < 0 or not samples[cell]:
            cell = nearest_land(grid, owner, max(cell, 0), x, y, state_index.get(m["state_fips"], -1))
            if cell >= 0:
                moved.append(m["name"])
        if cell < 0:
            lost.append(m["name"])
            continue
        small_by_cell.setdefault(cell, []).append(k)

    weights: list[list[tuple[int, float]]] = [[] for _ in range(grid.size)]
    density = [None] * grid.size
    for i, s in enumerate(samples):
        if not s:
            continue
        parts = [(k, county[k]["pop"] * hits / total_hits[k]) for k, hits in Counter(x for x in s if x >= 0).items() if county[k]]
        parts += [(k, county[k]["pop"]) for k in small_by_cell.get(i, [])]
        land = sum(1 for x in s if x >= 0) or 1  # a hex whose samples all miss MRC still counts its centre
        weights[i] = parts
        if parts:
            density[i] = round(sum(p for _, p in parts) / (hex_area * land / len(s)), 2)

    total_counties = sum(c["pop"] for c in county if c)
    total_hexes = sum(p for parts in weights for _, p in parts)
    print(f"    population on hexes {total_hexes:,.0f} of {total_counties:,.0f} ({total_hexes / total_counties:.4%})")
    if moved:
        print(f"    {len(moved)} unsampled MRC moved: {', '.join(moved)}")
    if lost:
        print(f"    {len(lost)} MRC not placed: {', '.join(lost)}")

    lenses = [
        {
            "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
            "unit": "personnes / km²", "format": "int", "scale": "log",
            "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"], "higher_is": "neutral",
            "source": "statcan_population",
            "description": "Habitants par km² de terre. La population estimée de chaque MRC (Statistique Canada, "
            "tableau 17-10-0152-01) est répartie sur ses hexagones selon la part de la MRC que couvre chacun.",
            "values": density,
        }
    ]
    for lid, (_, m) in COUNTY_LENSES.items():
        digits = 4 if m["format"] == "pct" else 1
        vals = spread(weights, [c[lid] if c else None for c in county], digits)
        if m["format"] == "usd":
            vals = [None if v is None else round(v) for v in vals]
        lenses.append({"id": lid, **m, "source": SOURCE, "values": vals})

    home = spread(weights, [(housing.get(c["geoid"]) or {}).get("home_value") if c else None for c in county], 0)
    lenses.append({"id": "home", **HOME_LENS, "source": "mamh_profil_financier", "values": [None if v is None else round(v) for v in home]})

    # Faith: the share by hex like the census lenses, and the dominant tradition of the hex's biggest MRC part.
    faith = spread(weights, [faith_share(census.get(c["geoid"], {})) if c else None for c in county], 1)
    lenses.append({"id": "faith", "group": "faith", "name": "Foi", "icon": "l-faith", "emoji": "⛪",
                   "unit": "résidents sur 100 qui déclarent une religion", "format": "float", "scale": "linear", "higher_is": "neutral",
                   "ramp": ["#0d1a1f", "#2a3d52", "#4a6b8f", "#8a9ab8", "#d4b878", "#f7e6b0"], "source": SOURCE,
                   "note": FAITH_NOTE, "description": "Part des habitants qui déclarent une religion (100 moins ceux qui n'en déclarent aucune ou ont une "
                   "perspective laïque) (Recensement de 2021, tableau 98-10-0354)." + ROUNDING, "values": faith})
    dominant = []
    for parts in weights:
        best = max(((p, k) for k, p in parts if county[k] and faith_dominant(census.get(county[k]["geoid"], {})) is not None), default=None)
        dominant.append(None if best is None else faith_dominant(census.get(county[best[1]]["geoid"], {})))
    lenses.append({"id": "faith_tradition", "group": "faith", "name": "Tradition dominante", "icon": "l-faith-tradition", "emoji": "🕊️",
                   "unit": "tradition la plus déclarée", "format": "category", "scale": "linear", "higher_is": "neutral",
                   "ramp": [t[2] for t in FAITH_TRADITIONS], "source": SOURCE, "note": FAITH_NOTE,
                   "categories": [{"id": t[0], "name": t[1], "color": t[2]} for t in FAITH_TRADITIONS],
                   "description": "Tradition religieuse la plus souvent déclarée dans la MRC qui pèse le plus sur l'hexagone (Recensement de 2021, "
                   "tableau 98-10-0354). La plus importante peut n'être qu'une pluralité.", "values": dominant})

    covered, known = hex_counts(world, CoverageMap(load_interim("msp_couverture_cellulaire")))
    lenses.append({"id": "cellular", **CELLULAR_LENS, "source": "msp_couverture_cellulaire",
                   "values": [round(c / k, 3) if k else None for c, k in zip(covered, known)]})

    pct = world.get("pct")
    if pct:
        cover = world.get("cover") or [1] * grid.size  # cover 0 = no land-cover samples: no data, not 0%
        for lid, (keys, m) in LAND_LENSES.items():
            values = [
                round(sum(pct[k][i] for k in keys) / 100, 2) if owner[i] >= 0 and cover[i] else None
                for i in range(grid.size)
            ]
            lenses.append(
                {
                    "id": lid, "group": "land", **m, "unit": "part de la terre", "format": "pct",
                    "scale": "linear", "higher_is": "neutral", "source": "nrcan_landcover", "values": values,
                }
            )
    else:
        print("    _world has no land-cover shares (pct) yet: land lenses skipped")

    for lens in lenses:
        if lens["format"] == "category":  # values are indices into the categories: the domain is their range
            lens["domain"] = [0, len(lens["categories"]) - 1]
            continue
        lens["domain"] = percentile_domain(lens["values"], lens["scale"] == "log")
        lens["description"] += DOMAIN_NOTE

    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    write_web("lenses.json", {"vintage": census_payload["vintage"] or "Recensement de 2021", "groups": groups, "lenses": lenses})


def check(web_dir) -> list[tuple[str, str]]:
    """Every expected lens is present, in range, and covers most land hexes (pipeline.check validates the general shape)."""
    import json
    from pathlib import Path

    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json absent (pipeline.check le signale)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    by_id = {l.get("id"): l for l in doc.get("lenses", []) if isinstance(l, dict)}
    out = []
    expect = ["density", *COUNTY_LENSES, "home", "faith", "faith_tradition", "cellular", *LAND_LENSES]
    land = max((sum(1 for v in l.get("values", []) if v is not None) for l in by_id.values()), default=0)
    for lid in expect:
        lens = by_id.get(lid)
        if lens is None:
            out.append(("NOTE", f"lentille {lid} non construite"))
            continue
        nums = sorted(v for v in lens.get("values", []) if v is not None)
        if not nums:
            out.append(("FAIL", f"lentille {lid}: aucune valeur"))
            continue
        if lens.get("format") == "pct" and (nums[0] < 0 or nums[-1] > 1):
            out.append(("FAIL", f"lentille {lid}: part hors de 0..1 ({nums[0]}…{nums[-1]})"))
            continue
        status = "PASS" if lens.get("sparse") or len(nums) >= 0.9 * land else "WARN"
        out.append((status, f"lentille {lid}: {len(nums)} hexagones, médiane {nums[len(nums) // 2]}, de {nums[0]} à {nums[-1]}"))
    return out
