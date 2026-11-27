"""The game-concept → real-data mapping, in one place.

Each yield is defined once here and exported to the browser, so the UI and the
Almanac always describe exactly what was computed. Gold is GDP (Institut de la
statistique du Québec, CMAs only); the other yields count workers by industry where they live (Census 2021,
table 98-10-0594-01).

"""

from __future__ import annotations

import re

# Census 2021 industry sectors (NAICS 2017): key → (NAICS sector code as the source writes it, French label).
INDUSTRY_LINES = {
    "agriculture": ("11", "Agriculture, foresterie, pêche et chasse"),
    "mining": ("21", "Extraction minière, exploitation en carrière, pétrole et gaz"),
    "construction": ("23", "Construction"),
    "manufacturing": ("31-33", "Fabrication"),
    "wholesale": ("41", "Commerce de gros"),
    "retail": ("44-45", "Commerce de détail"),
    "transportation": ("48-49", "Transport et entreposage"),
    "utilities": ("22", "Services publics"),
    "information": ("51", "Information et industrie culturelle"),
    "finance": ("52", "Finance et assurances"),
    "real_estate": ("53", "Services immobiliers, location et location à bail"),
    "professional": ("54", "Services professionnels, scientifiques et techniques"),
    "management": ("55", "Gestion de sociétés et d'entreprises"),
    "admin": ("56", "Services administratifs, de soutien et de gestion des déchets"),
    "education": ("61", "Services d'enseignement"),
    "health": ("62", "Soins de santé et assistance sociale"),
    "arts": ("71", "Arts, spectacles et loisirs"),
    "accommodation": ("72", "Hébergement et services de restauration"),
    "other": ("81", "Autres services (sauf les administrations publiques)"),
    "public_admin": ("91", "Administrations publiques"),
}

# Industry lines of the ISQ regional GDP (isq_gdp.SECTOR_KEYS). The ISQ publishes finance, real estate and management of
# companies as one line, so unlike INDUSTRY_LINES there is no separate key for each.
GDP_INDUSTRIES: dict[str, str] = {
    "agriculture": "Agriculture, foresterie, pêche et chasse",
    "mining": "Extraction minière, exploitation en carrière, pétrole et gaz",
    "utilities": "Services publics",
    "construction": "Construction",
    "manufacturing": "Fabrication",
    "wholesale": "Commerce de gros",
    "retail": "Commerce de détail",
    "transportation": "Transport et entreposage",
    "information": "Information et industrie culturelle",
    "finance_real_estate": "Finance, assurances, services immobiliers, location et gestion de sociétés",
    "professional": "Services professionnels, scientifiques et techniques",
    "admin": "Services administratifs, de soutien et de gestion des déchets",
    "education": "Services d'enseignement",
    "health": "Soins de santé et assistance sociale",
    "arts": "Arts, spectacles et loisirs",
    "accommodation": "Hébergement et services de restauration",
    "other": "Autres services (sauf les administrations publiques)",
    "public_admin": "Administrations publiques",
}

YIELDS = [
    {
        "key": "food",
        "icon": "y-food",
        "emoji": "🌾",
        "label": "Nourriture",
        "color": "#7fbf3f",
        "unit": "workers",
        "industries": ["agriculture"],
        "description": "Personnes occupées en agriculture, foresterie, pêche et chasse, comptées là où elles habitent "
        "(Recensement de 2021, tableau 98-10-0594-01).",
    },
    {
        "key": "production",
        "icon": "y-production",
        "emoji": "⚙️",
        "label": "Production",
        "color": "#d9823b",
        "unit": "workers",
        "industries": ["manufacturing", "construction", "mining"],
        "description": "Personnes occupées en fabrication, construction et extraction minière (y compris pétrole et gaz), "
        "comptées là où elles habitent (Recensement de 2021).",
    },
    {
        "key": "gold",
        "icon": "y-gold",
        "emoji": "💰",
        "label": "Or",
        "color": "#f2c94c",
        "unit": "usd",
        "industries": [],
        "description": "Produit intérieur brut annuel aux prix de base et aux prix courants, en dollars canadiens, "
        "compté là où le travail est fait (Institut de la statistique du Québec, PIB régional par industrie). "
        "Publié seulement pour les sept régions métropolitaines de recensement (RMR) du Québec : les agglomérations "
        "(AR) n'ont pas de PIB, donc pas de rendement Or. La dernière année (2024) est une estimation de l'ISQ.",
    },
    {
        "key": "science",
        "icon": "y-science",
        "emoji": "🔬",
        "label": "Science",
        "color": "#4fa3e0",
        "unit": "workers",
        "industries": ["professional", "information"],
        "description": "Personnes occupées en services professionnels, scientifiques et techniques et dans le secteur de "
        "l'information et de la culture, comptées là où elles habitent (Recensement de 2021).",
    },
    {
        "key": "culture",
        "icon": "y-culture",
        "emoji": "🎭",
        "label": "Culture",
        "color": "#b07ce0",
        "unit": "workers",
        "industries": ["arts"],
        "description": "Personnes occupées en arts, spectacles et loisirs, comptées là où elles habitent (Recensement de 2021).",
    },
]


def industries(rec: dict) -> dict[str, int | None]:
    """Workers per industry from a census record {"sectors": {naics: count|None}}; None where the cell is not published."""
    sectors = rec.get("sectors") or {}
    return {key: sectors.get(code) for key, (code, _) in INDUSTRY_LINES.items()}


def economy(rec: dict, gdp: dict | None = None) -> dict:
    """Yields + economic profile for one census record, plus optional GDP.

    `rec` is {"employed", "unemployed", "sectors": {naics: count|None}, "population"}. `gdp` is
    {"total": cad|None, "year": int, "by_industry": {key: cad|None}|None, "undisclosed": cad|None}. Fields Quebec's
    sources do not carry (median income, rents, home values) are null, never 0.
    """
    jobs = industries(rec)
    gdp = gdp or {}
    yields = {}
    for y in YIELDS:
        if y["key"] == "gold":
            yields["gold"] = gdp.get("total")
        else:
            vals = [jobs[k] for k in y["industries"]]
            yields[y["key"]] = None if any(v is None for v in vals) else sum(vals)
    employed, unemployed = rec.get("employed"), rec.get("unemployed")
    labour = employed + unemployed if employed is not None and unemployed is not None else None
    return {
        "population": rec.get("population"),
        "yields": yields,
        "jobs": jobs,
        "employed": employed,
        "median_income": None,
        "median_rent": None,
        "home_value": None,
        "unemployment": round(unemployed / labour, 4) if labour else None,
        "rent_burden": None,
        "gdp": gdp.get("total"),
        "gdp_year": gdp.get("year"),
        "gdp_by_industry": gdp.get("by_industry"),
        "gdp_undisclosed": gdp.get("undisclosed"),
        "gdp_estimated": None,
    }
