"""Natural Resources Canada open data for Quebec's resource sites: the wind turbine database and the critical-minerals mines.

Both are ArcGIS layers on NRCan's open map server (Open Government Licence – Canada):
* Canadian Wind Turbine Database: one row per turbine, with its project and the project's total capacity.
* Critical Minerals "Mines and other primary producing sites": producing mines of the minerals Canada calls critical
  (nickel, iron ore, titanium, niobium, graphite, lithium, and gold/copper/zinc mined with them). Gold and iron mines
  that produce nothing critical are not in it, so the list is partial.
"""

from __future__ import annotations

import json
import urllib.parse

from ..core.source import Source, SourceInfo

BASE = "https://maps-cartes.services.geo.ca/server_serveur/rest/services/NRCan"
LICENSE = "Licence du gouvernement ouvert – Canada"
WIND_URL = (f"{BASE}/wind_turbine_database2_en/MapServer/9/query?where=1%3D1"
            "&outFields=Project_Name,Total_Project_Capacity_MW,Number_of_Turbines_in_Project,Turbine_Rated_Capacity_kW,"
            "Commissioning,Latitude,Longitude&returnGeometry=false&f=json")
MINES_URL = (f"{BASE}/critical_minerals_en/MapServer/2/query?where="
             + urllib.parse.quote("ProvincesEN LIKE '%Quebec%'") + "&outFields=*&returnGeometry=false&f=json")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class NrcanWind(Source):
    info = SourceInfo(
        id="nrcan_wind",
        title="Base de données canadienne des éoliennes (Québec)",
        publisher="Ressources naturelles Canada",
        homepage="https://open.canada.ca/data/en/dataset/79fdad93-9025-49ad-ba16-c26d718cc070",
        license=LICENSE,
        description="Chaque éolienne en service au Québec, avec son parc, la puissance totale du parc, la puissance "
        "nominale de l'éolienne et son année de mise en service.",
        used_for=["Ressources : parcs éoliens"],
    )

    def fetch(self, force=False):
        self.download(WIND_URL, "eoliennes_quebec.json", force=force)

    def process(self):
        doc = json.loads((self.raw_dir / "eoliennes_quebec.json").read_text(encoding="utf-8"))
        projects: dict[str, dict] = {}
        for f in doc["features"]:
            a = f["attributes"]
            if a.get("Latitude") is None or a.get("Longitude") is None:
                continue
            p = projects.setdefault(a["Project_Name"], {"name": a["Project_Name"], "turbines": 0, "lat": 0.0, "lon": 0.0,
                                                        "mw": _num(a.get("Total_Project_Capacity_MW")),
                                                        "declared_turbines": _num(a.get("Number_of_Turbines_in_Project")),
                                                        "kw": _num(a.get("Turbine_Rated_Capacity_kW")),
                                                        "commissioning": a.get("Commissioning")})
            p["turbines"] += 1
            p["lat"] += a["Latitude"]
            p["lon"] += a["Longitude"]
        out = []
        for p in projects.values():
            n = p.pop("turbines")
            p["lat"], p["lon"] = round(p["lat"] / n, 5), round(p["lon"] / n, 5)
            p["listed_turbines"] = n
            out.append(p)
        out.sort(key=lambda p: -(p["mw"] or 0))
        print(f"    {len(out)} parcs, {sum(p['listed_turbines'] for p in out)} éoliennes")
        return {"vintage": "Base de données canadienne des éoliennes", "_files": ["eoliennes_quebec.json"], "projects": out}


class NrcanMines(Source):
    info = SourceInfo(
        id="nrcan_mines",
        title="Minéraux critiques : mines et autres sites de production primaire (Québec)",
        publisher="Ressources naturelles Canada",
        homepage="https://open.canada.ca/data/en/dataset/0ddea71b-3c3f-4d8e-b0b0-42e3eecb0ce6",
        license=LICENSE,
        description="Mines en production au Québec qui exploitent des minéraux critiques (nickel, minerai de fer, titane, "
        "niobium, graphite, lithium; or et cuivre extraits avec eux), avec leur exploitant et leurs substances. Liste "
        "partielle : les mines d'or ou de fer sans minéral critique n'y figurent pas.",
        used_for=["Ressources : mines"],
    )

    def fetch(self, force=False):
        self.download(MINES_URL, "mines_quebec.json", force=force)

    def process(self):
        doc = json.loads((self.raw_dir / "mines_quebec.json").read_text(encoding="utf-8"))
        mines = []
        for f in doc["features"]:
            a = f["attributes"]
            if a.get("Latitude") is None or a.get("Longitude") is None:
                continue
            mines.append({"name": a["PropertyNameEN"], "operator": a.get("OperatorOwnersEN"),
                          "commodities": a.get("CommoditiesEN"), "stage": a.get("DevelopmentStageEN"),
                          "status": a.get("ActivityStatusEN"), "lat": a["Latitude"], "lon": a["Longitude"]})
        print(f"    {len(mines)} mines")
        return {"vintage": "Minéraux critiques (RNCan)", "_files": ["mines_quebec.json"], "mines": mines}
