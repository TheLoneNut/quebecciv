"""2020 Land Cover of Canada (Natural Resources Canada), sampled at 1 km over Quebec.

The product is a 30 m raster of the whole country (19 classes, from Landsat). NRCan's data cube serves it through a Web
Coverage Service in the Canada Atlas Lambert projection (EPSG:3978), and nearest-neighbour resampling keeps the class codes
intact: asking for 1 km pixels returns one real 30 m pixel per kilometre, which is plenty for hexagons of 10 km radius
(about 350 samples each). The service answers with uncompressed GeoTIFF tiles that `core.geotiff` reads.

The interim keeps each tile as rows of one character per pixel (see CLASS_CHARS) with its position in EPSG:3978, so the
`world` builder can look any point up.
"""

from __future__ import annotations

import math

from ..core.geo import LambertConformal
from ..core.geotiff import read_geotiff
from ..core.source import Source, SourceInfo

WCS = "https://datacube.services.geo.ca/ows/landcover"
LAYER = "landcover-2020"
# Window around Quebec (lon/lat), with room for the map's 200 km margin on the land side.
WINDOW = (-81.5, 44.0, -55.5, 63.5)
STEP_M = 1000
TILE_M = 600_000  # tiles of 600 x 600 pixels, small enough for the server

# NRCan class code -> name; 0 (no data) is ".".
CLASSES = {
    1: "Forêt de conifères tempérée ou subpolaire",
    2: "Forêt de conifères de taïga subpolaire",
    3: "Forêt feuillue persistante tropicale ou subtropicale",
    4: "Forêt feuillue caduque tropicale ou subtropicale",
    5: "Forêt feuillue caduque tempérée ou subpolaire",
    6: "Forêt mixte",
    7: "Arbustaie tropicale ou subtropicale",
    8: "Arbustaie tempérée ou subpolaire",
    9: "Prairie tropicale ou subtropicale",
    10: "Prairie tempérée ou subpolaire",
    11: "Arbustaie-lichens-mousses subpolaire ou polaire",
    12: "Prairie-lichens-mousses subpolaire ou polaire",
    13: "Terrain nu-lichens-mousses subpolaire ou polaire",
    14: "Milieu humide",
    15: "Terre cultivée",
    16: "Terrain nu",
    17: "Zone urbaine",
    18: "Eau",
    19: "Neige et glace",
}
CLASS_CHARS = ".abcdefghijklmnopqrs"  # index = class code


def window_bbox() -> tuple[int, int, int, int]:
    """EPSG:3978 box (metres, rounded out to whole kilometres) holding the lon/lat WINDOW."""
    lcc = LambertConformal()
    w, s, e, n = WINDOW
    pts = []
    for k in range(0, 101):
        t = k / 100
        pts += [lcc(w + t * (e - w), s), lcc(w + t * (e - w), n), lcc(w, s + t * (n - s)), lcc(e, s + t * (n - s))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    floor_k = lambda v: int(math.floor(v / STEP_M)) * STEP_M  # noqa: E731
    ceil_k = lambda v: int(math.ceil(v / STEP_M)) * STEP_M  # noqa: E731
    return floor_k(min(xs)), floor_k(min(ys)), ceil_k(max(xs)), ceil_k(max(ys))


def tile_boxes(bbox) -> list[tuple[int, int, int, int]]:
    x0, y0, x1, y1 = bbox
    return [
        (x, y, min(x + TILE_M, x1), min(y + TILE_M, y1))
        for y in range(y0, y1, TILE_M)
        for x in range(x0, x1, TILE_M)
    ]


def coverage_url(box) -> str:
    x0, y0, x1, y1 = box
    return (
        f"{WCS}?SERVICE=WCS&VERSION=1.1.1&REQUEST=GetCoverage&IDENTIFIER={LAYER}&FORMAT=image/geotiff"
        f"&BOUNDINGBOX={x0},{y0},{x1},{y1},urn:ogc:def:crs:EPSG::3978&GridBaseCRS=urn:ogc:def:crs:EPSG::3978"
        f"&GridCS=urn:ogc:def:cs:OGC:0.0:Grid2dSquareCS&GridType=urn:ogc:def:method:WCS:1.1:2dGridIn2dCrs"
        f"&GridOffsets={STEP_M},-{STEP_M}"
    )


def tile_name(box) -> str:
    return f"{LAYER}_{box[0]}_{box[1]}_{box[2]}_{box[3]}.tif"


class NrcanLandCover(Source):
    info = SourceInfo(
        id="nrcan_landcover",
        title="Couverture terrestre du Canada, 2020",
        publisher="Ressources naturelles Canada (RNCan), Centre canadien de cartographie et d'observation de la Terre",
        homepage="https://open.canada.ca/data/fr/dataset/ee1580ab-a23d-4f86-a09b-79763677eb47",
        license="Licence du gouvernement ouvert – Canada",
        description="Carte de 19 classes de couverture terrestre du Canada (images Landsat, 30 m), servie par le cube de "
        "données de RNCan et rééchantillonnée au plus proche voisin à un point par kilomètre. Donne le biome de chaque "
        "hexagone (forêt, toundra, terres cultivées, milieux humides, zones urbaines...) et ses parts de couverture.",
        used_for=["Couverture du sol des hexagones (biomes)", "Parts de forêt, de cultures et de bâti"],
    )

    def fetch(self, force=False):
        for box in tile_boxes(window_bbox()):
            self.download(coverage_url(box), tile_name(box), force=force, expect_binary=True)

    def process(self):
        tiles, files = [], []
        for box in tile_boxes(window_bbox()):
            name = tile_name(box)
            files.append(name)
            r = read_geotiff(self.raw_dir / name)
            rows = ["".join(CLASS_CHARS[v] if v < len(CLASS_CHARS) else "." for v in row) for row in r.data]
            if all(set(row) <= {"."} for row in rows):
                continue  # no data at all (outside the product)
            tiles.append({"x0": r.x0, "y0": r.y0, "dx": r.dx, "dy": r.dy, "cols": r.cols, "rows": rows})
        return {
            "vintage": "Couverture terrestre du Canada, 2020 (30 m, un point par km)",
            "_files": files,
            "crs": "EPSG:3978",
            "chars": CLASS_CHARS,
            "classes": CLASSES,
            "tiles": tiles,
        }
