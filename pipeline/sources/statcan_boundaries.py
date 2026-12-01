"""Quebec administrative regions and MRCs from Statistics Canada's 2021 cartographic boundary files.

The www12.statcan.gc.ca zip downloads refuse scripted requests (HTTP 403), so the polygons come from StatCan's public
ESRI REST service as GeoJSON. Quebec's 17 economic regions (ER) are the 17 administrative regions, and the census
divisions (CD) are the MRCs and equivalent territories (98 in Quebec).

The interim keeps the shape of the earlier `census_boundaries` source (`states`, `counties`) so builders can switch
over one at a time. Here a "state" is an administrative region and a "county" is a census division (MRC).
"""

import json
import urllib.parse

from ..core.geo import Shape, geojson_rings
from ..core.source import Source, SourceInfo

REST = "https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/MapServer"
LAYERS = {"regions": 2, "divisions": 4, "cmas": 6, "centres": 7}  # ER, CD, CMA/CA and population-centre layers
PRUID = "24"  # Quebec
# Generalise to ~400 m: far below the 10 km hex, and it keeps the thousands of island rings manageable.
SIMPLIFY_DEG = 0.004
PAGE = 1000  # the service allows 6000; the layers used here have 17 to 275 features, so one page each

# Official numbering of the administrative regions (Quebec government), keyed by StatCan ERUID.
REGION_NUMBER = {
    "2415": "01", "2475": "02", "2420": "03", "2470": "04", "2430": "05", "2440": "06", "2460": "07",
    "2465": "08", "2480": "09", "2490": "10", "2410": "11", "2425": "12", "2445": "13", "2450": "14",
    "2455": "15", "2435": "16", "2433": "17",
}


def clean_name(name: str) -> str:
    """StatCan writes an en dash as '--' (Saguenay--Lac-Saint-Jean); use the typographic dash."""
    return name.replace("--", "–").strip()


def cma_name(name: str) -> str:
    """"Ottawa - Gatineau (partie du Québec / Quebec part)" -> "Ottawa–Gatineau"; plain names stay as they are."""
    name = name.split(" (partie")[0]
    return clean_name(name).replace(" - ", "–")


def _region_of(rings, shapes, regions):
    """FIPS-like id of the region holding most of a division: vote with its ring vertices pulled toward the centroid."""
    pts = [p for r in rings for p in r]
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    votes = {}
    for x, y in pts[:: max(1, len(pts) // 400)]:
        qx, qy = x + 0.1 * (cx - x), y + 0.1 * (cy - y)
        for shape, region in zip(shapes, regions):
            if shape.contains(qx, qy):
                votes[region["fips"]] = votes.get(region["fips"], 0) + 1
                break
    return max(votes, key=votes.get) if votes else None


def _url(layer: int, offset: int) -> str:
    q = {
        "where": f"PRUID='{PRUID}'",
        "outFields": "*",
        "outSR": "4326",
        "f": "geojson",
        "maxAllowableOffset": str(SIMPLIFY_DEG),
        "geometryPrecision": "4",
        "orderByFields": "OBJECTID",
        "resultOffset": str(offset),
        "resultRecordCount": str(PAGE),
    }
    return f"{REST}/{layer}/query?{urllib.parse.urlencode(q)}"


class StatcanBoundaries(Source):
    info = SourceInfo(
        id="statcan_boundaries",
        title="Fichiers des limites cartographiques du Recensement de 2021 (régions et MRC du Québec)",
        publisher="Statistique Canada",
        homepage="https://www12.statcan.gc.ca/census-recensement/2021/geo/sip-pis/boundary-limites/index2021-fra.cfm?year=21",
        license="Licence du gouvernement ouvert – Canada",
        description="Contours généralisés des 17 régions administratives (régions économiques) et des 98 MRC et "
        "territoires équivalents (divisions de recensement) du Québec. Servent à déterminer la région et la MRC de "
        "chaque hexagone.",
        used_for=["Carte : terre et eau", "Frontières des régions", "Recherche de la MRC pour les lentilles"],
    )

    def fetch(self, force=False):
        for key, layer in LAYERS.items():
            page = 0
            while True:  # normally a single page; keep asking while the service says there are more
                path = self.download(_url(layer, page * PAGE), f"{key}_pr24_{SIMPLIFY_DEG}_p{page}.json", force=force)
                if not json.loads(path.read_text(encoding="utf-8")).get("exceededTransferLimit"):
                    break
                page += 1

    def _features(self, key):
        feats, page = [], 0
        while True:
            path = self.raw_dir / f"{key}_pr24_{SIMPLIFY_DEG}_p{page}.json"
            if not path.exists():
                break
            feats.extend(json.loads(path.read_text(encoding="utf-8")).get("features", []))
            page += 1
        return feats

    def process(self):
        regions = []
        for f in self._features("regions"):
            p = f["properties"]
            uid = p["ERUID"]
            if uid not in REGION_NUMBER:
                raise ValueError(f"unexpected Quebec economic region {uid} {p['ERNAME']!r}")
            regions.append({
                "fips": uid,
                "abbr": REGION_NUMBER[uid],
                "name": clean_name(p["ERNAME"]),
                "rings": geojson_rings(f["geometry"]),
            })
        divisions = []
        for f in self._features("divisions"):
            p = f["properties"]
            divisions.append({
                "geoid": p["CDUID"],
                "name": clean_name(p["CDNAME"]),
                "type": p["CDTYPE"],
                "state_fips": None,  # set below: the region that holds most of the division
                "land_km2": round(p["LANDAREA"], 1),
                "rings": geojson_rings(f["geometry"]),
            })
        shapes = [Shape(r["rings"]) for r in regions]
        for d in divisions:
            d["state_fips"] = _region_of(d["rings"], shapes, regions)
        if len(regions) != len(REGION_NUMBER):
            raise ValueError(f"expected {len(REGION_NUMBER)} regions, got {len(regions)}")
        cmas = []
        for f in self._features("cmas"):
            p = f["properties"]
            cmas.append({
                "uid": p["CMAUID"],  # 3 digits (462), or 5 for areas shared with another jurisdiction ("Quebec part")
                "puid": p["CMAPUID"],
                "name": cma_name(p["CMANAME"]),
                "kind": "RMR" if p["CMATYPE"] == "B" else "AR",  # B = CMA; D and K = CA (K: with census tracts)
                "land_km2": round(p["LANDAREA"], 1),
                "rings": geojson_rings(f["geometry"]),
            })
        centres = [
            {"name": clean_name(f["properties"]["PCNAME"]), "class": f["properties"]["PCCLASS"],
             "land_km2": round(f["properties"]["LANDAREA"], 1), "rings": geojson_rings(f["geometry"])}
            for f in self._features("centres")
        ]
        return {
            "vintage": "Limites cartographiques du Recensement de 2021",
            "_files": [f"{key}_pr24_{SIMPLIFY_DEG}_p0.json" for key in LAYERS],
            "states": regions,
            "counties": divisions,
            "cmas": cmas,
            "centres": centres,
        }
