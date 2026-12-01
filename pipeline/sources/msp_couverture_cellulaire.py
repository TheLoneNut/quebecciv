"""Couverture cellulaire de la desserte 9-1-1 (ministère de la Sécurité publique du Québec).

Two layers of the ministry's 9-1-1 service map, both municipal boundaries cut by the cellular networks' coverage:

* "Desserte 9-1-1 (couverture cellulaire)": the parts of each municipality where a cellular device can be used (one polygon
  per municipality that has some coverage);
* "Desserte des ententes": the parts of each municipality with **no** cellular coverage.

Together they are the municipal territory split into covered and uncovered. Unorganized territories and water belong to
neither layer, so they are unknown, not "uncovered". The polygons are in EPSG:32198 (Québec Lambert, metres); this source
fills them onto a one-kilometre grid so the builders do not read 435 MB of vertices each time. The layers are updated by the
ministry as the carriers report new coverage (each polygon carries its own `date_maj`).
"""

from __future__ import annotations

import json

from ..core.rasterize import fill, runs
from ..core.source import Source, SourceInfo

BASE = "https://geoegl.msp.gouv.qc.ca/apis/wss/911.fcgi?service=wfs&request=getfeature&version=1.1.0&typename={}&outputformat=geojson"
LAYERS = {"covered": ("msp_v_couverture_cellulaire_s", "couverture_cellulaire.geojson", 1),
          "uncovered": ("msp_desserte_mun_911", "desserte_entente.geojson", 2)}
PAGE = "https://www.donneesquebec.ca/recherche/fr/dataset/desserte-des-centres-d-urgences-9-1-1"
# The grid, in EPSG:32198 metres: it holds all of Quebec's municipalities with room to spare.
X0, Y0, CELL, W, H = -860000.0, 100000.0, 1000.0, 1680, 1090


def polygons(doc: dict) -> list[list[list[tuple[float, float]]]]:
    """The polygons of a GeoJSON FeatureCollection as [rings of (x, y)]; multipolygons are split."""
    out = []
    for f in doc.get("features", []):
        g = f.get("geometry") or {}
        if g.get("type") == "Polygon":
            out.append(g["coordinates"])
        elif g.get("type") == "MultiPolygon":
            out.extend(g["coordinates"])
    return out


class MspCouvertureCellulaire(Source):
    info = SourceInfo(
        id="msp_couverture_cellulaire",
        title="Desserte 9-1-1 : couverture cellulaire et desserte des ententes",
        publisher="Ministère de la Sécurité publique du Québec",
        homepage=PAGE,
        license="Attribution (CC-BY 4.0)",
        description="Territoire des municipalités du Québec découpé selon la couverture des réseaux cellulaires : les "
        "parties où un appareil cellulaire peut être utilisé, et celles qui n'ont aucune couverture. Les territoires non "
        "organisés et l'eau n'y figurent pas. Mis à jour par le ministère à mesure que les fournisseurs déclarent leur couverture.",
        used_for=["Lentille de la couverture cellulaire", "Couverture cellulaire par MRC"],
    )

    def fetch(self, force=False):
        for typename, name, _ in LAYERS.values():
            self.download(BASE.format(typename), name, force=force, headers={"Accept": "application/json,*/*"})

    def process(self):
        rows = None
        n_poly = {}
        for key, (_, name, value) in LAYERS.items():
            doc = json.loads((self.raw_dir / name).read_text(encoding="utf-8"))
            polys = polygons(doc)
            n_poly[key] = len(polys)
            rows = fill(polys, X0, Y0, CELL, W, H, value=value, rows=rows)
            del doc, polys
        covered = sum(r.count(1) for r in rows)
        uncovered = sum(r.count(2) for r in rows)
        if not covered or not uncovered:
            raise ValueError("the cellular coverage layers filled nothing: did the projection or the layout change?")
        print(f"    {n_poly['covered']} + {n_poly['uncovered']} polygones; {covered:,} km² couverts, {uncovered:,} km² sans couverture "
              f"({covered / (covered + uncovered):.1%} du territoire municipalisé)")
        return {"vintage": "Desserte 9-1-1, couche de couverture cellulaire du ministère de la Sécurité publique",
                "_files": [n for _, n, _ in LAYERS.values()],
                "grid": {"x0": X0, "y0": Y0, "cell": CELL, "w": W, "h": H, "crs": "EPSG:32198"},
                "runs": runs(rows)}
