"""Minimal GeoTIFF reader for the one thing the pipeline needs: single-band 8-bit class rasters (land cover).

Handles striped and tiled files, uncompressed or Deflate (Adobe or zlib), big- or little-endian, and reads the pixel
scale and tie point that place the raster in its projected CRS. Anything else (several bands, 16-bit, LZW, ...) raises
`UnsupportedTiff`, so a change in what a server sends fails loudly instead of producing garbage.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path


class UnsupportedTiff(ValueError):
    pass


@dataclass
class Raster:
    cols: int
    rows: int
    x0: float  # x of the top-left corner of the top-left pixel (CRS units)
    y0: float  # y of that corner
    dx: float  # pixel width
    dy: float  # pixel height, positive (rows run south)
    data: list[bytes]  # one bytes object per row
    nodata: int | None = None

    def value_at(self, x: float, y: float) -> int | None:
        """Class value of the pixel containing (x, y), or None outside the raster."""
        c, r = int((x - self.x0) // self.dx), int((self.y0 - y) // self.dy)
        if 0 <= c < self.cols and 0 <= r < self.rows:
            return self.data[r][c]
        return None


_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
_CODES = {1: "B", 2: "c", 3: "H", 4: "I", 6: "b", 7: "B", 8: "h", 9: "i", 11: "f", 12: "d"}


def _entries(b: bytes, bo: str) -> dict[int, tuple]:
    magic, off = struct.unpack(bo + "HI", b[2:8])
    if magic != 42:
        raise UnsupportedTiff("not a classic TIFF (BigTIFF is not supported)")
    (n,) = struct.unpack(bo + "H", b[off : off + 2])
    tags = {}
    for i in range(n):
        e = b[off + 2 + 12 * i : off + 14 + 12 * i]
        tag, typ, cnt = struct.unpack(bo + "HHI", e[:8])
        size = _SIZES.get(typ)
        if size is None:
            continue
        raw = e[8:12] if size * cnt <= 4 else b[struct.unpack(bo + "I", e[8:12])[0] :][: size * cnt]
        if typ == 2:
            tags[tag] = (raw[:cnt].decode("latin-1"),)
        elif typ in (5, 10):
            tags[tag] = struct.unpack(bo + _CODES.get(typ, "I") * (2 * cnt), raw[: 8 * cnt]) if typ in _CODES else ()
        else:
            tags[tag] = struct.unpack(bo + _CODES[typ] * cnt, raw[: size * cnt])
    return tags


def read_geotiff(path) -> Raster:
    b = Path(path).read_bytes()
    if b[:2] == b"MM":
        bo = ">"
    elif b[:2] == b"II":
        bo = "<"
    else:
        raise UnsupportedTiff("not a TIFF file (is it an error page?): " + repr(b[:60]))
    t = _entries(b, bo)
    cols, rows = t[256][0], t[257][0]
    if t.get(258, (8,))[0] != 8 or t.get(277, (1,))[0] != 1 or t.get(339, (1,))[0] != 1:
        raise UnsupportedTiff("only single-band 8-bit unsigned rasters are supported")
    comp = t.get(259, (1,))[0]
    if comp not in (1, 8, 32946) or t.get(317, (1,))[0] != 1:
        raise UnsupportedTiff(f"unsupported compression {comp} / predictor {t.get(317)}")

    def block(off: int, n: int) -> bytes:
        raw = b[off : off + n]
        return raw if comp == 1 else zlib.decompress(raw)

    image = [bytearray(cols) for _ in range(rows)]
    if 324 in t:  # tiles
        tw, th = t[322][0], t[323][0]
        per_row = -(-cols // tw)
        for k, (off, n) in enumerate(zip(t[324], t[325])):
            data = block(off, n)
            r0, c0 = (k // per_row) * th, (k % per_row) * tw
            for r in range(min(th, rows - r0)):
                w = min(tw, cols - c0)
                image[r0 + r][c0 : c0 + w] = data[r * tw : r * tw + w]
    else:  # strips
        rps = t.get(278, (rows,))[0]
        for k, (off, n) in enumerate(zip(t[273], t[279])):
            data = block(off, n)
            for r in range(min(rps, rows - k * rps)):
                image[k * rps + r][:] = data[r * cols : (r + 1) * cols]
    if 33550 not in t or 33922 not in t:
        raise UnsupportedTiff("no GeoTIFF pixel scale / tie point")
    sx, sy = t[33550][0], t[33550][1]
    i, j, _, x, y, _ = t[33922][:6]
    nodata = None
    if 42113 in t:
        try:
            nodata = int(float(t[42113][0].strip("\x00 ")))
        except ValueError:
            pass
    return Raster(cols, rows, x - i * sx, y + j * sy, sx, sy, [bytes(r) for r in image], nodata)
