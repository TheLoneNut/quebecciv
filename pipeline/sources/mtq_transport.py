"""Transports Québec open data (Données Québec, CC-BY 4.0): road network, railways, airports and port installations.

The ministry publishes each layer through a WFS (https://ws.mapserver.transports.gouv.qc.ca/swtq). All four are asked as
GeoJSON in WGS 84. They are geometry and classification only: no traffic, passenger or tonnage figures (those are not
open data), so the map ranks nothing by activity.
"""

from __future__ import annotations

import re

from ..core.geo import load_geojson
from ..core.source import Source, SourceInfo

WFS = ("https://ws.mapserver.transports.gouv.qc.ca/swtq?service=wfs&version=2.0.0&request=getfeature"
       "&srsname=EPSG:4326&outputformat=geojson&typename=")
LICENSE = "Creative Commons Attribution 4.0 (CC-BY)"
RAMP = re.compile(r"^(Sortie|Entrée|Bretelle|Échangeur|Voie de service)", re.I)
# Segment status: A active; T and R carry the highways that are open but flagged transitional or under works (the last 12 km of
# A-50 east of Mirabel, parts of A-85, A-40, A-25); F is closed. Dropping T and R cut real highways short of their junctions.
OPEN_STATUS = {"A", "T", "R"}


def _xy(coords):
    return [(round(x, 4), round(y, 4)) for x, y, *_ in coords]


def _lines(geom) -> list[list[tuple[float, float]]]:
    if geom["type"] == "LineString":
        return [_xy(geom["coordinates"])]
    if geom["type"] == "MultiLineString":
        return [_xy(c) for c in geom["coordinates"]]
    return []


class _Mtq(Source):
    layer = ""
    dataset = ""

    def _name(self):
        return f"{self.layer}.geojson"

    def fetch(self, force=False):
        self.download(WFS + f"ms:{self.layer}", self._name(), force=force)

    def features(self):
        return load_geojson(self.raw_dir / self._name())


class MtqRoads(_Mtq):
    layer = "bgr_v_sous_route_res_sup_act"
    info = SourceInfo(
        id="mtq_roads",
        title="Réseau routier supérieur du Québec (RTSS)",
        publisher="Ministère des Transports et de la Mobilité durable du Québec",
        homepage="https://www.donneesquebec.ca/recherche/dataset/reseau-routier-rtss",
        license=LICENSE,
        description="Tronçons du réseau routier supérieur avec leur classification fonctionnelle (autoroute, route "
        "nationale, régionale, collectrice...). La carte garde les autoroutes et les routes nationales ouvertes (actives, " 
        "transitoires ou en travaux; les segments fermés sont écartés).",
        used_for=["Autoroutes et routes nationales sur la carte"],
    )

    def process(self):
        roads, newest = [], ""
        for f in self.features():
            p = f["properties"]
            newest = max(newest, str(p.get("dah_cretn") or ""))
            cls = {"Autoroute": 0, "Nationale": 1}.get(p.get("des_clasf_"))
            if cls is None or p.get("sta_sous_r") not in OPEN_STATUS or RAMP.match(p.get("nom_sous_r") or ""):
                continue
            digits = re.sub(r"\D", "", p.get("num_route") or "")
            lines = _lines(f["geometry"])
            if lines:
                roads.append({"class": cls, "route": int(digits) if digits else None, "lines": lines})
        print(f"    {len(roads)} tronçons (autoroutes {sum(1 for r in roads if r['class'] == 0)})")
        return {"vintage": f"RTSS du {newest[:4]}-{newest[4:6]}-{newest[6:8]}" if newest else "RTSS",
                "_files": [self._name()], "roads": roads}


class MtqRail(_Mtq):
    layer = "reseau_chfer_qc"
    info = SourceInfo(
        id="mtq_rail",
        title="Réseau ferroviaire du Québec",
        publisher="Ministère des Transports et de la Mobilité durable du Québec",
        homepage="https://www.donneesquebec.ca/recherche/dataset/reseau-ferroviaire",
        license=LICENSE,
        description="Tronçons ferroviaires avec leur exploitant, leur usage (marchandises, voyageurs) et leur niveau "
        "hiérarchique. La carte garde les voies principales en exploitation.",
        used_for=["Chemins de fer sur la carte"],
    )

    def process(self):
        rail, newest = [], ""
        for f in self.features():
            p = f["properties"]
            newest = max(newest, str(p.get("version") or ""))
            if p.get("etat") != "Opérationnel" or p.get("classvoie") != "Principale":
                continue
            tier = 0 if p.get("nivhierar") in ("Tronçon essentiel", "Tronçon important") or "oyageurs" in (p.get("typeutilis") or "") else 1
            lines = _lines(f["geometry"])
            if lines:
                rail.append({"tier": tier, "use": p.get("typeutilis"), "operator": p.get("nmfrexploi"), "lines": lines})
        print(f"    {len(rail)} tronçons principaux en exploitation")
        return {"vintage": f"Réseau ferroviaire du {newest[:4]}-{newest[4:6]}-{newest[6:8]}" if newest else "Réseau ferroviaire",
                "_files": [self._name()], "rail": rail}


class MtqAirports(_Mtq):
    layer = "aeroport"
    info = SourceInfo(
        id="mtq_airports",
        title="Aéroports et aérodromes du Québec",
        publisher="Ministère des Transports et de la Mobilité durable du Québec",
        homepage="https://www.donneesquebec.ca/recherche/dataset/aeroport",
        license=LICENSE,
        description="Infrastructures aéroportuaires (aéroports, aérodromes, hydroaérodromes, héliports) avec leur "
        "classification cartographique, leurs pistes, leur propriétaire et la présence d'un service douanier. Aucune "
        "donnée de trafic.",
        used_for=["Aéroports sur la carte"],
    )

    def process(self):
        out = []
        for f in self.features():
            p = f["properties"]
            if p.get("typeinfras") != "Aéroport" or not f.get("geometry"):
                continue
            lon, lat = f["geometry"]["coordinates"][:2]
            out.append({
                "id": p.get("codeindic") or str(p.get("ideunique")),
                "name": p.get("nomcarto") or p.get("nomnavcana"),
                "major": p.get("typecarto") == "Aéroport majeur",
                "runways": p.get("nbrpiste"),
                "runway_m": float(p["longpiste2"]) * 0.3048 if str(p.get("longpiste2") or "").replace(".", "").isdigit() else None,
                "surface": p.get("surface"),
                "owner": p.get("proprietai"),
                "customs": p.get("douaneaoe") == "OUI",
                "operator": p.get("nomexploit"),
                "lon": lon, "lat": lat,
            })
        out.sort(key=lambda a: a["id"])
        print(f"    {len(out)} aéroports ({sum(1 for a in out if a['major'])} majeurs)")
        return {"vintage": "Infrastructures aéroportuaires du Québec (MTMD)", "_files": [self._name()], "airports": out}


class MtqPorts(_Mtq):
    layer = "port_installation"
    info = SourceInfo(
        id="mtq_ports",
        title="Installations portuaires du Québec",
        publisher="Ministère des Transports et de la Mobilité durable du Québec",
        homepage="https://www.donneesquebec.ca/recherche/dataset/port-installation",
        license=LICENSE,
        description="Ports et quais du Québec avec leur vocation (commercial, industriel, pêche, traverse, "
        "récréotouristique...) et la désignation fédérale (administration portuaire, port public). Aucun tonnage.",
        used_for=["Ports sur la carte"],
    )

    def process(self):
        out, version = [], ""
        for f in self.features():
            p = f["properties"]
            if not f.get("geometry"):
                continue
            version = max(version, str(p.get("version") or ""))
            lon, lat = f["geometry"]["coordinates"][:2]
            des = p.get("desgntrspc")
            out.append({"id": str(p["ideport"]), "name": p.get("nom"), "vocation": p.get("vocation"),
                        "designation": None if des in (None, "", "NUL") else des, "lon": lon, "lat": lat})
        print(f"    {len(out)} installations portuaires")
        return {"vintage": f"Installations portuaires du {version[:4]}-{version[4:6]}-{version[6:8]}" if version else "Installations portuaires",
                "_files": [self._name()], "ports": out}
