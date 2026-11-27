"""Protected areas of Quebec (MELCCFP "Registre des aires protégées", Données Québec, CC-BY 4.0): national parks.

Three layers of the ministry's ArcGIS service: the national parks and park reserves of Quebec (Sépaq), the
Saguenay–St. Lawrence marine park, and the federal parks (Parks Canada, the National Capital Commission). Outlines are
asked already generalised (0.005°, about 500 m) because the map only needs which hexes a park covers.
"""

from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

BASE = "https://geo.environnement.gouv.qc.ca/donnees/rest/services/Biodiversite/Aires_protegees/MapServer"
LAYERS = {4: "parcs_nationaux_quebec", 3: "parc_marin", 18: "parcs_federaux"}


def _url(layer: int) -> str:
    return (f"{BASE}/{layer}/query?where=1%3D1&outFields=*&returnGeometry=true&outSR=4326&maxAllowableOffset=0.005"
            "&orderByFields=OBJECTID&f=geojson")


def outer_rings(geom: dict) -> list[list[tuple[float, float]]]:
    """Outer rings of a (Multi)Polygon, rounded to 4 decimals (holes are not needed to find the covered hexes)."""
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return [[(round(x, 4), round(y, 4)) for x, y, *_ in p[0]] for p in polys if p]


class MelccfpParks(Source):
    info = SourceInfo(
        id="melccfp_parks",
        title="Registre des aires protégées : parcs nationaux du Québec et du Canada",
        publisher="Ministère de l'Environnement, de la Lutte contre les changements climatiques, de la Faune et des Parcs",
        homepage="https://www.donneesquebec.ca/recherche/dataset/aires-protegees-au-quebec",
        license="Creative Commons Attribution 4.0 (CC-BY)",
        description="Parcs nationaux et réserves de parc national du Québec, parc marin du Saguenay–Saint-Laurent et "
        "parcs fédéraux situés au Québec, avec leur superficie légale en hectares, leur date de création et leur contour "
        "généralisé. Aucune donnée de fréquentation.",
        used_for=["Merveilles : parcs nationaux"],
    )

    def _name(self, layer: int) -> str:
        return f"{LAYERS[layer]}.geojson"

    def fetch(self, force=False):
        for layer in LAYERS:
            self.download(_url(layer), self._name(layer), force=force)

    def process(self):
        parks = []
        for layer in LAYERS:
            doc = json.loads((self.raw_dir / self._name(layer)).read_text(encoding="utf-8"))
            for f in doc["features"]:
                p, g = f["properties"], f.get("geometry")
                if not g:
                    continue
                parks.append({
                    "id": f"{layer}-{p['OBJECTID']}",
                    "name": p["TOPONYME"],
                    "designation": p["DESIGNOM"],
                    "group": p["DESIG_GR"],
                    "manager": p.get("RESPONSABL"),
                    "ha": p.get("HA_LEGAL"),
                    "created": p.get("DA_CREATIO"),
                    "federal": layer == 18,
                    "marine": layer == 3,
                    "rings": outer_rings(g),
                })
        print(f"    {len(parks)} parcs")
        return {"vintage": "Registre des aires protégées (MELCCFP)", "_files": [self._name(l) for l in LAYERS], "parks": parks}
