"""A reader for the old binary Excel format (.xls, BIFF8 inside an OLE2 compound file), standard library only.

Only what the pipeline needs: the cell values of one worksheet. Numbers (NUMBER, RK, MULRK) and text (LABELSST, LABEL)
are read; formulas, dates-as-such, formatting, charts and macros are ignored (a date is just its serial number).

    rows = read_xls(path)            # first sheet; list of rows, each a list of str | float | None
    rows = read_xls(path, "Feuille 1")

Raises ``UnsupportedXls`` for anything that is not a BIFF8 workbook (an .xlsx, an HTML page saved as .xls, BIFF5).
"""

from __future__ import annotations

import struct
from pathlib import Path


class UnsupportedXls(ValueError):
    pass


MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_END, _FREE, _FAT_SECT, _DIFAT_SECT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD, 0xFFFFFFFC


# --- OLE2 compound file -------------------------------------------------------------------------------------------


def _chain(table: list[int], start: int, limit: int) -> list[int]:
    out, seen = [], set()
    s = start
    while s < _DIFAT_SECT:  # valid sector ids are below the special markers
        if s in seen or len(out) > limit:
            raise UnsupportedXls("corrupt sector chain")
        seen.add(s)
        out.append(s)
        if s >= len(table):
            raise UnsupportedXls("sector chain leaves the allocation table")
        s = table[s]
    return out


def ole_stream(data: bytes, wanted: tuple[str, ...] = ("Workbook", "Book")) -> bytes:
    """The bytes of the first stream of the compound file whose name is in `wanted`."""
    if data[:8] != MAGIC:
        raise UnsupportedXls("not an OLE2 compound file (not a binary .xls)")
    (byte_order,) = struct.unpack_from("<H", data, 28)
    if byte_order != 0xFFFE:
        raise UnsupportedXls("unexpected byte order")
    sector_size = 1 << struct.unpack_from("<H", data, 30)[0]
    mini_size = 1 << struct.unpack_from("<H", data, 32)[0]
    n_fat, first_dir = struct.unpack_from("<I", data, 44)[0], struct.unpack_from("<I", data, 48)[0]
    cutoff, first_mini, n_mini = struct.unpack_from("<III", data, 56)
    first_difat, n_difat = struct.unpack_from("<II", data, 68)
    total_sectors = max(0, (len(data) - sector_size) // sector_size)

    def sector(i: int) -> bytes:
        off = (i + 1) * sector_size
        chunk = data[off:off + sector_size]
        if not chunk:
            raise UnsupportedXls("sector beyond the end of the file")
        return chunk.ljust(sector_size, b"\0")  # a short last sector is tolerated

    # The allocation table (FAT): sector ids come from the header, then from the DIFAT chain.
    fat_ids = [v for v in struct.unpack_from("<109I", data, 76) if v < _DIFAT_SECT]
    s = first_difat
    for _ in range(n_difat):
        if s >= _DIFAT_SECT:
            break
        block = struct.unpack("<%dI" % (sector_size // 4), sector(s))
        fat_ids += [v for v in block[:-1] if v < _DIFAT_SECT]
        s = block[-1]
    fat: list[int] = []
    for i in fat_ids[:n_fat] if n_fat else fat_ids:
        fat += struct.unpack("<%dI" % (sector_size // 4), sector(i))

    def read_chain(start: int) -> bytes:
        return b"".join(sector(i) for i in _chain(fat, start, total_sectors + 1))

    directory = read_chain(first_dir)
    entries = []
    for off in range(0, len(directory) - 127, 128):
        raw = directory[off:off + 128]
        name_len = struct.unpack_from("<H", raw, 64)[0]
        name = raw[:max(0, name_len - 2)].decode("utf-16-le", "replace")
        kind = raw[66]
        start = struct.unpack_from("<I", raw, 116)[0]
        size = struct.unpack_from("<Q", raw, 120)[0] & 0xFFFFFFFF  # version 3 files only use the low 32 bits
        entries.append((name, kind, start, size))
    target = next((e for e in entries if e[1] == 2 and e[0] in wanted), None)
    if target is None:
        raise UnsupportedXls("no Workbook stream (an older BIFF5 file, or not an Excel workbook)")
    _, _, start, size = target
    if size >= cutoff:
        return read_chain(start)[:size]
    # Small streams live in the "mini stream", which is the root entry's own stream, cut in 64-byte sectors.
    root = next((e for e in entries if e[1] == 5), None)
    if root is None:
        raise UnsupportedXls("no root entry")
    mini_container = read_chain(root[2])
    mini_fat: list[int] = []
    for i in _chain(fat, first_mini, total_sectors + 1) if n_mini else []:
        mini_fat += struct.unpack("<%dI" % (sector_size // 4), sector(i))
    parts = []
    for i in _chain(mini_fat, start, len(mini_fat) + 1):
        parts.append(mini_container[i * mini_size:(i + 1) * mini_size])
    return b"".join(parts)[:size]


# --- BIFF8 records ------------------------------------------------------------------------------------------------

_BOF, _EOF, _CONTINUE, _SST, _BOUNDSHEET = 0x0809, 0x000A, 0x003C, 0x00FC, 0x0085
_LABELSST, _LABEL, _NUMBER, _RK, _MULRK = 0x00FD, 0x0204, 0x0203, 0x027E, 0x00BD


def _records(stream: bytes, pos: int = 0):
    n = len(stream)
    while pos + 4 <= n:
        rid, length = struct.unpack_from("<HH", stream, pos)
        yield rid, pos, stream[pos + 4:pos + 4 + length]
        pos += 4 + length


def _rk(v: int) -> float:
    """An RK number: bit 0 = divide by 100, bit 1 = a signed 30-bit integer, else the high 30 bits of an IEEE double."""
    if v & 2:
        x = float(struct.unpack("<i", struct.pack("<I", v))[0] >> 2)
    else:
        x = struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]
    return x / 100 if v & 1 else x


def _segments(stream: bytes, pos: int) -> list[bytes]:
    """The data of the record at `pos` followed by its CONTINUE records, as separate segments."""
    segs, first = [], True
    for rid, _, data in _records(stream, pos):
        if first:
            segs.append(data)
            first = False
        elif rid == _CONTINUE:
            segs.append(data)
        else:
            break
    return segs


def _shared_strings(segs: list[bytes]) -> list[str]:
    """Decode the SST record. A string can run on into the next CONTINUE record; there a one-byte flag restates
    whether the rest of its characters are 8-bit or UTF-16."""
    seg, pos = 0, 8  # skip the two counts (total and unique)
    unique = struct.unpack_from("<I", segs[0], 4)[0]
    strings: list[str] = []

    def take(n: int) -> bytes:  # n bytes of non-character data, which may cross a segment boundary
        nonlocal seg, pos
        out = b""
        while n > 0:
            if pos >= len(segs[seg]):
                seg, pos = seg + 1, 0
                if seg >= len(segs):
                    raise UnsupportedXls("shared strings end early")
            chunk = segs[seg][pos:pos + n]
            out += chunk
            pos += len(chunk)
            n -= len(chunk)
        return out

    while len(strings) < unique:
        if pos >= len(segs[seg]):
            if seg + 1 >= len(segs):
                break
            seg, pos = seg + 1, 0
        cch = struct.unpack("<H", take(2))[0]
        flags = take(1)[0]
        runs = struct.unpack("<H", take(2))[0] if flags & 0x08 else 0
        ext = struct.unpack("<I", take(4))[0] if flags & 0x04 else 0
        wide = bool(flags & 0x01)
        chars: list[str] = []
        left = cch
        while left > 0:
            if pos >= len(segs[seg]):
                seg, pos = seg + 1, 0
                if seg >= len(segs):
                    raise UnsupportedXls("shared strings end early")
                wide = bool(segs[seg][0] & 0x01)  # the flag byte that opens a continued string
                pos = 1
            width = 2 if wide else 1
            n = min(left, (len(segs[seg]) - pos) // width)
            raw = segs[seg][pos:pos + n * width]
            chars.append(raw.decode("utf-16-le" if wide else "latin-1", "replace"))
            pos += n * width
            left -= n
            if n == 0:  # a character would straddle the boundary: cannot happen in a valid file
                raise UnsupportedXls("a character is split across records")
        take(4 * runs)
        take(ext)
        strings.append("".join(chars))
    return strings


def _inline_string(data: bytes, off: int) -> str:
    """A BIFF8 string with a 16-bit length at data[off:] (LABEL records)."""
    cch = struct.unpack_from("<H", data, off)[0]
    flags = data[off + 2]
    p = off + 3
    if flags & 0x08:
        p += 2
    if flags & 0x04:
        p += 4
    if flags & 0x01:
        return data[p:p + 2 * cch].decode("utf-16-le", "replace")
    return data[p:p + cch].decode("latin-1")


def read_xls(path: str | Path, sheet: str | int = 0) -> list[list]:
    """The cells of one worksheet (by name or position) as a list of rows; empty cells are None, numbers are floats."""
    stream = ole_stream(Path(path).read_bytes())
    first = next(_records(stream), None)
    if first is None or first[0] != _BOF:
        raise UnsupportedXls("the workbook stream does not start with a BOF record")
    if struct.unpack_from("<H", first[2], 0)[0] != 0x0600:
        raise UnsupportedXls("only BIFF8 workbooks (Excel 97 and later) are supported")

    strings: list[str] = []
    sheets: list[tuple[str, int]] = []
    for rid, pos, data in _records(stream):
        if rid == _SST:
            strings = _shared_strings(_segments(stream, pos))
        elif rid == _BOUNDSHEET:
            offset = struct.unpack_from("<I", data, 0)[0]
            cch, flags = data[6], data[7]
            raw = data[8:8 + cch * (2 if flags & 1 else 1)]
            sheets.append((raw.decode("utf-16-le" if flags & 1 else "latin-1"), offset))
        elif rid == _EOF:
            break  # end of the workbook-globals substream
    if not sheets:
        raise UnsupportedXls("no worksheets")
    if isinstance(sheet, int):
        if sheet >= len(sheets):
            raise KeyError(f"sheet {sheet} not found")
        offset = sheets[sheet][1]
    else:
        match = [o for name, o in sheets if name == sheet]
        if not match:
            raise KeyError(f"sheet {sheet!r} not found (have {[n for n, _ in sheets]})")
        offset = match[0]

    cells: dict[tuple[int, int], object] = {}
    depth = 0
    for rid, _, data in _records(stream, offset):
        if rid == _BOF:
            depth += 1
        elif rid == _EOF:
            depth -= 1
            if depth <= 0:
                break
        elif depth == 1:
            if rid == _LABELSST:
                r, c, _xf, i = struct.unpack_from("<HHHI", data, 0)
                cells[r, c] = strings[i] if i < len(strings) else None
            elif rid == _NUMBER:
                r, c = struct.unpack_from("<HH", data, 0)
                cells[r, c] = struct.unpack_from("<d", data, 6)[0]
            elif rid == _RK:
                r, c = struct.unpack_from("<HH", data, 0)
                cells[r, c] = _rk(struct.unpack_from("<I", data, 6)[0])
            elif rid == _MULRK:
                r, c0 = struct.unpack_from("<HH", data, 0)
                n = (len(data) - 6) // 6
                for k in range(n):
                    cells[r, c0 + k] = _rk(struct.unpack_from("<I", data, 4 + 6 * k + 2)[0])
            elif rid == _LABEL:
                r, c = struct.unpack_from("<HH", data, 0)
                cells[r, c] = _inline_string(data, 6)
    if not cells:
        return []
    n_rows = max(r for r, _ in cells) + 1
    n_cols = max(c for _, c in cells) + 1
    rows: list[list] = [[None] * n_cols for _ in range(n_rows)]
    for (r, c), v in cells.items():
        rows[r][c] = v
    return rows
