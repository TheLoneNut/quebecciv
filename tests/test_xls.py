"""The .xls reader: a synthetic BIFF8 workbook inside a synthetic OLE2 file (so no network and no fixture file)."""

import struct
import tempfile
import unittest
from pathlib import Path

from pipeline.core import xls

END, FREE, FATSECT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD


# --- a tiny writer, just enough to exercise the reader ---------------------------------------------------------------


def rec(rid, data=b""):
    return struct.pack("<HH", rid, len(data)) + data


def bof(kind):
    return rec(0x0809, struct.pack("<HHHHII", 0x0600, kind, 0x0DBB, 0x07CC, 0, 0x0600))


def rk_int(n, div100=False):
    return ((n << 2) | (3 if div100 else 2)) & 0xFFFFFFFF


def rk_float(x):
    return (struct.unpack("<Q", struct.pack("<d", x))[0] >> 32) & 0xFFFFFFFC


def sst(strings, split=None):
    """An SST record (+ CONTINUE) for `strings`. split = (index, n_chars): that string is cut after n_chars characters,
    and the rest goes into a CONTINUE record that opens with the one-byte flag."""
    body, cont, cut = b"", None, None
    for i, s in enumerate(strings):
        wide = any(ord(c) > 255 for c in s)
        enc = (lambda t: t.encode("utf-16-le")) if wide else (lambda t: t.encode("latin-1"))
        head = struct.pack("<HB", len(s), 1 if wide else 0)
        if split and split[0] == i:
            body += head + enc(s[:split[1]])
            cont = bytes([1 if wide else 0]) + enc(s[split[1]:])
            cut = len(body)
        elif cont is not None:
            cont += head + enc(s)
        else:
            body += head + enc(s)
    data = struct.pack("<II", len(strings), len(strings)) + body
    out = rec(0x00FC, data)
    if cont is not None:
        out += rec(0x003C, cont)
    return out


def boundsheet(offset, name):
    return rec(0x0085, struct.pack("<IBBBB", offset, 0, 0, len(name), 0) + name.encode("latin-1"))


def workbook(strings, sheets, split=None):
    """sheets = [(name, [cell records])]. Returns the Workbook stream bytes."""
    def globals_(offsets):
        return (bof(0x0005) + sst(strings, split) + b"".join(boundsheet(o, n) for o, (n, _) in zip(offsets, sheets))
                + rec(0x000A))

    bodies = [bof(0x0010) + b"".join(cells) + rec(0x000A) for _, cells in sheets]
    g = len(globals_([0] * len(sheets)))
    offsets, pos = [], g
    for b in bodies:
        offsets.append(pos)
        pos += len(b)
    return globals_(offsets) + b"".join(bodies)


def label_sst(r, c, i):
    return rec(0x00FD, struct.pack("<HHHI", r, c, 0, i))


def number(r, c, x):
    return rec(0x0203, struct.pack("<HHHd", r, c, 0, x))


def rk(r, c, v):
    return rec(0x027E, struct.pack("<HHHI", r, c, 0, v))


def mulrk(r, c0, values):
    return rec(0x00BD, struct.pack("<HH", r, c0) + b"".join(struct.pack("<HI", 0, v) for v in values)
               + struct.pack("<H", c0 + len(values) - 1))


def label(r, c, s):
    return rec(0x0204, struct.pack("<HHHHB", r, c, 0, len(s), 0) + s.encode("latin-1"))


def entry(name, kind, start, size):
    raw = name.encode("utf-16-le")
    head = raw.ljust(64, b"\0") + struct.pack("<HBBIII", len(raw) + 2 if raw else 0, kind, 1, FREE, FREE, FREE)
    return head + b"\0" * 16 + struct.pack("<I", 0) + b"\0" * 16 + struct.pack("<IQ", start, size)


def ole(stream, mini=False):
    """A compound file holding `stream` as "Workbook": in the regular sectors (padded past the 4096 cut-off) or, for
    `mini`, in the mini stream."""
    sector = 512
    empty = entry("", 0, 0, 0)
    if not mini:
        stream = stream.ljust(4096, b"\0")  # a stream below the cut-off would belong in the mini stream
        data = stream.ljust(-(-len(stream) // sector) * sector, b"\0")
        n = len(data) // sector
        fat = [FATSECT, END] + [3 + i for i in range(n - 1)] + [END]
        directory = entry("Root Entry", 5, END, 0) + entry("Workbook", 2, 2, len(stream)) + empty * 2
        first_mini, n_mini, body = END, 0, directory.ljust(sector, b"\0") + data
    else:
        assert len(stream) < 4096
        container = stream.ljust(-(-len(stream) // 64) * 64, b"\0")
        n_mini_sectors = len(container) // 64
        minifat = [i + 1 for i in range(n_mini_sectors - 1)] + [END]
        minifat_sector = struct.pack("<%dI" % len(minifat), *minifat).ljust(sector, b"\xff")
        data = container.ljust(-(-len(container) // sector) * sector, b"\0")
        n = len(data) // sector
        fat = [FATSECT, END, END] + [4 + i for i in range(n - 1)] + [END]
        directory = entry("Root Entry", 5, 3, len(container)) + entry("Workbook", 2, 0, len(stream)) + empty * 2
        first_mini, n_mini = 2, 1
        body = directory.ljust(sector, b"\0") + minifat_sector + data
    fat_sector = struct.pack("<%dI" % len(fat), *fat).ljust(sector, b"\xff")
    header = (xls.MAGIC + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
              + struct.pack("<IIIIIIIII", 0, 1, 1, 0, 4096, first_mini, n_mini, END, 0)
              + struct.pack("<I", 0) + b"\xff" * (4 * 108))
    assert len(header) == 512
    return header + fat_sector + body


STRINGS = ["Numéro du barrage", "Québec – Île", "x" * 50, "Ça va très bien – merci"]
SHEET1 = [
    label_sst(0, 0, 0), label_sst(0, 1, 1), number(0, 2, 48.3134888889),
    rk(1, 0, rk_int(1979)), rk(1, 1, rk_int(1234, div100=True)),
    mulrk(2, 0, [rk_int(7), rk_int(-5), rk_float(1.5)]),
    label(3, 1, "étiquette"),
    label_sst(4, 0, 2), label_sst(4, 1, 3),
]
SHEET2 = [number(0, 0, 99.0)]


class XlsTest(unittest.TestCase):
    def read(self, mini=False, split=None, sheet=0, sheets=None):
        stream = workbook(STRINGS, sheets or [("Feuille 1", SHEET1), ("Autre", SHEET2)], split)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.xls"
            p.write_bytes(ole(stream, mini))
            return xls.read_xls(p, sheet)

    def test_numbers_text_and_blanks(self):
        for mini in (False, True):
            with self.subTest(mini=mini):
                rows = self.read(mini=mini)
                self.assertEqual(rows[0], ["Numéro du barrage", "Québec – Île", 48.3134888889])
                self.assertEqual(rows[1], [1979.0, 12.34, None])  # RK integer, and RK divided by 100
                self.assertEqual(rows[2], [7.0, -5.0, 1.5])  # MULRK: an integer, a negative one, an IEEE double
                self.assertEqual(rows[3], [None, "étiquette", None])  # an empty cell is None; LABEL is read too
                self.assertEqual(len(rows), 5)

    def test_a_shared_string_continued_in_the_next_record(self):
        for index, cut in ((2, 20), (3, 7)):  # an 8-bit string and a UTF-16 one, each cut inside its characters
            with self.subTest(index=index):
                rows = self.read(split=(index, cut))
                self.assertEqual(rows[4], ["x" * 50, "Ça va très bien – merci", None])  # rows are padded to the sheet's width
                self.assertEqual(rows[0][:2], ["Numéro du barrage", "Québec – Île"])  # the strings before it are intact

    def test_sheet_by_name_and_position(self):
        self.assertEqual(self.read(sheet="Autre"), [[99.0]])
        self.assertEqual(self.read(sheet=1), [[99.0]])
        with self.assertRaises(KeyError):
            self.read(sheet="Nope")
        with self.assertRaises(KeyError):
            self.read(sheet=5)

    def test_rk_values(self):
        self.assertEqual(xls._rk(rk_int(-1)), -1.0)
        self.assertEqual(xls._rk(rk_int(250, div100=True)), 2.5)
        self.assertEqual(xls._rk(rk_float(0.125)), 0.125)

    def test_rejects_what_is_not_a_binary_xls(self):
        for blob in (b"PK\x03\x04 an xlsx", b"<html><body>saved as .xls</body></html>", b""):
            with self.subTest(blob=blob[:8]):
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d) / "t.xls"
                    p.write_bytes(blob)
                    with self.assertRaises(xls.UnsupportedXls):
                        xls.read_xls(p)

    def test_rejects_an_older_biff_workbook(self):
        old = bof(0x0005).replace(struct.pack("<H", 0x0600), struct.pack("<H", 0x0500), 1) + rec(0x000A)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.xls"
            p.write_bytes(ole(old))
            with self.assertRaises(xls.UnsupportedXls):
                xls.read_xls(p)


if __name__ == "__main__":
    unittest.main()
