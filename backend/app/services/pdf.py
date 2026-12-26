"""A small PDF writer for plain reports in English: text, lines and tables on A4, with the fonts every PDF reader has."""
import zlib

W, H, EDGE = 595, 842, 48
# widths of Helvetica, in thousandths, for the characters 32 to 126
_W = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, *[556] * 10, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611,
      278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]


def clean(s: str) -> str:
    return s.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"').encode("latin-1", "replace").decode("latin-1")


def width(s: str, size: float, bold: bool = False) -> float:
    return sum(_W[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in s) * size / 1000 * (1.07 if bold else 1)


class Pdf:
    def __init__(self, footer: str):
        self.pages: list[list[str]] = []
        self.footer = footer
        self.page()

    def page(self) -> None:
        self.pages.append([])
        self.y = H - EDGE

    def put(self, x: float, y: float, s: str, size: float = 10.5, bold: bool = False, grey: float = 0.1) -> None:
        s = clean(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.pages[-1].append(f"BT /F{2 if bold else 1} {size} Tf {grey} g {x:.1f} {y:.1f} Td ({s}) Tj ET")

    def text(self, s: str, size: float = 10.5, bold: bool = False, grey: float = 0.1, after: float = 6, wide: float = W - 2 * EDGE) -> None:
        line, lines = "", []
        for w in s.split():
            if line and width(f"{line} {w}", size, bold) > wide:
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        for x in [*lines, line]:
            if self.y < EDGE + 40:
                self.page()
            self.y -= size * 1.35
            self.put(EDGE, self.y, x, size, bold, grey)
        self.y -= after

    def table(self, head: list[str], rows: list[list], cols: list[float], last_bold: bool = False) -> None:
        """The first column is text; the others are figures and stand to the right."""
        def one(cells: list, bold: bool, fill: float | None) -> None:
            if self.y < EDGE + 50:
                self.page()
                if rows and cells is not head:
                    one(head, True, 0.9)
            self.y -= 16.5
            if fill is not None:
                self.pages[-1].append(f"{fill} g {EDGE} {self.y:.1f} {sum(cols):.1f} 16.5 re f")
            x = EDGE
            for i, (c, w) in enumerate(zip(cells, cols, strict=True)):
                s = str(c)
                self.put(x + 5 if not i else x + w - 5 - width(clean(s), 9.5, bold), self.y + 5, s, 9.5, bold)
                x += w
            self.pages[-1].append(f"0.8 G 0.5 w {EDGE} {self.y:.1f} m {EDGE + sum(cols):.1f} {self.y:.1f} l S")
        one(head, True, 0.9)
        for n, r in enumerate(rows):
            one(r, last_bold and n == len(rows) - 1, None)
        self.y -= 10

    def out(self, title: str) -> bytes:
        objs: list[bytes] = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        for n, p in enumerate(self.pages, 1):
            self.y = 0
            num = f"Page {n} of {len(self.pages)}"
            foot = f"BT /F1 8 Tf 0.4 g {EDGE} 28 Td ({clean(self.footer)}) Tj ET BT /F1 8 Tf 0.4 g {W - EDGE - width(num, 8):.1f} 28 Td ({num}) Tj ET"
            body = zlib.compress("\n".join([*p, foot]).encode("latin-1"))
            objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(body) + body + b"\nendstream")
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Contents {len(objs)} 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
            kids.append(f"{len(objs)} 0 R")
        objs[0] = b"<< /Type /Catalog /Pages 2 0 R /Lang (en) >>"
        objs[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
        objs.append(f"<< /Title ({clean(title)}) /Producer (Azad Ledger Agent) >>".encode("latin-1"))
        data, at = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", []
        for n, o in enumerate(objs, 1):
            at.append(len(data))
            data += b"%d 0 obj\n" % n + o + b"\nendobj\n"
        x = len(data)
        data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
        return data + b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, len(objs), x)
