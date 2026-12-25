"""Turns the app's simple text format into a Word file: headings, lists, tables, bold, and right-to-left lines for Urdu, Sindhi and Pashto."""
import io
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

INK, RED = RGBColor(0x1B, 0x23, 0x50), RGBColor(0xA0, 0x20, 0x20)
WIDTH = 17.0  # cm of text on an A4 page with 2 cm margins
BOLD = re.compile(r"(\*\*.+?\*\*)")
RTL = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")


def _runs(p, text: str, *, size: float | None = None) -> None:
    for part in BOLD.split(text):
        if not part:
            continue
        run = p.add_run(part.strip("*") if part.startswith("**") else part)
        run.bold = part.startswith("**") or None
        if size:
            run.font.size = Pt(size)


def _rtl(p, text: str, size: float = 13) -> None:
    pr = p._p.get_or_add_pPr()
    pr.append(OxmlElement("w:bidi"))
    run = p.add_run(text)
    rpr = run._r.get_or_add_rPr()
    fonts = OxmlElement("w:rFonts")
    for a in ("w:cs", "w:ascii", "w:hAnsi"):
        fonts.set(qn(a), "Times New Roman")
    rpr.append(fonts)
    for tag in ("w:sz", "w:szCs"):
        el = OxmlElement(tag)
        el.set(qn("w:val"), str(int(size * 2)))
        rpr.append(el)
    rpr.append(OxmlElement("w:rtl"))


def _shade(cell, colour: str) -> None:
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:color"), "auto")
    el.set(qn("w:fill"), colour)
    cell._tc.get_or_add_tcPr().append(el)


def _table(doc, lines: list[str]) -> None:
    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in lines if not re.fullmatch(r"\|[-|: ]+\|?", x.strip())]
    n = max(len(r) for r in rows)
    # wide columns for long text, narrow ones for dates and figures; a long code (a fingerprint) is allowed to break
    size = [max(7, min(90, max(len(r[i]) if i < len(r) else 0 for r in rows))) ** 0.75 for i in range(n)]
    widths = [WIDTH * s / sum(size) for s in size]
    t = doc.add_table(rows=0, cols=n)
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.LEFT, False
    for col, w in zip(t.columns, widths, strict=True):
        col.width = Cm(w)
    for k, row in enumerate(rows):
        cells = t.add_row().cells
        for i in range(n):
            c, text = cells[i], row[i] if i < len(row) else ""
            c.width = Cm(widths[i])
            p = c.paragraphs[0]
            p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(2)
            if re.fullmatch(r"[0-9a-f]{64}", text):
                text = " ".join(text[j:j + 16] for j in range(0, 64, 16))
            if len(RTL.findall(text)) > len(text) / 2:
                _rtl(p, text, 11)
            else:
                _runs(p, f"**{text}**" if k == 0 else text, size=9.5)
            if k == 0:
                _shade(c, "E1E5F5")
        if k == 0:
            head = OxmlElement("w:tblHeader")
            head.set(qn("w:val"), "true")
            t.rows[0]._tr.get_or_add_trPr().append(head)
        keep = OxmlElement("w:cantSplit")
        t.rows[k]._tr.get_or_add_trPr().append(keep)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def _page_number(p) -> None:
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        run = p.add_run()
        run.font.size = Pt(9)
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def to_docx(title: str, text: str, header: str) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2)
    base = doc.styles["Normal"]
    base.font.name, base.font.size = "Calibri", Pt(11)
    base.paragraph_format.space_after = Pt(6)
    for name, size, before in (("Heading 1", 17, 0), ("Heading 2", 13, 14), ("Heading 3", 11.5, 10)):
        st = doc.styles[name]
        st.font.name, st.font.size, st.font.bold, st.font.color.rgb = "Calibri", Pt(size), True, INK
        fonts = st.element.get_or_add_rPr().get_or_add_rFonts()
        for a in [k for k in fonts.attrib if k.endswith("Theme")]:  # otherwise the template's own heading font wins
            del fonts.attrib[a]
        st.paragraph_format.space_before, st.paragraph_format.space_after, st.paragraph_format.keep_with_next = Pt(before), Pt(5), True
    top = sec.header.paragraphs[0].add_run(header)
    top.font.size, top.font.color.rgb = Pt(9), RED
    foot = sec.footer.paragraphs[0]
    foot.add_run(f"{title}   Page ").font.size = Pt(9)
    _page_number(foot)
    lines, i = text.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            _table(doc, lines[i:j])
            i = j
            continue
        i += 1
        if line.startswith("> ") or not line.strip():  # the banner is in the header of every page
            continue
        if m := re.match(r"(#{1,3}) (.+)", line):
            doc.add_heading(m[2], level=len(m[1]))
        elif m := re.match(r"@(ur|sd|ps|en) (.*)", line):
            p = doc.add_paragraph()
            _rtl(p, m[2]) if m[1] != "en" else _runs(p, m[2])
        elif line.startswith("- "):
            _runs(doc.add_paragraph(style="List Bullet"), line[2:])
        elif m := re.match(r"(\d+)\. (.+)", line):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.9), Cm(-0.9)
            p.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))
            _runs(p, f"{m[1]}.\t{m[2]}")
        elif len(RTL.findall(line)) > len(line) / 2:
            _rtl(doc.add_paragraph(), line)
        else:
            p = doc.add_paragraph()
            _runs(p, line)
            p.paragraph_format.keep_with_next = bool(re.fullmatch(r"\*\*[^*]+\*\*", line)) or None  # a bold line is the title of what follows
    doc.core_properties.title, doc.core_properties.author = title, "Azad Ledger Agent"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
