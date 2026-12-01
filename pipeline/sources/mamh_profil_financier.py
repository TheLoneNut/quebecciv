"""Profil financier des municipalités locales (ministère des Affaires municipales et de l'Habitation du Québec).

The financial profile carries, for every local municipality and for each MRC (and the province), the average standardized
assessment of a single-dwelling residence (condominiums included): the municipal assessment roll's value for the property,
brought to market value by the ministry's standardization factor. It is an assessed (taxable) value, an average, and the
rolls are revised on a three-year cycle, so it lags the market. It is not the Census's median value of dwellings.

The ministry's MRC file leaves out the 11 territories that are one municipality or an urban agglomeration without an MRC
(Montréal, Québec, Laval, Longueuil, Gatineau, Sherbrooke...): those are rebuilt from their municipalities, weighted by
population. A division's code is "24" + the first two digits of its municipalities' codes (66023 Montréal → 2466).
"""

from __future__ import annotations

import csv
import io
import re

from ..core.source import Source, SourceInfo

EDITION, YEAR = "2024-2025", 2025  # the profile edition, and the fiscal year its data describe
BASE = "https://mamh.gouv.qc.ca/fichiersdonneesouvertes/"
FILES = {"municipal": f"PF-{EDITION}.csv", "mrc": f"PF-{EDITION}-MRC.csv", "province": f"PF-{EDITION}-Prov.csv"}
PAGE = "https://www.donneesquebec.ca/recherche/fr/dataset/profil-financier-des-municipalites-locales"
HOME_MUNICIPAL, HOME_MRC = "FIALX02009", "FIALC02009"  # "Évaluation moyenne uniformisée des résidences d'un logement (incluant les condominiums)"


def _rows(text: str, need: list[str]) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    missing = [c for c in need if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"the financial profile lost columns {missing}: did the layout change?")
    return list(reader)


def _num(s) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None  # blank: unknown, never 0


def parse_municipal(text: str) -> list[dict]:
    """[{code, name, mrc, population, home_value}] for every municipality of the file."""
    return [{"code": r["cod_geo"].strip(), "name": r["nom_organisme"].strip(), "mrc": r["cod_mrc"].strip() or None,
             "population": _num(r["population"]), "home_value": _num(r[HOME_MUNICIPAL])}
            for r in _rows(text, ["cod_geo", "nom_organisme", "cod_mrc", "population", HOME_MUNICIPAL])]


def parse_mrc(text: str) -> dict[str, float | None]:
    """{division id: value}: "AR020" (MRC code 020) → "2402"."""
    out = {}
    for r in _rows(text, ["cod_mrc", HOME_MRC]):
        digits = re.sub(r"\D", "", r["cod_mrc"])
        if len(digits) >= 2:
            out["24" + digits[:2]] = _num(r[HOME_MRC])
    return out


def parse_province(text: str) -> float | None:
    rows = _rows(text, [HOME_MRC])
    return _num(rows[0][HOME_MRC]) if rows else None


def divisions(municipal: list[dict], mrc: dict[str, float | None]) -> dict[str, dict]:
    """{division id: {"home_value", "from"}}: the ministry's MRC value, else the municipalities' mean weighted by population."""
    out = {g: {"home_value": None if v is None else int(round(v)), "from": "mrc"} for g, v in mrc.items()}
    by_div: dict[str, list[tuple[float, float]]] = {}
    for m in municipal:
        if m["mrc"] or m["home_value"] is None or not m["population"] or not m["code"]:
            continue
        by_div.setdefault("24" + m["code"][:2], []).append((m["home_value"], m["population"]))
    for g, vals in by_div.items():
        if g not in out:
            out[g] = {"home_value": int(round(sum(v * w for v, w in vals) / sum(w for _, w in vals))), "from": "municipalities"}
    return dict(sorted(out.items()))


class MamhProfilFinancier(Source):
    info = SourceInfo(
        id="mamh_profil_financier",
        title=f"Profil financier des municipalités locales, {EDITION}",
        publisher="Ministère des Affaires municipales et de l'Habitation du Québec",
        homepage=PAGE,
        license="Attribution (CC-BY 4.0)",
        description="Évaluation moyenne uniformisée des résidences d'un logement (condominiums inclus) de chaque "
        "municipalité et de chaque MRC, d'après les rôles d'évaluation foncière. C'est une valeur foncière moyenne, "
        "révisée selon le cycle des rôles : elle accuse un retard sur le marché et n'est pas une valeur médiane.",
        used_for=["Valeur des logements (MRC, villes, Québec)", "Lentille de la valeur des logements"],
    )

    def fetch(self, force=False):
        for name in FILES.values():
            self.download(BASE + name, name, force=force)

    def process(self):
        text = {k: (self.raw_dir / n).read_text(encoding="utf-8-sig") for k, n in FILES.items()}
        div = divisions(parse_municipal(text["municipal"]), parse_mrc(text["mrc"]))
        province = parse_province(text["province"])
        if not div or province is None:
            raise ValueError("no home values in the financial profile")
        print(f"    {len(div)} divisions ({sum(1 for d in div.values() if d['from'] == 'municipalities')} reconstituées), "
              f"Québec {province:,.0f} $")
        return {"vintage": f"Profil financier {EDITION} (données de {YEAR})", "year": YEAR, "_files": list(FILES.values()),
                "divisions": div, "province": int(round(province))}
