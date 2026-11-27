"""Statistics Canada population estimates (July 1) for Quebec, on 2021 boundaries.

* 17-10-0148-01: census metropolitan areas and census agglomerations (the cities)
* 17-10-0150-01: economic regions (= the 17 administrative regions)
* 17-10-0152-01: census divisions (= the MRCs and equivalent territories)
* 17-10-0005-01: Quebec as a whole

All ages, both genders. One consistent series on today's borders, so growth compares like with like (the same idea as
the US Census population estimates). Only the areas in Quebec, or touching it, are kept in the interim.
"""

import csv
import io
import zipfile

from ..core.source import Source, SourceInfo

BASE = "https://www150.statcan.gc.ca/n1/tbl/csv"
TABLES = {"cma": "17100148", "regions": "17100150", "divisions": "17100152", "province": "17100005"}


def _file(pid: str) -> str:
    return f"{pid}-eng.zip"


def read_series(path, pid: str, keep, key) -> dict[str, dict]:
    """{key: {"geo", "dguid", "pop": {year: people|None}}} for the all-ages, both-genders rows that `keep(row)` accepts."""
    series: dict[str, dict] = {}
    with zipfile.ZipFile(path) as z:
        with z.open(f"{pid}.csv") as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                if r["Gender"] != "Total - gender" or r["Age group"] != "All ages" or not keep(r):
                    continue
                rec = series.setdefault(key(r), {"geo": r["GEO"], "dguid": r["DGUID"], "pop": {}})
                rec["pop"][int(r["REF_DATE"])] = int(r["VALUE"]) if r["VALUE"] else None
    return series


class StatcanPopulation(Source):
    info = SourceInfo(
        id="statcan_population",
        title="Estimations de la population au 1er juillet : RMR et AR, régions économiques, divisions de recensement "
        "(limites de 2021) et Québec (tableaux 17-10-0148-01, 17-10-0150-01, 17-10-0152-01 et 17-10-0005-01)",
        publisher="Statistique Canada",
        homepage="https://www150.statcan.gc.ca/t1/tbl1/fr/tv.action?pid=1710014801",
        license="Licence du gouvernement ouvert – Canada",
        description="Population estimée au 1er juillet de chaque année pour chaque région métropolitaine de recensement "
        "(RMR) et agglomération de recensement (AR), chaque région administrative (région économique) et chaque MRC "
        "(division de recensement), sur les limites de 2021. Donne la population affichée et la croissance.",
        used_for=["Population des villes, régions et MRC", "Croissance de la population", "Série démographique"],
    )

    def fetch(self, force=False):
        for pid in TABLES.values():
            self.download(f"{BASE}/{pid}-eng.zip", _file(pid), force=force, expect_binary=True)

    def process(self):
        path = lambda kind: self.raw_dir / _file(TABLES[kind])  # noqa: E731
        areas = read_series(
            path("cma"), TABLES["cma"],
            keep=lambda r: "Quebec" in r["GEO"] and bool(r["DGUID"]),  # "(CMA), Quebec" and the "Ontario/Quebec" areas
            key=lambda r: r["DGUID"][-3:],  # CMA/CA code, e.g. 462 for Montréal
        )
        in_quebec = lambda r: r["DGUID"][-4:-2] == "24"  # noqa: E731  (ERUID 24xx, CDUID 24xx)
        regions = read_series(path("regions"), TABLES["regions"], in_quebec, key=lambda r: r["DGUID"][-4:])
        divisions = read_series(path("divisions"), TABLES["divisions"], in_quebec, key=lambda r: r["DGUID"][-4:])
        quebec = read_series(path("province"), TABLES["province"], lambda r: r["GEO"] == "Quebec", key=lambda r: "24")
        # The Quebec table already carries July 1 of the current year; keep the years the area tables share.
        years = sorted({y for group in (areas, regions, divisions) for rec in group.values() for y in rec["pop"]})

        def pack(group):
            return {
                uid: {"geo": rec["geo"], "dguid": rec["dguid"], "pop": [rec["pop"].get(y) for y in years]}
                for uid, rec in sorted(group.items())
            }

        return {
            "vintage": f"Estimations au 1er juillet {years[-1]}, limites de 2021" if years else "",
            "_files": [_file(pid) for pid in TABLES.values()],
            "years": years,
            "quebec": quebec["24"]["pop"] and [quebec["24"]["pop"].get(y) for y in years],
            "areas": pack(areas),
            "regions": pack(regions),
            "divisions": pack(divisions),
        }
