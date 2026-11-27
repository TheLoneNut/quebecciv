"""Statistics Canada Web Data Service helpers shared by the census sources.

https://www.statcan.gc.ca/en/developers/wds : `getCubeMetadata` describes a table's dimensions and members, and
`getDataFromCubePidCoordAndLatestNPeriods` returns single cells by coordinate (the member ids of every dimension, in the
cube's own dimension order, dot-separated and padded with zeros to 10 positions). That is how a 100-million-cell census
table gives up the few thousand cells a lens needs.

Two traps: the service answers in any order (key answers by the coordinate they echo, never by request position), and it
answers a coordinate with no published value with status FAILED and responseStatusCode 2 (a null, not an error).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

API = "https://www150.statcan.gc.ca/t1/wds/rest"
HEADERS = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
NO_DATA = 2  # responseStatusCode for a coordinate with no published value
BATCH = 200


def post(path: str, payload) -> list:
    """POST JSON to the WDS, retrying the transient 5xx answers the service gives now and then."""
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
        time.sleep(2 * attempt)
    raise AssertionError("unreachable")


def metadata(pid: int) -> dict:
    return post("getCubeMetadata", [{"productId": pid}])[0]["object"]


def cells(pid: int, coordinates: list[str]) -> dict[str, dict]:
    """{echoed coordinate: {"value", "symbol", "status"}} for the latest period of each coordinate."""
    out = {}
    reqs = [{"productId": pid, "coordinate": c, "latestN": 1} for c in coordinates]
    for k in range(0, len(reqs), BATCH):
        for x in post("getDataFromCubePidCoordAndLatestNPeriods", reqs[k : k + BATCH]):
            o = x["object"]
            if x.get("status") != "SUCCESS" and o.get("responseStatusCode") != NO_DATA:
                raise RuntimeError(f"WDS error: {x}")
            pts = o.get("vectorDataPoint") or []
            out[o["coordinate"]] = {
                "value": pts[0]["value"] if pts else None,
                "symbol": pts[0].get("symbolCode") if pts else None,
                "status": pts[0].get("statusCode") if pts else None,
            }
    return out


def coordinate(parts: dict[int, int]) -> str:
    """'g.d2.d3....' from {dimension position: member id}, padded with zeros to the 10 positions the service expects."""
    ids = [parts.get(p, 0) for p in range(1, 11)]
    return ".".join(str(i) for i in ids)
