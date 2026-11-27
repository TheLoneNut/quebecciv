"""Heritage of Quebec (Ministère de la Culture et des Communications, Données Québec, CC-BY 4.0).

Declared heritage sites (the government's highest protection for an area: outlines and a point each) and heritage
buildings classified by the minister (a point each). Both come from the Répertoire du patrimoine culturel du Québec;
`url_rpcq` links each record to its page there.
"""

from __future__ import annotations

import json

from ..core.source import Source, SourceInfo
from .melccfp_parks import outer_rings

BASE = "https://www.donneesquebec.ca/recherche/dataset/"
FILES = {
    "sites_declares_pg.geojson": BASE + "b35078ae-f1a6-4f9a-a9d2-b00244ae1e84/resource/059897d4-f927-4c30-b345-bf6810f2d00f/download/sites_declares_pg.geojson",
    "sites_declares_pt.geojson": BASE + "b35078ae-f1a6-4f9a-a9d2-b00244ae1e84/resource/9951a557-f67d-4d0e-a757-8f96757ad0f2/download/sites_declares_pt.geojson",
    "immeubles_classes_pt.geojson": BASE + "33a72ee0-4af3-4d76-8a13-0338e10cdaeb/resource/cd95b3d9-f117-41c2-9e5e-42435584c3a0/download/immeubles_classes_pt.geojson",
}


def _doc(path):
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def _point(geom):
    c = geom["coordinates"]
    while isinstance(c[0], list):
        c = c[0]
    return c[0], c[1]


class McccHeritage(Source):
    info = SourceInfo(
        id="mcc_heritage",
        title="Répertoire du patrimoine culturel du Québec : sites déclarés et immeubles classés",
        publisher="Ministère de la Culture et des Communications du Québec",
        homepage="https://www.donneesquebec.ca/recherche/dataset/sites-patrimoniaux-declares-par-le-gouvernement-du-quebec",
        license="Creative Commons Attribution 4.0 (CC-BY)",
        description="Sites patrimoniaux déclarés par le gouvernement du Québec (contour et point) et immeubles "
        "patrimoniaux classés par la ministre, avec leur municipalité, leur région administrative et la date du statut "
        "juridique.",
        used_for=["Merveilles : sites patrimoniaux et immeubles classés"],
    )

    def fetch(self, force=False):
        for name, url in FILES.items():
            self.download(url, name, force=force)

    def process(self):
        outlines = {}
        for f in _doc(self.raw_dir / "sites_declares_pg.geojson"):
            if f.get("geometry"):
                outlines[f["properties"]["bien_id"]] = outer_rings(f["geometry"])
        sites = []
        for f in _doc(self.raw_dir / "sites_declares_pt.geojson"):
            p = f["properties"]
            lon, lat = _point(f["geometry"])
            sites.append({"id": p["bien_id"], "name": p["nom_bien"], "url": p["url_rpcq"], "municipality": p["municipalite"],
                          "region": p["region_admin"], "date": p["date_attri_stat_jurid_princ"], "lon": lon, "lat": lat,
                          "rings": outlines.get(p["bien_id"])})
        buildings = []
        for f in _doc(self.raw_dir / "immeubles_classes_pt.geojson"):
            p = f["properties"]
            lon, lat = _point(f["geometry"])
            buildings.append({"id": p["bien_id"], "name": p["nom_bien"], "url": p["url_rpcq"],
                              "municipality": p["municipalite"], "region": p["region_admin"],
                              "date": p["date_attri_stat_jurid_princ"], "built": p.get("debut_construction"),
                              "lon": lon, "lat": lat})
        print(f"    {len(sites)} sites déclarés, {len(buildings)} immeubles classés")
        return {"vintage": "Répertoire du patrimoine culturel du Québec", "_files": list(FILES), "sites": sites,
                "buildings": buildings}
