"""Convert report/rapport.md into report/rapport.docx (python-docx).

Supports the subset of Markdown used in the report: headings, paragraphs,
bullet lists (2 levels), numbered lists, tables, images, block quotes, fenced
code blocks and inline **bold**, *italic*, `code` and [links](url).

The layout follows the project identity (evaguard/theme.py), shared with the
slide deck: a dark cover page showing the P2P lab topology, Poppins SemiBold
headings under a teal hexagon kicker, Segoe UI body text, Consolas for code and
labels, ruled tables with an ink header row and the EVA-Guard rows in teal.

Word fills the table of contents when the document is opened (or when the
fields are updated, as scripts/export_docs.ps1 does before exporting the PDF).

Usage:  python -X utf8 scripts/build_report.py [input.md] [output.docx]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaguard import theme as T  # noqa: E402

SRC = ROOT / "report" / "rapport.md"
DST = ROOT / "report" / "rapport.docx"
COVER = ROOT / "report" / "assets" / "cover_network.png"

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\*[^*\s][^*]*\*)")
STAR = ""  # placeholder for escaped \*

# --- identity ----------------------------------------------------------------
HEAD = "Poppins SemiBold"
BODY, BODY_LIGHT = T.BODY, "Segoe UI Light"
MONO = T.MONO
SYMBOL = "Segoe UI Symbol"
HEX = "⬢"            # black hexagon, the motif used on the slides
WHITE = "#FFFFFF"
ON_DARK = "#C9D1D5"       # secondary text on the ink cover
SOFT_DARK = "#8A979F"     # tertiary text on the ink cover
CALLOUT = "#EEF9F7"       # block quotes

PAGE_W, PAGE_H = 21.0, 29.7
MARGIN_X, MARGIN_Y = 2.3, 2.2
TEXT_WIDTH_CM = PAGE_W - 2 * MARGIN_X
MAX_FIG_H_CM = 19.0
BODY_PT = 10.5

KICKERS = {"résumé": "Synthèse", "références": "Sources"}

# canonical child order of the WordprocessingML property elements we touch
RPR_ORDER = ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike",
             "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden",
             "color", "spacing", "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect",
             "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout",
             "specVanish", "oMath"]
PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
             "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
             "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd",
             "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
             "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle",
             "rPr", "sectPr", "pPrChange"]
TCPR_ORDER = ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
              "textDirection", "tcFitText", "vAlign", "hideMark"]
TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
               "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd",
               "tblLayout", "tblCellMar", "tblLook"]


# --------------------------------------------------------------------------- xml helpers
def hx(color: str) -> str:
    return color.lstrip("#").upper()


def rgb(color: str) -> RGBColor:
    return RGBColor.from_string(hx(color))


def child(parent, tag: str):
    """Return the w:<tag> child of parent, creating it if needed (order fixed later)."""
    el = parent.find(qn(f"w:{tag}"))
    if el is None:
        el = OxmlElement(f"w:{tag}")
        parent.append(el)
    return el


def set_fonts(rpr, name: str):
    """Pin a font on every script slot and drop theme fonts, which would win otherwise."""
    rf = child(rpr, "rFonts")
    for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        rf.attrib.pop(qn(f"w:{a}"), None)
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        rf.set(qn(f"w:{a}"), name)


def set_shading(parent, color: str):
    shd = child(parent, "shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hx(color))


def set_borders(parent, tag: str, **sides):
    """sides: name=(size_eighths_pt, color, space_pt) or None for no border."""
    box = child(parent, tag)
    for name, spec in sides.items():
        el = child(box, name)
        if spec is None:
            el.set(qn("w:val"), "nil")
            continue
        size, color, space = spec
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(size))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), hx(color))


def reorder(el, order: list[str]):
    rank = {qn(f"w:{t}"): k for k, t in enumerate(order)}
    kids = sorted(el, key=lambda c: rank.get(c.tag, len(order)))
    for c in kids:
        el.remove(c)
    for c in kids:
        el.append(c)


def normalize(root):
    """Put property children back in schema order (Word rejects out-of-order XML)."""
    for tag, order in (("rPr", RPR_ORDER), ("pPr", PPR_ORDER), ("tcPr", TCPR_ORDER),
                       ("tblPr", TBLPR_ORDER)):
        for el in root.iter(qn(f"w:{tag}")):
            reorder(el, order)
    for box in ("pBdr", "tblBorders", "tcBorders"):
        for el in root.iter(qn(f"w:{box}")):
            reorder(el, ["top", "left", "start", "bottom", "right", "end", "between", "bar",
                         "insideH", "insideV"])


# --------------------------------------------------------------------------- run helpers
def run(p, text: str, font: str = BODY, size: float | None = None, color: str | None = None,
        bold: bool | None = None, italic: bool | None = None, spacing: float | None = None,
        chip: str | None = None):
    r = p.add_run(text)
    rpr = r._r.get_or_add_rPr()
    set_fonts(rpr, font)
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = rgb(color)
    r.bold = bold
    r.italic = italic
    if spacing:
        child(rpr, "spacing").set(qn("w:val"), str(int(spacing * 20)))
    if chip:
        set_shading(rpr, chip)
    return r


def add_hyperlink(paragraph, url: str, text: str, size=None, color=T.TEAL_DARK):
    r_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    c = OxmlElement("w:color")
    c.set(qn("w:val"), hx(color))
    rpr.append(c)
    if size:
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), str(int(size * 2)))
        rpr.append(sz)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    link.append(r)
    paragraph._p.append(link)


def add_inline(paragraph, text: str, size: float | None = None, bold=False, italic=False,
               color: str | None = None, dark=False):
    """Add Markdown inline text to a paragraph as formatted runs."""
    text = text.replace("\\*", STAR)
    code_size = (size or BODY_PT) - 0.8
    for part in INLINE.split(text):
        if not part:
            continue
        part_bold, part_italic, code, link = bold, italic, False, None
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            part, part_bold = part[2:-2], True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            part, code = part[1:-1], True
        elif part.startswith("[") and "](" in part and part.endswith(")"):
            label, url = part[1:-1].split("](", 1)
            link = (label.replace("`", "").replace(STAR, "*"), url)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            part, part_italic = part[1:-1], True
        if link:
            label, url = link
            if url.startswith("http"):
                add_hyperlink(paragraph, url, label, size, T.TEAL_NEON if dark else T.TEAL_DARK)
            else:
                run(paragraph, label, MONO, code_size, T.TEAL_NEON if dark else T.TEAL_DARK)
            continue
        part = part.replace(STAR, "*")
        if code:
            run(paragraph, part, MONO, code_size, T.TEAL_NEON if dark else T.TEAL_DARK,
                bold=part_bold or None, chip=None if dark else T.PAPER)
        else:
            run(paragraph, part, BODY, size, color, bold=part_bold or None,
                italic=part_italic or None)


def add_field(paragraph, instr: str, placeholder: str = "", **fmt):
    """Insert a Word field (PAGE, TOC ...)."""
    def raw():
        r = run(paragraph, "", **fmt)
        return r._r

    raw().append(_fld("begin"))
    code = OxmlElement("w:instrText")
    code.set(qn("xml:space"), "preserve")
    code.text = instr
    raw().append(code)
    raw().append(_fld("separate"))
    run(paragraph, placeholder, **fmt)
    raw().append(_fld("end"))


def _fld(kind: str):
    el = OxmlElement("w:fldChar")
    el.set(qn("w:fldCharType"), kind)
    return el


def para_fmt(p, before=None, after=None, line=None, keep=None, align=None, left=None, right=None):
    pf = p.paragraph_format
    if before is not None:
        pf.space_before = Pt(before)
    if after is not None:
        pf.space_after = Pt(after)
    if line is not None:
        pf.line_spacing = line
    if keep is not None:
        pf.keep_with_next = keep
    if align is not None:
        p.alignment = align
    if left is not None:
        pf.left_indent = Cm(left)
    if right is not None:
        pf.right_indent = Cm(right)
    return p


def split_row(line: str) -> list[str]:
    line = line.strip().strip("|")
    cells, cur, in_code = [], "", False
    for ch in line:
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
    cells.append(cur.strip())
    return cells


# --------------------------------------------------------------------------- document parts
def setup_styles(doc):
    styles = doc.styles
    # document defaults: drop the theme fonts (Calibri/Cambria) everywhere
    defaults = styles.element.find(qn("w:docDefaults"))
    if defaults is not None:
        rpr = defaults.find(f"{qn('w:rPrDefault')}/{qn('w:rPr')}")
        if rpr is not None:
            set_fonts(rpr, BODY)

    normal = styles["Normal"]
    set_fonts(normal.element.get_or_add_rPr(), BODY)
    normal.font.size = Pt(BODY_PT)
    normal.font.color.rgb = rgb(T.GRAPHITE)
    para_fmt(normal, before=0, after=6, line=1.2)

    for name, size, before, after in (("Heading 1", 21, 0, 14), ("Heading 2", 13.5, 16, 5),
                                      ("Heading 3", 11.5, 12, 4), ("Title", 30, 0, 0)):
        st = styles[name]
        set_fonts(st.element.get_or_add_rPr(), HEAD)
        st.font.size = Pt(size)
        st.font.bold = False
        st.font.italic = False
        st.font.color.rgb = rgb(T.INK)
        para_fmt(st, before=before, after=after, line=1.05, keep=True)
    set_borders(styles["Heading 1"].element.get_or_add_pPr(), "pBdr", bottom=(6, T.LINE, 8))

    for name in ("List Bullet", "List Bullet 2"):
        para_fmt(styles[name], after=3, line=1.15)

    # teal bullets
    numbering = doc.part.numbering_part.element
    for lvl in numbering.iter(qn("w:lvl")):
        fmt = lvl.find(qn("w:numFmt"))
        if fmt is not None and fmt.get(qn("w:val")) == "bullet":
            rpr = child(lvl, "rPr")
            c = child(rpr, "color")
            c.set(qn("w:val"), hx(T.TEAL))


def build_cover(doc, title: str, lines: list[str]):
    """Full-bleed ink page: kicker, title, subtitle, lab topology, team."""
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(PAGE_W), Cm(PAGE_H)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(0)
    sec.header_distance = sec.footer_distance = Cm(0)

    table = doc.add_table(rows=1, cols=1)
    tbl_pr = table._tbl.tblPr
    set_borders(tbl_pr, "tblBorders", top=None, left=None, bottom=None, right=None,
                insideH=None, insideV=None)
    mar = child(tbl_pr, "tblCellMar")
    for side, cm in (("top", 2.4), ("left", 2.3), ("bottom", 1.6), ("right", 2.3)):
        el = child(mar, side)
        el.set(qn("w:w"), str(int(cm * 567)))
        el.set(qn("w:type"), "dxa")
    layout = child(tbl_pr, "tblLayout")
    layout.set(qn("w:type"), "fixed")
    # Word (compat < 15) pulls the table left by its cell margin; push it back to x = 0
    ind = child(tbl_pr, "tblInd")
    ind.set(qn("w:w"), str(int(2.3 * 567)))
    ind.set(qn("w:type"), "dxa")
    row = table.rows[0]
    row.height = Cm(PAGE_H - 0.25)
    row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
    cell = row.cells[0]
    cell.width = Cm(PAGE_W)
    table.columns[0].width = Cm(PAGE_W)
    set_shading(cell._tc.get_or_add_tcPr(), T.INK)

    if " — " in title:
        name, subtitle = title.split(" — ", 1)
    else:
        name, subtitle = title, ""
    kicker = next((s for s in lines if not s.lower().startswith("équipe")), "")
    team = [s for s in lines if s.lower().startswith("équipe")]

    p = cell.paragraphs[0]
    para_fmt(p, after=0, line=1.0)
    run(p, HEX, SYMBOL, 12, T.TEAL_NEON)
    run(p, "   " + kicker.replace("—", "·").upper(), MONO, 8.5, T.TEAL_NEON, bold=True, spacing=2.2)

    p = para_fmt(cell.add_paragraph(), before=54, after=0, line=0.95)
    run(p, name, HEAD, 46, WHITE)
    if subtitle:
        p = para_fmt(cell.add_paragraph(), before=8, after=0, line=1.1)
        run(p, subtitle, BODY_LIGHT, 17, ON_DARK)
    p = para_fmt(cell.add_paragraph(), before=16, after=0)
    run(p, "ECLIPSE  ·  DOS P2P  ·  INONDATION RPC", MONO, 8.5, T.TEAL_NEON, spacing=1.6)

    p = para_fmt(cell.add_paragraph(), before=22, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    p.add_run().add_picture(str(COVER), width=Cm(10.2))

    p = para_fmt(cell.add_paragraph(), before=20, after=2, line=1.0)
    set_borders(p._p.get_or_add_pPr(), "pBdr", top=(4, "#2A353C", 10))
    for s in team:
        add_inline(p, s, size=11, color=WHITE)
    p = para_fmt(cell.add_paragraph(), before=4, after=0, line=1.0)
    run(p, "LABORATOIRES RÉELS SUR 127.0.0.1  ·  GETH 1.17", MONO, 7.5, SOFT_DARK, spacing=1.4)

    # new section for the body; the paragraph that carries the cover's section
    # break is shrunk to 1 pt and inked so no white strip shows under the table
    body = doc.add_section(WD_SECTION.NEW_PAGE)
    brk = doc.paragraphs[-1]
    ppr = brk._p.get_or_add_pPr()
    sp = child(ppr, "spacing")
    for k, v in (("before", "0"), ("after", "0"), ("line", "20"), ("lineRule", "exact")):
        sp.set(qn(f"w:{k}"), v)
    set_shading(ppr, T.INK)
    child(child(ppr, "rPr"), "sz").set(qn("w:val"), "2")

    body.left_margin = body.right_margin = Cm(MARGIN_X)
    body.top_margin = body.bottom_margin = Cm(MARGIN_Y)
    body.header_distance = Cm(1.0)
    body.footer_distance = Cm(1.0)
    return body


def build_footer(section):
    section.footer.is_linked_to_previous = False
    p = section.footer.paragraphs[0]
    para_fmt(p, before=0, after=0, line=1.0)
    set_borders(p._p.get_or_add_pPr(), "pBdr", top=(4, T.LINE, 6))
    p.paragraph_format.tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM), WD_TAB_ALIGNMENT.RIGHT)
    run(p, HEX, SYMBOL, 8, T.TEAL)
    run(p, "  EVA-GUARD", MONO, 7.5, T.INK, bold=True, spacing=1.5)
    run(p, "   Détection et confirmation agentiques · nœuds Ethereum", BODY, 7.5, T.MUTED)
    run(p, "\t", BODY, 7.5)
    add_field(p, "PAGE", "1", font=MONO, size=8, color=T.INK, bold=True)


def kicker(doc, label: str, page_break: bool = True):
    p = doc.add_paragraph()
    para_fmt(p, before=0, after=3, line=1.0, keep=True)
    p.paragraph_format.page_break_before = page_break
    run(p, HEX, SYMBOL, 11, T.TEAL)
    run(p, "   " + label.upper(), MONO, 8.5, T.TEAL_DARK, bold=True, spacing=2.2)


def heading(doc, title: str, level: int):
    """level 1 or 2; a leading section number is drawn in teal."""
    h = doc.add_heading(level=level)
    m = re.match(r"^((?:\d+\.)+\d*|[A-Z]\.\d+)\s+(.*)$", title)
    if m:
        run(h, m.group(1) + " ", HEAD, None, T.TEAL_DARK)
        title = m.group(2)
    add_inline(h, title)
    for r in h.runs:  # keep heading runs in the heading font (code spans stay mono)
        rpr = r._r.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is not None and rf.get(qn("w:ascii")) == BODY:
            set_fonts(rpr, HEAD)
    return h


def section_label(title: str) -> str:
    m = re.match(r"^(\d+)\.\s", title)
    if m:
        return f"Section {int(m.group(1)):02d}"
    m = re.match(r"^(Annexe\s+[A-Z])\b", title)
    if m:
        return m.group(1)
    return KICKERS.get(title.strip().lower(), "EVA-Guard")


def add_table(doc, rows: list[list[str]]):
    header, body = rows[0], rows[1:]
    ncols = len(header)
    table = doc.add_table(rows=1 + len(body), cols=ncols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = table._tbl.tblPr
    set_borders(tbl_pr, "tblBorders", top=(8, T.INK, 0), left=None, bottom=(8, T.INK, 0),
                right=None, insideH=(4, T.LINE, 0), insideV=None)
    mar = child(tbl_pr, "tblCellMar")
    for side, tw in (("top", 45), ("left", 85), ("bottom", 45), ("right", 85)):
        el = child(mar, side)
        el.set(qn("w:w"), str(tw))
        el.set(qn("w:type"), "dxa")
    size = 8.5 if ncols <= 6 else 7.5
    for i, row in enumerate([header] + body):
        is_head = i == 0
        highlight = not is_head and row[0].startswith("**EVA-Guard")
        fill = T.INK if is_head else T.TEAL_SOFT if highlight else T.PAPER if i % 2 == 0 else None
        if is_head:
            tr_pr = table.rows[0]._tr.get_or_add_trPr()
            child(tr_pr, "tblHeader")
        for j in range(ncols):
            cell = table.rows[i].cells[j]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            para_fmt(p, before=0, after=0, line=1.1)
            text = row[j] if j < len(row) else ""
            if is_head:
                add_inline(p, text, size=size, bold=True, color=WHITE, dark=True)
            else:
                add_inline(p, text, size=size, color=T.INK if highlight else None)
            if fill:
                set_shading(cell._tc.get_or_add_tcPr(), fill)
    para_fmt(doc.add_paragraph(), before=0, after=4, line=1.0)


class Figures:
    def __init__(self):
        self.n = 0

    def add(self, doc, md_dir: Path, alt: str, rel: str):
        path = (md_dir / rel).resolve()
        if not path.exists():
            add_inline(doc.add_paragraph(), f"[figure manquante : {rel}]", italic=True)
            return
        w_px, h_px = Image.open(path).size
        width = min(TEXT_WIDTH_CM, MAX_FIG_H_CM * w_px / h_px)
        self.n += 1
        p = para_fmt(doc.add_paragraph(), before=8, after=4, line=1.0, keep=True,
                     align=WD_ALIGN_PARAGRAPH.CENTER)
        p.add_run().add_picture(str(path), width=Cm(width))
        cap = para_fmt(doc.add_paragraph(), before=0, after=12, line=1.1,
                       align=WD_ALIGN_PARAGRAPH.CENTER)
        run(cap, f"FIGURE {self.n:02d}", MONO, 7.5, T.TEAL_DARK, bold=True, spacing=1.2)
        run(cap, "   ", BODY, 8.5)
        add_inline(cap, alt, size=8.5, color=T.MUTED)


def code_block(doc, code: list[str]):
    p = para_fmt(doc.add_paragraph(), before=4, after=10, line=1.0, left=0.25, right=0.1)
    ppr = p._p.get_or_add_pPr()
    set_shading(ppr, T.PAPER)
    set_borders(ppr, "pBdr", top=(4, T.PAPER, 5), left=(24, T.TEAL, 8), bottom=(4, T.PAPER, 5),
                right=(4, T.PAPER, 6))
    run(p, "\n".join(code), MONO, 8.3, T.GRAPHITE)


def callout(doc, text: str):
    p = para_fmt(doc.add_paragraph(), before=4, after=12, line=1.2, left=0.25, right=0.1)
    ppr = p._p.get_or_add_pPr()
    set_shading(ppr, CALLOUT)
    set_borders(ppr, "pBdr", top=(4, CALLOUT, 6), left=(24, T.TEAL, 8), bottom=(4, CALLOUT, 6),
                right=(4, CALLOUT, 6))
    add_inline(p, text, size=9.5, color=T.GRAPHITE)


# --------------------------------------------------------------------------- main
def build(src: Path = SRC, dst: Path = DST):
    lines = src.read_text(encoding="utf-8").splitlines()
    doc = Document()
    setup_styles(doc)

    # cover: the '#' title plus the plain lines before the first '##'
    i, n = 0, len(lines)
    title, cover_lines = "", []
    while i < n and not lines[i].startswith("## "):
        s = lines[i].strip()
        if s.startswith("# "):
            title = s[2:].strip()
        elif s:
            cover_lines.append(s)
        i += 1
    body_section = build_cover(doc, title, cover_lines)
    build_footer(body_section)

    # table of contents page
    kicker(doc, "Plan du rapport", page_break=False)
    p = para_fmt(doc.add_paragraph(), before=0, after=16, line=1.0)
    set_borders(p._p.get_or_add_pPr(), "pBdr", bottom=(6, T.LINE, 8))
    run(p, "Sommaire", HEAD, 21, T.INK)
    add_field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u',
              "Clic droit ici puis « Mettre à jour le champ » pour afficher le sommaire.")

    md_dir = src.parent
    figures = Figures()
    para: list[str] = []

    def flush():
        if para:
            add_inline(doc.add_paragraph(), " ".join(s.strip() for s in para))
            para.clear()

    while i < n:
        line = lines[i]
        s = line.strip()

        if not s:
            flush()
            i += 1
            continue

        # fenced code block
        if s.startswith("```"):
            flush()
            i += 1
            code = []
            while i < n and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            code_block(doc, code)
            continue

        # headings
        m = re.match(r"^(#{2,4})\s+(.*)$", s)
        if m:
            flush()
            level, text = len(m.group(1)) - 1, m.group(2)
            if level == 1:
                kicker(doc, section_label(text))
            heading(doc, text, min(level, 3))
            i += 1
            continue

        # image
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", s)
        if m:
            flush()
            figures.add(doc, md_dir, m.group(1), m.group(2))
            i += 1
            continue

        # table
        if s.startswith("|"):
            flush()
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                row = lines[i].strip()
                if not re.match(r"^\|[\s:|-]+\|$", row):
                    rows.append(split_row(row))
                i += 1
            add_table(doc, rows)
            continue

        # block quote
        if s.startswith(">"):
            flush()
            quote = []
            while i < n and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            callout(doc, " ".join(quote))
            continue

        # bullet list item
        m = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if m:
            flush()
            style = "List Bullet 2" if len(m.group(1)) >= 2 else "List Bullet"
            add_inline(doc.add_paragraph(style=style), m.group(2))
            i += 1
            continue

        # numbered list item: keep the literal number (Word list numbering would
        # continue across separate lists)
        m = re.match(r"^(\s*)(\d+)\.\s+(.*)$", line)
        if m:
            flush()
            indent = 0.6 + (0.6 if len(m.group(1)) >= 2 else 0)
            p = para_fmt(doc.add_paragraph(), after=3, line=1.15, left=indent + 0.1)
            p.paragraph_format.first_line_indent = Cm(-0.6)
            p.paragraph_format.tab_stops.add_tab_stop(Cm(indent + 0.1))
            run(p, f"{m.group(2)}.\t", BODY, None, T.TEAL_DARK, bold=True)
            add_inline(p, m.group(3))
            i += 1
            continue

        para.append(line)
        i += 1

    flush()
    normalize(doc.element)
    normalize(doc.styles.element)
    normalize(doc.part.numbering_part.element)
    for sec in doc.sections:
        for part in (sec.header, sec.footer):
            if not part.is_linked_to_previous:
                normalize(part._element)
    dst.parent.mkdir(parents=True, exist_ok=True)
    doc.core_properties.title = title
    doc.core_properties.author = "Équipe EVA-Guard"
    doc.save(str(dst))
    return dst


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else DST
    out = build(src, dst)
    print(f"écrit : {out}")
