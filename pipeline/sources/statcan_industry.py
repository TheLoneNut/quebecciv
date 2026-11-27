"""Employed people by industry sector in Quebec, from the 2021 Census (Statistics Canada).

* 98-10-0594-01: every census metropolitan area and agglomeration (the cities), and Quebec as a whole.
* 98-10-0592-01: every census division (MRC); the builders add them up for the 17 administrative regions.

The full tables have over 100 million cells, so this asks the Web Data Service for only the cells it needs: every NAICS
sector, employed and unemployed, all ages, both genders (all occupations, or all classes of worker). The census counts
people where they live (not where they work), and counts are randomly rounded to a multiple of 5. The reference week is
in May 2021, when pandemic restrictions still depressed some sectors (restaurants, arts).
"""

import hashlib
import json
import re
import time
import urllib.error
import urllib.request

from ..core import fetch
from ..core.source import Source, SourceInfo

API = "https://www150.statcan.gc.ca/t1/wds/rest"
HEADERS = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
EMPLOYED, UNEMPLOYED = 2, 3  # member ids of "Labour force status" in both cubes
NO_DATA = 2  # WDS responseStatusCode for a coordinate with no published value
SECTOR = re.compile(r"^\d{2}(-\d{2})?\s")  # "11 Agriculture...", "31-33 Manufacturing"; groups are 3 digits

# kind -> cube. `coord(geo, industry, lfs)` is the WDS coordinate (the dimensions in the cube's own order).
CUBES = {
    "cma": {
        "pid": 98100594,  # Geography, Industry sectors, Age, Gender, Statistics, Occupation, Labour force status
        "geo": lambda m: m["memberNameEn"].endswith(", Que.") or m["memberNameEn"] == "Quebec",
        "industry_dim": 2,
        "coord": lambda g, i, lfs: f"{g}.{i}.1.1.1.1.{lfs}.0.0.0",
    },
    "divisions": {
        "pid": 98100592,  # Geography, Statistics, Labour force status, Age, Gender, Industry groups, Class of worker
        "geo": lambda m: re.fullmatch(r"24\d\d", m.get("classificationCode") or "") is not None,
        "industry_dim": 6,
        "coord": lambda g, i, lfs: f"{g}.1.{lfs}.1.1.{i}.1.0.0.0",
    },
}
ALL_INDUSTRIES = 1  # "Total - Industry" in both cubes


def _file(kind: str) -> str:
    return f"{CUBES[kind]['pid']}_quebec.json"


def _post(path: str, payload) -> list:
    body = json.dumps(payload).encode()
    for attempt in range(1, 5):
        req = urllib.request.Request(f"{API}/{path}", data=body, headers=HEADERS, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code < 500 or attempt == 4:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 4:
                raise
        time.sleep(2 * attempt)  # transient 5xx (the service answers 502 now and then): retry


class StatcanIndustry(Source):
    info = SourceInfo(
        id="statcan_industry",
        title="Population active occupée selon le secteur d'activité (SCIAN), Québec, Recensement de 2021 "
        "(tableaux 98-10-0594-01 et 98-10-0592-01)",
        publisher="Statistique Canada",
        homepage="https://www150.statcan.gc.ca/t1/tbl1/fr/tv.action?pid=9810059401",
        license="Licence du gouvernement ouvert – Canada",
        description="Nombre de personnes occupées dans chacun des 20 secteurs du SCIAN, comptées là où elles habitent "
        "(Recensement de 2021, semaine de référence de mai 2021), pour les RMR et AR, le Québec et les MRC. Les comptes "
        "sont arrondis aléatoirement à un multiple de 5. Donne les rendements Nourriture, Production, Science et Culture.",
        used_for=["Rendements Nourriture, Production, Science et Culture", "Taux de chômage", "Emplois par secteur"],
    )

    def _fetch_cube(self, kind: str, force: bool) -> None:
        spec, name = CUBES[kind], _file(kind)
        if (self.raw_dir / name).exists() and not force:
            return
        if self.offline:
            raise fetch.OfflineError(f"--offline: {self.id}/{name} is not cached")
        pid = spec["pid"]
        meta = _post("getCubeMetadata", [{"productId": pid}])[0]["object"]
        dims = {d["dimensionPositionId"]: d for d in meta["dimension"]}
        geos = [m for m in dims[1]["member"] if spec["geo"](m)]
        sectors = [m for m in dims[spec["industry_dim"]]["member"] if SECTOR.match(m["memberNameEn"])]
        if len(sectors) != 20:
            raise RuntimeError(f"table {pid}: expected 20 NAICS sectors, found {len(sectors)}")
        names = {
            "geos": {g["memberId"]: {"code": g["classificationCode"], "en": g["memberNameEn"], "fr": g["memberNameFr"]} for g in geos},
            "sectors": {s["memberId"]: {"en": s["memberNameEn"], "fr": s["memberNameFr"]} for s in sectors},
        }
        reqs = [
            {"productId": pid, "coordinate": spec["coord"](g["memberId"], i, lfs), "latestN": 1}
            for g in geos
            for i in [ALL_INDUSTRIES] + [s["memberId"] for s in sectors]
            for lfs in (EMPLOYED, UNEMPLOYED)
        ]
        cells = {}
        for k in range(0, len(reqs), 200):
            # Answers come back in any order: key them by the coordinate the server echoes.
            for x in _post("getDataFromCubePidCoordAndLatestNPeriods", reqs[k : k + 200]):
                o = x["object"]
                if x.get("status") != "SUCCESS" and o.get("responseStatusCode") != NO_DATA:
                    raise RuntimeError(f"WDS error: {x}")  # NO_DATA = the cell is not published: stays null
                pts = o.get("vectorDataPoint") or []
                cells[o["coordinate"]] = {
                    "value": pts[0]["value"] if pts else None,
                    "symbol": pts[0].get("symbolCode") if pts else None,
                    "status": pts[0].get("statusCode") if pts else None,
                }
        body = json.dumps({"productId": pid, "names": names, "cells": cells, "requests": len(reqs)}, ensure_ascii=False).encode()

        def attempt(tmp):
            tmp.write_bytes(body)
            return hashlib.sha256(body).hexdigest(), len(body)

        fetch._download_with(
            self.id, f"{API}/getDataFromCubePidCoordAndLatestNPeriods (table {pid}, {len(reqs)} cells)", name, attempt,
            force=True,
        )

    def fetch(self, force=False):
        for kind in CUBES:
            self._fetch_cube(kind, force)

    def _read_cube(self, kind: str) -> dict:
        spec = CUBES[kind]
        doc = json.loads((self.raw_dir / _file(kind)).read_text(encoding="utf-8"))
        names, cells = doc["names"], doc["cells"]
        out = {}
        for gid, g in names["geos"].items():
            code = g["code"]
            uid = code[2:] if len(code) == 5 and kind == "cma" else code  # "24505" (Quebec part) -> "505"; MRC "2466"
            rec = {"name_fr": g["fr"], "employed": None, "unemployed": None, "sectors": {}}

            def val(industry, lfs):
                c = cells.get(spec["coord"](gid, industry, lfs))
                return None if c is None or c["value"] is None else int(c["value"])

            rec["employed"], rec["unemployed"] = val(ALL_INDUSTRIES, EMPLOYED), val(ALL_INDUSTRIES, UNEMPLOYED)
            for sid, s in names["sectors"].items():
                rec["sectors"][s["en"].split(" ", 1)[0]] = val(int(sid), EMPLOYED)  # NAICS code: "11", "31-33", ...
            out[uid] = rec
        return out

    def process(self):
        return {
            "vintage": "Recensement de 2021 (semaine de référence de mai 2021)",
            "_files": [_file(kind) for kind in CUBES],
            "areas": self._read_cube("cma"),
            "divisions": self._read_cube("divisions"),
        }
