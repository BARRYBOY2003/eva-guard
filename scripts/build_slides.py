"""Build the presentation report/presentation.pptx (python-pptx, 16:9).

Figures come from results/figures (run scripts/run_all.py first),
results/lab/figures (run scripts/lab_evaluate.py after the RPC-lab campaign) and
results/p2p/figures (run scripts/p2p_evaluate.py after the P2P-lab campaign). The cover
illustration comes from scripts/make_cover.py and the appendix screenshots from
report/captures. Each slide has speaker notes in French with the suggested presenter
(Personne 1-4, see the team split in README.md).

Visual identity (shared with the figures and the report, see evaguard/theme.py):
dark graphite title and closing slides, white content slides, one teal accent and a
coral accent reserved for attacks; Poppins SemiBold titles, Segoe UI body text,
Consolas for labels and numbers; a small teal hexagon marks each slide's section.

Usage:  python -X utf8 scripts/build_slides.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaguard import theme as T  # noqa: E402

FIG = ROOT / "results" / "figures"
LAB = ROOT / "results" / "lab" / "figures"
P2P = ROOT / "results" / "p2p" / "figures"
CAP = ROOT / "report" / "captures"
COVER = ROOT / "report" / "assets" / "cover_network.png"
OUT = ROOT / "report" / "presentation.pptx"


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h.lstrip("#"))


INK, GRAPHITE, MUTED, LINE = rgb(T.INK), rgb(T.GRAPHITE), rgb(T.MUTED), rgb(T.LINE)
PAPER, TEAL, TEAL_DARK, TEAL_NEON = rgb(T.PAPER), rgb(T.TEAL), rgb(T.TEAL_DARK), rgb(T.TEAL_NEON)
TEAL_SOFT, CORAL, WHITE = rgb(T.TEAL_SOFT), rgb(T.CORAL), RGBColor(0xFF, 0xFF, 0xFF)
ON_DARK = rgb("#C9D1D5")      # body text on dark slides
CARD_DARK = rgb("#1B2328")    # panels on dark slides

HEAD = "Poppins SemiBold"
BODY, BODY_SB, BODY_LIGHT = "Segoe UI", "Segoe UI Semibold", "Segoe UI Light"
MONO = T.MONO

W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)
CW = W - 2 * MARGIN           # content width
TOP = Inches(1.45)            # content starts below kicker + title
BOTTOM = Inches(6.95)         # content ends above the footer
CH = BOTTOM - TOP

prs = Presentation()
prs.slide_width, prs.slide_height = W, H
BLANK = prs.slide_layouts[6]
_pages: list = []             # (paragraph, dark) of every page number, filled at the end
_count = 0


# --------------------------------------------------------------------------- text helpers
_NBSP = ((" %", " %"), (" :", " :"), (" ;", " ;"), (" ?", " ?"),
         (" !", " !"), (" »", " »"), ("« ", "« "))


def _run(paragraph, text, size, color, font, spacing=None):
    """One run; French spaces before % : ; ? ! » become non-breaking (no orphan '%')."""
    for a, b in _NBSP:
        text = text.replace(a, b)
    r = paragraph.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.name = font
    r.font.bold = False
    r.font.color.rgb = color
    rpr = r._r.get_or_add_rPr()
    rpr.set("lang", "fr-FR")
    if spacing is not None:
        rpr.set("spc", str(spacing))
    return r


def runs(paragraph, text, size, color=GRAPHITE, font=BODY, bold_font=BODY_SB, bold_color=None,
         spacing=None):
    """Add text where **segments** use the semibold face (and optional colour)."""
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            _run(paragraph, part[2:-2], size, bold_color or color, bold_font, spacing)
        else:
            _run(paragraph, part, size, color, font, spacing)


def textbox(s, left, top, width, height, anchor=MSO_ANCHOR.TOP):
    tb = s.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    return tb, tf


def _bullet(p, char, color: RGBColor, level):
    """Real hanging-indent bullet (pPr children must follow spacing elements)."""
    ppr = p._p.get_or_add_pPr()
    ppr.set("marL", str(int(Inches(0.3 + 0.34 * level))))
    ppr.set("indent", str(int(-Inches(0.26))))
    clr = etree.SubElement(ppr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", str(color))
    etree.SubElement(ppr, qn("a:buSzPct")).set("val", "100000")
    etree.SubElement(ppr, qn("a:buFont")).set("typeface", "Segoe UI Symbol")
    etree.SubElement(ppr, qn("a:buChar")).set("char", char)


def bullets(s, items, left, top, width, height, size=18, dark=False, gap=0.5):
    """items: str or (str, level). Level 0 = teal square, level 1 = grey dash."""
    _, tf = textbox(s, left, top, width, height)
    for k, it in enumerate(items):
        text, level = (it, 0) if isinstance(it, str) else it
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        sz = size - 2 * level
        p.space_after = Pt(sz * gap)
        p.line_spacing = 1.05
        if level == 0:
            _bullet(p, "▪", TEAL_NEON if dark else TEAL, 0)
            runs(p, text, sz, WHITE if dark else GRAPHITE,
                 bold_color=TEAL_NEON if dark else INK)
        else:
            _bullet(p, "–", MUTED, level)
            runs(p, text, sz, ON_DARK if dark else MUTED, bold_color=WHITE if dark else GRAPHITE)
    return tf


def mono(s, text, left, top, width, height, size=9.5, color=MUTED, align=PP_ALIGN.LEFT,
         spacing=60):
    _, tf = textbox(s, left, top, width, height)
    p = tf.paragraphs[0]
    p.alignment = align
    _run(p, text, size, color, MONO, spacing)
    return tf


def hexagon(s, left, top, size, color):
    hx = s.shapes.add_shape(MSO_SHAPE.HEXAGON, left, top, size, int(size * 0.88))
    hx.fill.solid()
    hx.fill.fore_color.rgb = color
    hx.line.fill.background()
    hx.shadow.inherit = False
    return hx


def panel(s, left, top, width, height, fill=PAPER, radius=0.06, line=None):
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    box.adjustments[0] = radius
    box.fill.solid()
    box.fill.fore_color.rgb = fill
    if line is None:
        box.line.fill.background()
    else:
        box.line.color.rgb = line
        box.line.width = Pt(1.25)
    box.shadow.inherit = False
    return box


# --------------------------------------------------------------------------- slide frame
def new_slide(presenter: str, notes: str, dark=False):
    global _count
    _count += 1
    s = prs.slides.add_slide(BLANK)
    if dark:
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = INK
    s.notes_slide.notes_text_frame.text = f"[{presenter}]\n{notes}"
    return s


def footer(s, dark=False):
    col = rgb("#6B7880") if dark else MUTED
    mono(s, "EVA-GUARD", MARGIN, Inches(7.08), Inches(3), Inches(0.25), 9, col, spacing=200)
    tf = mono(s, "", W - MARGIN - Inches(2), Inches(7.08), Inches(2), Inches(0.25), 9, col,
              align=PP_ALIGN.RIGHT)
    _pages.append((tf.paragraphs[0], col))


def kicker(s, text, top=Inches(0.4), dark=False):
    hexagon(s, MARGIN, top + Inches(0.01), Inches(0.19), TEAL_NEON if dark else TEAL)
    mono(s, text.upper(), MARGIN + Inches(0.32), top - Inches(0.02), Inches(10), Inches(0.3), 10.5,
         TEAL_NEON if dark else TEAL_DARK, spacing=180)


def slide(title: str, presenter: str, section: str, notes: str, dark=False):
    s = new_slide(presenter, notes, dark)
    kicker(s, f"{presenter} · {section}", dark=dark)
    _, tf = textbox(s, MARGIN, Inches(0.68), CW, Inches(0.62))
    _run(tf.paragraphs[0], title, 26, WHITE if dark else INK, HEAD)
    footer(s, dark)
    return s


# --------------------------------------------------------------------------- content blocks
def image(s, path: Path, left, top, max_w, max_h, valign="middle", border=False):
    w, h = Image.open(path).size
    scale = min(max_w / w, max_h / h)
    pw, ph = int(w * scale), int(h * scale)
    x = left + (max_w - pw) // 2
    y = top + ((max_h - ph) // 2 if valign == "middle" else 0)
    pic = s.shapes.add_picture(str(path), x, y, pw, ph)
    if border:
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
    return x, y, pw, ph


def table(s, rows, left, top, width, height, size=14, highlight_last=False, col_widths=None,
          dark_head=True):
    nr, nc = len(rows), len(rows[0])
    shape = s.shapes.add_table(nr, nc, left, top, width, height)
    sid = shape._element.graphic.graphicData.tbl.tblPr.find(qn("a:tableStyleId"))
    if sid is not None:
        sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # "No Style, No Grid"
    t = shape.table
    head_h = Inches(0.5)
    t.rows[0].height = head_h
    for i in range(1, nr):
        t.rows[i].height = int((height - head_h) / (nr - 1))
    if col_widths:
        total = sum(col_widths)
        for j, cw in enumerate(col_widths):
            t.columns[j].width = int(width * cw / total)
    for i, row in enumerate(rows):
        hl = highlight_last and i == nr - 1
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.text = ""
            p = cell.text_frame.paragraphs[0]
            if i == 0:
                runs(p, val, size - 1, WHITE, font=BODY_SB)
            elif hl:
                runs(p, val, size, TEAL_DARK, font=BODY_SB)
            else:
                runs(p, val, size, GRAPHITE, bold_color=INK)
            cell.fill.solid()
            if i == 0:
                cell.fill.fore_color.rgb = INK if dark_head else GRAPHITE
            elif hl:
                cell.fill.fore_color.rgb = TEAL_SOFT
            else:
                cell.fill.fore_color.rgb = PAPER if i % 2 == 0 else WHITE
    return t


def callout(s, text, left, top, width, height, size=16, dark_slide=False):
    """Dark rounded box, white text, teal **highlights**."""
    box = panel(s, left, top, width, height, CARD_DARK if dark_slide else INK, radius=0.14)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.35)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    runs(p, text, size, WHITE, bold_color=TEAL_NEON)
    return box


def stat(s, value, label, left, top, width, height=Inches(1.2), color=TEAL_DARK, dark=False):
    panel(s, left, top, width, height, CARD_DARK if dark else PAPER)
    _, tf = textbox(s, left + Inches(0.2), top + Inches(0.12), width - Inches(0.3),
                    Inches(0.62), anchor=MSO_ANCHOR.MIDDLE)
    _run(tf.paragraphs[0], value, 30, TEAL_NEON if dark else color, HEAD)
    mono(s, label.upper(), left + Inches(0.2), top + height - Inches(0.42), width - Inches(0.3),
         Inches(0.3), 9, ON_DARK if dark else MUTED, spacing=80)


def card(s, left, top, width, height, head, body, accent=TEAL, size=16):
    panel(s, left, top, width, height)
    hexagon(s, left + Inches(0.25), top + Inches(0.28), Inches(0.2), accent)
    mono(s, head.upper(), left + Inches(0.58), top + Inches(0.24), width - Inches(0.7),
         Inches(0.3), 10, MUTED, spacing=100)
    _, tf = textbox(s, left + Inches(0.25), top + Inches(0.66), width - Inches(0.45),
                    height - Inches(0.8))
    runs(tf.paragraphs[0], body, size, INK, font=HEAD, bold_font=HEAD, bold_color=CORAL)
    return tf


def flow(s, labels, top, height=Inches(1.05), left=MARGIN, width=CW, size=13):
    """Row of rounded steps joined by chevrons; the last step is highlighted."""
    n = len(labels)
    gap = Inches(0.42)
    bw = int((width - gap * (n - 1)) / n)
    for i, lab in enumerate(labels):
        x = left + i * (bw + gap)
        last = i == n - 1
        box = panel(s, x, top, bw, height, TEAL_SOFT if last else PAPER, radius=0.12)
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.12)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        runs(p, lab, size, TEAL_DARK if last else GRAPHITE, bold_color=INK)
        if i < n - 1:
            ch = s.shapes.add_shape(MSO_SHAPE.CHEVRON, x + bw + Inches(0.13), top + height // 2
                                    - Inches(0.11), Inches(0.16), Inches(0.22))
            ch.fill.solid()
            ch.fill.fore_color.rgb = TEAL
            ch.line.fill.background()
            ch.shadow.inherit = False


def caption(s, text, left, top, width):
    mono(s, text, left, top, width, Inches(0.25), 9, MUTED, spacing=20)


# =========================================================================== 1. title
s = new_slide("Personne 1",
              "Présenter l'équipe et le sujet en une phrase : un détecteur voit une anomalie, "
              "EVA-Guard décide si c'est vraiment une attaque en allant chercher des preuves.", dark=True)
image(s, COVER, W - Inches(6.75), Inches(0.15), Inches(6.6), Inches(7.2))
kicker(s, "Mini-projet · Matière Blockchain", top=Inches(1.55), dark=True)
_, tf = textbox(s, Inches(0.6), Inches(1.9), Inches(6.4), Inches(1.15))
_run(tf.paragraphs[0], "EVA-Guard", 60, WHITE, HEAD)
_, tf = textbox(s, Inches(0.6), Inches(3.15), Inches(5.9), Inches(1.3))
_run(tf.paragraphs[0], "Détection et confirmation agentiques des attaques ciblant les nœuds Ethereum",
     22, ON_DARK, BODY_LIGHT)
mono(s, "GETH 1.17.10 · 5 AGENTS · ML + LLM/RAG · PREUVES MULTI-SOURCES", Inches(0.6), Inches(4.75),
     Inches(6.2), Inches(0.3), 10, TEAL_NEON, spacing=120)
_, tf = textbox(s, Inches(0.6), Inches(5.75), Inches(6.0), Inches(0.4))
_run(tf.paragraphs[0], "[Nom 1] · [Nom 2] · [Nom 3] · [Nom 4]", 16, WHITE, BODY)
footer(s, dark=True)

# =========================================================================== 2. problem
s = slide("Problème : une anomalie n'est pas une attaque", "Personne 1", "Contexte",
          "Un nœud geth a trois surfaces d'attaque. Le point clé : beaucoup d'événements bénins "
          "(redémarrage, panne réseau, indexeur) ressemblent à des attaques. Le ML seul produit des "
          "faux positifs ; un LLM explique l'alerte mais ne la vérifie pas. D'où la question scientifique.")
cw3 = int((CW - 2 * Inches(0.25)) / 3)
for i, (head, body, acc) in enumerate([
        ("P2P devp2p · :30303", "**Eclipse** et **DoS par inondation P2P**", CORAL),
        ("JSON-RPC · :8545", "**Inondation RPC** (extension)", CORAL),
        ("Synchronisation", "Suivre la tête de chaîne", TEAL)]):
    card(s, MARGIN + i * (cw3 + Inches(0.25)), TOP, cw3, Inches(1.45), head, body, acc, size=17)
bullets(s, [
    "Redémarrage, panne réseau, indexeur, pic de transactions… produisent des signaux proches",
    "ML seul → **faux positifs** ; LLM seul → **explique sans vérifier**",
], MARGIN, Inches(3.25), CW, Inches(1.4), size=19)
callout(s, "Question : une architecture agentique, multi-sources et fondée sur des preuves "
           "distingue-t-elle mieux une attaque d'une anomalie, avec **moins de faux positifs** "
           "que le ML seul ou ML + LLM ?",
        MARGIN, Inches(5.0), CW, Inches(1.35), size=18)

# =========================================================================== 3. related work
s = slide("État de l'art : trois articles imposés", "Personne 2", "État de l'art",
          "Rehman et al. : détection ML d'Eclipse, une seule attaque, pas de corroboration. "
          "eX-NIDS : un LLM + CTI explique les alertes d'un NIDS, mais pas Ethereum et pas de vérification. "
          "Rosa-Bilbao : supervision temps réel d'Ethereum par CEP, règles fixes, pas de raisonnement. "
          "EVA-Guard reprend un élément de chacun et ajoute la confirmation par preuves.")
table(s, [
    ["Travail", "Idée principale", "Limite", "Ce qu'EVA-Guard reprend / ajoute"],
    ["Rehman et al. (2026) JNCA", "Détection d'Eclipse : réseau + ML", "Une seule attaque",
     "Métriques P2P + baseline ML ; ajoute système, RPC, preuves"],
    ["eX-NIDS (2026) Comp. & Elec. Eng.", "NIDS + LLM + CTI pour expliquer les alertes",
     "Pas Ethereum ; pas de confirmation indépendante", "Interprétation LLM + RAG ; ajoute la vérification"],
    ["Rosa-Bilbao et al. (2025) CSI", "Supervision Ethereum temps réel (CEP)",
     "Pas de raisonnement LLM ni d'agents", "Fenêtres, règles auditables, tableau de bord ; ajoute agents + LLM"],
], MARGIN, TOP + Inches(0.05), CW, Inches(3.7), size=14, col_widths=[2.3, 3, 2.8, 4])
callout(s, "Positionnement : **confirmation par preuves multi-sources**, absente des trois travaux",
        MARGIN, Inches(5.75), CW, Inches(0.85), size=18)

# =========================================================================== 4. architecture
s = slide("Architecture : 5 agents", "Personne 3", "Architecture",
          "Suivre la flèche : métriques → détection ML → interprétation LLM + RAG → corrélation → "
          "confirmation par preuves → rapport. Insister : le LLM propose des hypothèses, il ne décide jamais "
          "seul. La décision dépend de la règle de confirmation.")
image(s, FIG / "architecture.png", MARGIN, TOP, CW, CH)

# =========================================================================== 5. digital twin
s = slide("Plateforme : jumeau numérique d'un nœud geth", "Personne 1", "Plateforme",
          "Être honnête : faute de temps, l'évaluation principale utilise un simulateur. Il reproduit les "
          "métriques qu'exporterait un geth instrumenté et couvre les 3 attaques, dont les 2 attaques P2P. "
          "Les 3 attaques sont aussi exécutées sur de vrais nœuds geth : l'inondation RPC (slides 15-16), "
          "Eclipse et DoS P2P (slides 17-18). Les observables de preuve ne sont visibles que par les "
          "outils de l'agent de confirmation, jamais par le ML. Le reste du pipeline ne dépend pas du simulateur.")
sw = int((Inches(7.35) - 3 * Inches(0.15)) / 4)
for i, (v, lab) in enumerate([("90", "fenêtres / épisode"), ("15", "métriques ML"),
                              ("16", "observables preuve"), ("305", "épisodes / graine")]):
    stat(s, v, lab, MARGIN + i * (sw + Inches(0.15)), TOP, sw)
bullets(s, [
    "Épisode = 15 min = 90 fenêtres de 10 s",
    "**15 métriques** pour le ML (P2P, système, RPC)",
    "**16 observables de preuve** réservés aux outils : admin.peers, tshark, pidstat, sonde RPC, journaux nginx",
    "3 attaques × 3 intensités × variantes",
    "5 bénins trompeurs, dont 3 **inconnus du ML** (protocole ouvert)",
    "305 épisodes / graine, 5 graines ; 4 % de mesures manquantes",
], MARGIN, TOP + Inches(1.45), Inches(7.35), Inches(4.0), size=16, gap=0.4)
table(s, [
    ["Scénario", "Type"],
    ["Eclipse", "attaque"], ["DoS P2P", "attaque"], ["Inondation RPC", "attaque (ext.)"],
    ["Redémarrage*", "bénin"], ["Dégradation réseau*", "bénin"], ["Rattrapage indexeur*", "bénin"],
    ["Pic de transactions", "bénin"], ["Churn honnête", "bénin"],
], Inches(8.3), TOP, Inches(4.43), Inches(4.3), size=13)
mono(s, "* exclu de l'entraînement ML · données simulées", Inches(8.3), TOP + Inches(4.5),
     Inches(4.43), Inches(0.3), 9.5, MUTED, spacing=20)

# =========================================================================== 6. detection
s = slide("Agent de détection (ML)", "Personne 2", "Détection",
          "Le RandomForest reconnaît les attaques connues ; l'IsolationForest, entraîné sur le normal "
          "uniquement, signale tout ce qui est inhabituel. L'incident s'ouvre sur 2 fenêtres anormales sur 3. "
          "RF seul = baseline B1. RF + IF déclenche beaucoup (74 % de FP si on alerte directement) : c'est "
          "voulu, la confirmation filtre ensuite.")
bullets(s, [
    "**RandomForest** (300 arbres) sur 31 caractéristiques : métriques brutes + écart aux 6 fenêtres précédentes",
    ("classes : normal, Eclipse, DoS P2P, inondation RPC ; alerte si P(attaque) ≥ 0,5", 1),
    "**IsolationForest** entraîné sur le normal uniquement : anomalies inconnues",
    "Fenêtre anormale = RF **ou** IF",
    "Incident : 2 fenêtres anormales sur 3 → ouverture ; 6 fenêtres calmes → fermeture",
    "Baselines : **B1** = RF seul ; **B1b** = RF + IF sans agent",
], MARGIN, TOP + Inches(0.05), CW, Inches(3.6), size=19)
flow(s, ["fenêtre de 10 s\n**31 caractéristiques**", "**RandomForest**\nP(attaque) ≥ 0,5",
         "**IsolationForest**\nnormal seul", "fenêtre anormale\n= RF **ou** IF",
         "**incident** : 2 sur 3\nfermé après 6 calmes"], Inches(5.45), Inches(1.15), size=13)

# =========================================================================== 7. LLM + RAG
s = slide("Agent d'interprétation : LLM + RAG", "Personne 3", "Interprétation",
          "La base de connaissances contient 11 fiches en français. La requête RAG est construite à partir "
          "des z-scores de l'incident, traduits en tokens de direction. Le LLM reçoit les 4 meilleurs "
          "documents et rend des hypothèses classées, causes bénignes comprises. Les chiffres principaux "
          "viennent du raisonneur hors ligne. Vérification avec un vrai LLM local (qwen2.5:7b, 27 épisodes) : "
          "les décisions d'EVA-Guard sont identiques, alors que qwen propose une attaque pour la moitié des "
          "événements bénins et que B2 tombe à F1 0,63 (rapport, section 9.7).")
bullets(s, [
    "Base de connaissances : **11 fiches** (3 attaques, 5 bénins, 3 références)",
    ("chaque fiche : signature, plan de preuves, contre-preuves, recommandations", 1),
    "Recherche **TF-IDF** + tokens de direction (« peer_churn hausse ») → top-4",
    "Sortie : hypothèses classées (attaques **et** causes bénignes), confiance, justification",
    "Backends : **hors ligne** (chiffres du rapport), **Ollama** qwen2.5:7b (vérifié), **Claude**",
    ("Vrai LLM, 27 épisodes : décisions EVA-Guard **identiques** ; B2 : F1 0,86 → 0,63", 1),
    "Bon document dans le top-4 : **99,4 %** ; H1 correcte : **84 %** avec RAG contre 47 % sans",
], MARGIN, TOP + Inches(0.05), CW, Inches(3.0), size=18, gap=0.4)
flow(s, ["**z-scores** de l'incident", "tokens de direction", "**TF-IDF** top-4 / 11 fiches",
         "**LLM** (qwen2.5:7b ou hors ligne)", "hypothèses classées H1, H2"],
     Inches(4.55), Inches(0.95), size=13)
callout(s, "Le LLM **propose et explique**. Il ne confirme jamais seul une attaque.",
        Inches(2.2), Inches(5.85), W - Inches(4.4), Inches(0.78), size=19)

# =========================================================================== 8. confirmation
s = slide("Corrélation et confirmation par preuves", "Personne 3", "Confirmation",
          "Corrélation : score = 0,5 × LLM + 0,5 × RandomForest, divisé par 2 si la couche principale est calme. "
          "Confirmation : l'agent exécute le plan de preuves de l'hypothèse avec de vrais outils (dans le "
          "simulateur : les observables). Règle : 3 preuves, 2 sources, 0 contre-preuve. Sinon nouvelle "
          "tentative 30 s plus tard, jusqu'à 3 fois.")
callout(s, "Attaque confirmée ⇔ **≥ 3 preuves** concordantes · **≥ 2 sources** indépendantes · "
           "**0 contre-preuve**", MARGIN, TOP, CW, Inches(0.85), size=19)
bullets(s, [
    "Score = 0,5 × LLM + 0,5 × RF ; ÷ 2 si la couche principale est calme",
    "Teste H1 puis H2",
    "Preuves insuffisantes : nouvelle collecte 30 s plus tard (3 fois max)",
    "Seuils calibrés sur le **normal** uniquement",
], MARGIN, TOP + Inches(1.2), Inches(5.5), Inches(4.0), size=18)
table(s, [
    ["Source", "Outil réel"],
    ["Audit des pairs", "geth admin.peers"],
    ["Nœuds de référence", "eth_blockNumber × 2"],
    ["Capture réseau", "tshark port 30303"],
    ["Processus geth", "pidstat"],
    ["Sonde RPC", "blackbox_exporter"],
    ["Journaux RPC", "proxy nginx"],
], Inches(6.45), TOP + Inches(1.2), Inches(6.28), Inches(3.9), size=15)

# =========================================================================== 9. example
s = slide("Exemple : Eclipse distribuée (épisode 15)", "Personne 3", "Exemple",
          "06:00 : incident ouvert. Le LLM penche pour un churn honnête, mais le RandomForest pour Eclipse. "
          "Les 3 preuves viennent d'une seule source (audit des pairs) : insuffisant. 06:30 : la capture "
          "réseau montre une IP source dominante. 4 preuves, 2 sources : attaque confirmée. "
          "Ouvrir le rapport results/reports/eclipse_episode15.md.")
image(s, FIG / "example_eclipse.png", MARGIN, TOP, Inches(7.5), CH)
bullets(s, [
    "**06:00** incident ouvert ; H1 LLM = churn honnête",
    "3 preuves, **1 source** → insuffisante",
    "**06:30** capture réseau : une IP domine",
    "4 preuves, **2 sources**, 0 contre-preuve → **confirmée**",
    "Rapport + recommandations générés",
], Inches(8.4), TOP + Inches(0.5), Inches(4.33), Inches(4.6), size=17, gap=0.8)

# =========================================================================== 10. main results
s = slide("Résultats : protocole ouvert (5 graines)", "Personne 4", "Résultats",
          "Message principal : même F1 élevé, mais 10 fois moins de faux positifs. B2 fait un peu pire que B1 : "
          "le LLM seul renforce les erreurs du ML. Coûts : environ 9 s de délai en plus et 2,4 appels LLM par épisode.")
table(s, [
    ["Méthode", "Précision", "Rappel", "F1", "Taux FP", "FP bénins inconnus", "Délai alerte", "Appels LLM/ép."],
    ["B1 : ML seul", "0,880", "1,000", "0,935", "10,9 %", "21,3 %", "13,4 s", "0"],
    ["B2 : ML + LLM/RAG", "0,863", "1,000", "0,926", "12,3 %", "25,3 %", "23,7 s", "2,23"],
    ["EVA-Guard", "0,985", "0,970", "0,977", "1,1 %", "2,7 %", "22,5 s", "2,36"],
], MARGIN, TOP, CW, Inches(1.75), size=14, highlight_last=True,
   col_widths=[2.6, 1.3, 1.1, 1.1, 1.1, 1.8, 1.4, 1.5])
image(s, FIG / "main_results.png", MARGIN, TOP + Inches(1.95), CW, Inches(3.55))

# =========================================================================== 11. per scenario
s = slide("Où se font les faux positifs ?", "Personne 4", "Résultats",
          "Le cas décisif est le rattrapage d'indexeur : un trafic RPC lourd jamais vu à l'entraînement. "
          "B1 le prend pour une attaque dans 64 % des cas, B2 dans 76 %. EVA-Guard tombe à 8 % : les "
          "journaux du proxy montrent un client connu, et cette contre-preuve bloque la confirmation.")
image(s, FIG / "scenario_rates_open.png", MARGIN, TOP, CW, Inches(2.95))
bullets(s, [
    "Rattrapage d'indexeur (inconnu du ML) : B1 **64 %**, B2 **76 %**, EVA-Guard **8 %** de fausses alertes",
    ("contre-preuve décisive : « clients RPC connus et autorisés »", 1),
    "Pic légitime de transactions : 10 % pour B1 et B2, **0 %** pour EVA-Guard",
    "Prix : 8 attaques manquées sur 270, surtout des Eclipse **faibles et distribuées**",
], MARGIN, TOP + Inches(3.2), CW, Inches(2.3), size=17)

# =========================================================================== 12. ablation
s = slide("Ablation : qu'est-ce qui compte ?", "Personne 4", "Ablation",
          "Retirer la confirmation : le taux de FP remonte à 10 %. Retirer les nouvelles tentatives : le rappel "
          "chute à 61 %, car les preuves d'une attaque naissante arrivent progressivement. Retirer les "
          "contre-preuves : FP × 2,6. Le RAG améliore l'explication (H1), pas la décision finale, car l'agent "
          "teste aussi H2.")
image(s, FIG / "ablation_open.png", MARGIN, TOP, Inches(8.4), Inches(3.4), valign="top")
mono(s, "AUTRES VARIANTES", Inches(9.3), TOP + Inches(0.1), Inches(3.4), Inches(0.3), 10, MUTED,
     spacing=100)
bullets(s, [
    "k = 4 preuves : 0,3 % de FP mais rappel 0,90 et 29 s",
    "RAG : H1 correcte 84 % contre 47 %, F1 inchangé",
], Inches(9.3), TOP + Inches(0.55), W - MARGIN - Inches(9.3), Inches(2.8), size=16, gap=0.8)
_sw = int((CW - Inches(0.6)) / 3)
for k, (val, lab) in enumerate([("1,1 % → 10 %", "taux de FP sans confirmation"),
                                ("0,97 → 0,61", "rappel sans nouvelles tentatives"),
                                ("× 2,6", "taux de FP sans contre-preuves")]):
    stat(s, val, lab, MARGIN + k * (_sw + Inches(0.3)), Inches(5.2), _sw, Inches(1.3))

# =========================================================================== 13. delays / intensity
s = slide("Délais et intensité", "Personne 2", "Délais",
          "La détection est rapide (environ 10 s). La confirmation ajoute environ 12 s, soit une ou deux "
          "collectes de preuves. Le rappel baisse sur les attaques faibles (92 %), là où les preuves restent "
          "sous les seuils calibrés.")
image(s, FIG / "delays.png", MARGIN, TOP, Inches(7.5), Inches(2.6), valign="top")
image(s, FIG / "intensity_recall.png", Inches(8.3), TOP, Inches(4.43), Inches(2.6), valign="top")
_sw = int((CW - Inches(0.6)) / 3)
for k, (val, lab) in enumerate([("≈ 10 s", "détection"), ("≈ 21-24 s", "alerte confirmée"),
                                ("92,2 %", "rappel sur attaques faibles")]):
    stat(s, val, lab, MARGIN + k * (_sw + Inches(0.3)), Inches(4.25), _sw, Inches(1.15))
bullets(s, [
    "Détection ≈ 10 s ; alerte confirmée ≈ 21-24 s (Eclipse 24,2 s, DoS 22,7 s, RPC 20,7 s)",
    "Rappel EVA-Guard : forte 100 %, moyenne 98,9 %, faible **92,2 %**",
    "B1 et B2 : 100 % partout, mais avec 10 fois plus de faux positifs",
], MARGIN, Inches(5.65), CW, Inches(1.3), size=16, gap=0.25)

# =========================================================================== 14. closed protocol
s = slide("Protocole fermé et lecture honnête", "Personne 4", "Lecture honnête",
          "Si le ML a tout vu à l'entraînement, le RandomForest supervisé est presque parfait (F1 0,989). "
          "Là, la confirmation coûte un peu de rappel. EVA-Guard n'est donc pas meilleur partout : "
          "il est plus robuste quand le monde change, et toujours explicable.")
table(s, [
    ["Protocole fermé (tout vu)", "F1", "Taux FP"],
    ["B1 : ML seul", "0,989", "1,7 %"],
    ["B2b : ML (RF) + LLM/RAG", "0,996", "0,6 %"],
    ["EVA-Guard", "0,977", "1,1 %"],
], MARGIN, TOP + Inches(0.05), Inches(5.9), Inches(2.3), size=15, highlight_last=True,
   col_widths=[3.2, 1.2, 1.3])
callout(s, "Monde fermé : un classifieur supervisé est **difficile à battre**.",
        MARGIN, Inches(4.35), Inches(5.9), Inches(1.0), size=16)
mono(s, "FERMÉ = LE ML A TOUT VU À L'ENTRAÎNEMENT", MARGIN, Inches(5.6), Inches(5.9), Inches(0.3), 9,
     MUTED, spacing=60)
bullets(s, [
    "Monde ouvert (réaliste) : EVA-Guard **10 fois moins de FP**, meilleur F1",
    "Valeur ajoutée : **robustesse** aux anomalies inconnues, **preuves**, **explications**",
    "Coûts : environ +9 s de délai, environ 2,4 appels LLM par épisode, −3 points de rappel",
], Inches(6.85), TOP + Inches(0.05), Inches(5.88), CH, size=18, gap=1.0)

# =========================================================================== 15. real lab: setup
s = slide("Laboratoire RPC : un vrai nœud geth attaqué", "Personne 1", "Laboratoire RPC",
          "Pour vérifier que la chaîne marche sur de vraies mesures, nous avons lancé un vrai nœud geth "
          "(mode --dev, un bloc toutes les 2 s) et une vraie inondation RPC contre lui. Tout tourne sur "
          "127.0.0.1 : la seule cible est notre propre nœud, rien ne sort de la machine. Seul le collecteur "
          "change : les agents, les seuils et la règle de confirmation sont les mêmes. Un nœud --dev n'a pas "
          "de pairs : Eclipse et DoS P2P sont exécutés dans un second laboratoire, à 15 nœuds (slides 17-18).")
image(s, LAB / "lab_setup.png", MARGIN, TOP, CW, Inches(3.45))
bullets(s, [
    "geth 1.17.10 --dev, 4 cœurs ; proxy RPC avec journal d'accès ; sonde externe ; psutil",
    "8 clients connus (≈ 15-30 req/s) + bénins réels : pic de tx, rattrapage d'indexeur, redémarrage de geth",
    "Inondation RPC : **lourde** (eth_call coûteux, getLogs), **légère**, **distribuée** (16 IP) × 3 intensités",
    "36 épisodes de 80 s (≈ 55 min), fenêtres de 2 s ; Eclipse et DoS P2P : **laboratoire P2P** (slides 17-18)",
], MARGIN, TOP + Inches(3.6), CW, Inches(1.95), size=15, gap=0.35)

# =========================================================================== 16. real lab: results
s = slide("Laboratoire RPC : résultats", "Personne 1", "Laboratoire RPC",
          "Mêmes modèles, mêmes seuils, même règle que l'expérience simulée : rien n'a été ajusté sur ces données. "
          "Résultat honnête : EVA-Guard ne donne aucune fausse alerte, même sur le rattrapage d'indexeur et le "
          "redémarrage de geth, jamais vus à l'entraînement (contre-preuve : clients connus). B1 en donne 17 %. "
          "Mais le rappel tombe à 0,33 : seules les inondations lourdes moyennes et fortes sont confirmées, car "
          "elles chargent vraiment geth (CPU 76 %). Les inondations légères ne laissent de preuves que dans le "
          "proxy : une seule source. Les distribuées déclenchent à tort la contre-preuve « clients dispersés ». "
          "B2 fait pire que B1 : le LLM seul ne filtre pas. Sur un vrai nœud, le compromis change.")
table(s, [
    ["Méthode (4 plis, 36 ép.)", "Précision", "Rappel", "F1", "Taux FP"],
    ["B1 : ML seul", "0,75", "1,00", "0,86", "17 %"],
    ["B2 : ML + LLM/RAG", "0,35", "0,58", "0,44", "54 %"],
    ["EVA-Guard", "1,00", "0,33", "0,50", "0 %"],
], MARGIN, TOP, Inches(6.8), Inches(1.7), size=14, highlight_last=True,
   col_widths=[2.8, 1.1, 1.0, 0.9, 1.1])
image(s, LAB / "lab_detection_by_variant.png", Inches(7.65), TOP, Inches(5.08), Inches(2.55))
bullets(s, [
    "**0 fausse alerte** sur 24 épisodes bénins réels, dont rattrapage d'indexeur et redémarrage (jamais vus) ; B1 : 17 %",
    "Inondations **lourdes** moyennes et fortes **confirmées** en 2 s : CPU geth 76 %, latence p95 163 ms",
    "Manquées : inondations **légères** (preuves d'une seule source, le proxy) et **distribuées** (contre-preuve « clients dispersés » à tort)",
    "Rappel **0,33** : EVA-Guard ne confirme que les inondations qui dégradent le nœud ; défaut signalé, pas corrigé sur les données de test",
], MARGIN, TOP + Inches(2.8), CW, Inches(2.75), size=15, gap=0.35)

# =========================================================================== 17. P2P lab: setup
s = slide("Laboratoire P2P : Eclipse et DoS sur 15 nœuds geth", "Personne 2", "Laboratoire P2P",
          "Les deux attaques obligatoires demandent de vrais pairs. Nous avons donc monté un réseau privé de "
          "15 nœuds geth 1.17.10 en preuve d'enjeu, entièrement sur 127.0.0.1 : un producteur de blocs, un "
          "nœud de référence, 6 pairs honnêtes, 6 nœuds attaquants et la victime (7 pairs au plus, 4 cœurs "
          "dédiés). Un relais donne à chaque pair sa propre adresse source, comme sur Internet, et compte les "
          "octets reçus par adresse. Eclipse : les nœuds attaquants prennent les places de pairs de la victime, "
          "soit en continu, soit juste après un redémarrage, et ne suivent plus la chaîne. Être honnête sur un "
          "point : depuis la fusion, les nouveaux blocs arrivent par le client de consensus ; notre client de "
          "consensus est un petit pilote, donc cette moitié de l'Eclipse est modélisée (le pilote cesse "
          "d'alimenter la victime). La prise des places devp2p, elle, est réelle. DoS P2P : un pair attaquant "
          "diffuse un flot de transactions valides. Même pipeline, mêmes règles ; seul le profil de preuves "
          "« lab_p2p » change, figé après un pilote de 6 épisodes exclu de l'évaluation.")
image(s, P2P / "p2p_setup.png", MARGIN, TOP, CW, Inches(3.3))
bullets(s, [
    "Chaîne privée en preuve d'enjeu, un bloc toutes les 2 s ; victime : **7 pairs max**, entrants seuls, 4 cœurs dédiés",
    "**Eclipse** : 2, 4 ou 6 nœuds attaquants (127.0.66.0/24) prennent les places, en continu ou au redémarrage ; "
    "prise devp2p **réelle**, moitié consensus **modélisée**",
    "**DoS P2P** : un pair diffuse 200, 450 ou 800 tx/s valides ; bénins réels : pic de tx, churn, redémarrage, dégradation réseau",
    "40 épisodes de 90 s, fenêtres de 2 s ; profil de preuves « lab_p2p » figé sur un **pilote exclu** de l'évaluation",
], MARGIN, TOP + Inches(3.42), CW, Inches(2.1), size=14, gap=0.3)

# =========================================================================== 18. P2P lab: results
s = slide("Laboratoire P2P : résultats", "Personne 2", "Laboratoire P2P",
          "Même protocole que le laboratoire RPC : 4 plis par épisode, protocole ouvert (redémarrage et "
          "dégradation réseau jamais vus), modèles réentraînés sur les seules données réelles, rien d'ajusté "
          "après coup. Résultat : sur de vraies attaques P2P, EVA-Guard obtient le meilleur F1, 0,85 contre "
          "0,77 pour B1, et aucune fausse alerte sur les bénins inconnus. B1 prend les 4 redémarrages réels "
          "pour des attaques ; EVA-Guard les réfute, car les pairs qui reviennent sont connus et répartis. "
          "Toutes les inondations de transactions et toutes les Eclipses au redémarrage sont confirmées, en "
          "5,7 s en moyenne. Deux faiblesses, dites franchement : les Eclipses partielles, où l'attaquant ne "
          "tient que 2 places sur 7, ne laissent de preuves que dans la source Sync ; et 3 pics légitimes de "
          "transactions sur 4 sont confirmés à tort, parce que la preuve qui les distingue (une adresse domine "
          "le trafic) est absente mais pas traitée comme une contre-preuve. Nous ne l'avons pas corrigé sur "
          "les données de test. Surapprentissage : le RandomForest seul mémorise ses épisodes (F1 1,00 à "
          "l'entraînement, 0,85 en test), mais le système complet passe seulement de 0,90 à 0,85 : la "
          "confirmation par preuves absorbe cette mémorisation.")
table(s, [
    ["Méthode (4 plis, 40 ép.)", "Précision", "Rappel", "F1", "Taux FP"],
    ["B1 : ML seul", "0,65", "0,94", "0,77", "33 %"],
    ["B2 : ML + LLM/RAG", "1,00", "0,12", "0,22", "0 %"],
    ["EVA-Guard", "0,82", "0,88", "0,85", "12 %"],
], MARGIN, TOP, Inches(6.8), Inches(1.7), size=14, highlight_last=True,
   col_widths=[2.8, 1.1, 1.0, 0.9, 1.1])
image(s, P2P / "p2p_detection_by_type.png", Inches(7.65), TOP, Inches(5.08), Inches(2.55))
bullets(s, [
    "**Meilleur F1 (0,85)** et **0 fausse alerte** sur les bénins jamais vus ; B1 prend les 4 redémarrages pour des attaques",
    "**100 %** des DoS P2P et des Eclipses au redémarrage détectés, alerte en **5,7 s** en moyenne",
    "Manquées : Eclipses **partielles** (l'attaquant tient ≈ 2 places sur 7 : preuves d'une seule source)",
    "Fausses alertes : **3 pics de tx légitimes sur 4** (preuve « une adresse domine » absente, mais pas une contre-preuve) ; signalé, pas corrigé",
    "Surapprentissage : RF seul 1,00 (entraînement) contre 0,85 (test) ; **EVA-Guard 0,90 contre 0,85** : pas d'écart marqué",
], MARGIN, TOP + Inches(2.75), CW, Inches(2.8), size=14, gap=0.3)

# =========================================================================== 19. limits
s = slide("Limites et perspectives", "Personne 1", "Limites",
          "Les limites doivent être dites clairement : l'évaluation principale est simulée ; les deux "
          "laboratoires réels sont petits (36 et 40 épisodes) ; dans le laboratoire P2P, la moitié consensus "
          "de l'Eclipse est modélisée par notre pilote et les 15 nœuds partagent une machine ; les plans de "
          "preuves conçus sur le simulateur ont des trous mesurés ; et les chiffres utilisent le raisonneur "
          "hors ligne. La suite : de vrais clients de consensus, plusieurs machines, et des plans de preuves "
          "revus sur données réelles.")
half = int((CW - Inches(0.3)) / 2)
for k, (head, acc, items) in enumerate([
    ("Limites", CORAL, [
        "Évaluation principale **simulée** ; laboratoires réels **petits** (36 et 40 épisodes)",
        "Laboratoire P2P : moitié consensus de l'Eclipse **modélisée**, 15 nœuds sur une machine, nos propres générateurs",
        "Trous des plans de preuves : Eclipses partielles, pics de tx légitimes (P2P), inondations légères et distribuées (RPC)",
        "Chiffres avec le raisonneur **hors ligne** ; vrai LLM (qwen2.5:7b) testé sur 27 épisodes seulement"]),
    ("Perspectives", TEAL, [
        "Vrais clients de consensus (Kurtosis), plusieurs machines, capture tshark, inondation RLPx",
        "Plans de preuves revus sur données réelles : concentration des sources obligatoire pour le DoS P2P",
        "Évaluation complète avec un vrai LLM : 5 graines, plusieurs modèles, confiances calibrées",
        "Réponse automatique validée par un humain : bannir le sous-réseau, limiter le RPC"])]):
    x = MARGIN + k * (half + Inches(0.3))
    panel(s, x, TOP, half, CH - Inches(0.05))
    hexagon(s, x + Inches(0.3), TOP + Inches(0.33), Inches(0.22), acc)
    _, tf = textbox(s, x + Inches(0.65), TOP + Inches(0.22), half - Inches(0.9), Inches(0.45))
    _run(tf.paragraphs[0], head, 20, INK, HEAD)
    bullets(s, items, x + Inches(0.3), TOP + Inches(0.95), half - Inches(0.55), CH - Inches(1.2),
            size=16, gap=0.6)

# =========================================================================== 20. demo
s = slide("Démonstration : tableau de bord", "Personne 4", "Démonstration",
          "Lancer streamlit run dashboard/app.py avant la présentation. Montrer : 1) un épisode Eclipse rejoué "
          "avec le curseur, la trace des agents et les preuves ; 2) un rattrapage d'indexeur rejeté grâce à "
          "la contre-preuve ; 3) l'onglet Résultats. Garder les figures des slides en secours si la démo échoue. "
          "La capture à droite est une vraie capture du tableau de bord (annexe A1-A3).")
box = panel(s, MARGIN, TOP, Inches(5.3), Inches(0.62), INK, radius=0.18)
tf = box.text_frame
tf.margin_left = Inches(0.25)
tf.vertical_anchor = MSO_ANCHOR.MIDDLE
_run(tf.paragraphs[0], "$ ", 14, TEAL_NEON, MONO)
_run(tf.paragraphs[0], "streamlit run dashboard/app.py", 14, WHITE, MONO)
bullets(s, [
    "Choisir protocole, méthode (EVA-Guard, B1, B2, ablations), scénario, épisode de test",
    "Rejeu fenêtre par fenêtre : métriques, P(attaque), incidents, alerte",
    "Trace des agents, hypothèses, documents RAG, preuves avec seuils, rapport téléchargeable",
    "Onglets Résultats et Architecture / base de connaissances",
], MARGIN, TOP + Inches(0.95), Inches(5.3), Inches(4.4), size=17, gap=0.6)
x, y, pw, ph = image(s, CAP / "dash_eclipse_overview.png", Inches(6.3), TOP, Inches(6.43),
                     Inches(4.7), valign="top", border=True)
caption(s, "capture réelle · onglet Rejeu · Eclipse, épisode de test", x, y + ph + Inches(0.1), pw)

# =========================================================================== 21. conclusion
s = slide("Conclusion", "Personne 1", "Conclusion",
          "Reprendre la question et y répondre : oui, dans notre cadre simulé, la confirmation par preuves "
          "multi-sources réduit fortement les faux positifs face aux événements inconnus, avec un coût mesuré. "
          "Sur de vrais nœuds geth : sur un nœud seul, aucune fausse alerte mais seules les inondations qui "
          "dégradent le nœud sont confirmées ; sur un vrai réseau P2P, meilleur F1 que les baselines et aucune "
          "fausse alerte sur les bénins inconnus. Remercier et passer aux questions.", dark=True)
bullets(s, [
    "EVA-Guard sépare **détection** (ML) et **confirmation** (preuves multi-sources)",
    "Protocole ouvert : F1 **0,977** ; taux de FP **1,1 %** contre 10,9 % (ML) et 12,3 % (ML + LLM)",
    "Le LLM explique ; les **preuves** décident (mêmes décisions avec un vrai LLM)",
    "Décisions explicables : trace, preuves mesurées, rapport en français",
    "Vrais nœuds geth : RPC **0 fausse alerte** (rappel 0,33) ; P2P **meilleur F1 (0,85)**, 0 FP sur les bénins inconnus",
    "Prochaine étape : vrais clients de consensus, plans de preuves revus sur données réelles, vrai LLM sur 5 graines",
], MARGIN, TOP + Inches(0.05), Inches(8.2), Inches(5.0), size=18, dark=True, gap=0.55)
image(s, COVER, Inches(9.0), TOP - Inches(0.2), Inches(3.9), Inches(4.3))
box = panel(s, Inches(9.0), Inches(6.0), Inches(3.9), Inches(0.8), INK, radius=0.5, line=TEAL_NEON)
tf = box.text_frame
tf.vertical_anchor = MSO_ANCHOR.MIDDLE
tf.paragraphs[0].alignment = PP_ALIGN.CENTER
_run(tf.paragraphs[0], "Merci — Questions ?", 20, TEAL_NEON, HEAD)


# =========================================================================== appendix: captures
def capture_pair(title, section, notes, left_img, left_cap, right_img, right_cap):
    s = slide(title, "Annexe", section, notes)
    half = int((CW - Inches(0.3)) / 2)
    for k, (img, cap) in enumerate(((left_img, left_cap), (right_img, right_cap))):
        x0 = MARGIN + k * (half + Inches(0.3))
        x, y, pw, ph = image(s, CAP / img, x0, TOP, half, CH - Inches(0.4), valign="top", border=True)
        caption(s, cap, x, y + ph + Inches(0.08), pw)
    return s


def console_slide(title, section, notes, img, cap, points):
    s = slide(title, "Annexe", section, notes)
    x, y, pw, ph = image(s, CAP / img, MARGIN, TOP, Inches(7.0), CH - Inches(0.4), valign="top")
    caption(s, cap, x, y + ph + Inches(0.08), Inches(7.0))
    bullets(s, points, Inches(8.0), TOP + Inches(0.1), Inches(4.73), CH - Inches(0.2), size=15, gap=0.7)
    return s


capture_pair("A1 · Tableau de bord : rejeu d'une Eclipse", "Captures réelles",
             "Captures réelles du tableau de bord Streamlit lancé sur 127.0.0.1 (navigateur sans interface, "
             "aucun montage). À gauche, le rejeu d'un épisode Eclipse de test ; à droite, la trace des agents "
             "et les preuves mesurées qui ont conduit à la confirmation.",
             "dash_eclipse_overview.png", "capture réelle · onglet Rejeu · métriques et alerte",
             "dash_eclipse_agents.png", "capture réelle · trace des agents et preuves")
capture_pair("A2 · Tableau de bord : un rattrapage d'indexeur rejeté", "Captures réelles",
             "Même tableau de bord sur un épisode bénin jamais vu par le ML : le rattrapage d'indexeur. "
             "L'incident s'ouvre, mais la contre-preuve « clients RPC connus » bloque la confirmation : "
             "aucune alerte.",
             "dash_backfill_overview.png", "capture réelle · rattrapage d'indexeur · pas d'alerte",
             "dash_backfill_agents.png", "capture réelle · contre-preuve qui bloque la confirmation")
capture_pair("A3 · Tableau de bord : résultats et base de connaissances", "Captures réelles",
             "Onglet Résultats (les figures du rapport, calculées à partir de results/) et onglet Architecture / "
             "base de connaissances (les 11 fiches utilisées par le RAG).",
             "dash_results.png", "capture réelle · onglet Résultats",
             "dash_kb.png", "capture réelle · base de connaissances")
console_slide("A4 · Exécution : laboratoire P2P", "Exécutions réelles",
              "Rendu du journal stdout réel de scripts/p2p_evaluate.py. Aucune ligne n'est modifiée ; deux "
              "tronçons sont omis et marqués, ils figurent en entier dans results/p2p/summary.md.",
              "console_p2p_evaluate.png", "rendu du journal stdout réel · 2 tronçons omis, marqués […]",
              ["Commande et sortie **réelles**, évaluation complète des 40 épisodes",
               "Tableau des méthodes : **identique** à results/p2p/summary.md",
               "Contrôle du surapprentissage : RF seul 1,00 → 0,85 ; **EVA-Guard 0,90 → 0,85**",
               "Durée réelle affichée par time en bas du journal"])
console_slide("A5 · Exécution : laboratoire RPC", "Exécutions réelles",
              "Rendu du journal stdout réel de scripts/lab_evaluate.py. Les avertissements numpy répétés "
              "(quantile sur une colonne vide) sont regroupés ; ils n'ont aucun effet sur les résultats.",
              "console_lab_evaluate.png", "rendu du journal stdout réel · tronçons omis, marqués […]",
              ["Commande et sortie **réelles**, 36 épisodes, 4 plis",
               "Tableau des méthodes : **identique** à results/lab/summary.md",
               "Avertissements numpy identiques regroupés : **sans effet** sur les chiffres",
               "Durée réelle affichée par time en bas du journal"])
s = capture_pair("A6 · Exécution : évaluation rapide et déterminisme", "Exécutions réelles",
             "À gauche, une exécution rapide (une graine) de toute la chaîne simulée. À droite, la re-exécution "
             "des évaluations comparée aux résultats publiés : seules les durées diffèrent, les CSV et les "
             "rapports sont identiques octet pour octet.",
             "console_run_all_quick.png", "rendu du journal stdout réel · run_all.py --quick",
             "console_determinism.png", "rendu du journal stdout réel · re-exécution et diff")
bullets(s, [
    "Exécution rapide : toute la chaîne simulée sur une graine, de bout en bout",
    "Re-exécution des deux laboratoires : seule la **durée** change, les CSV sont **identiques** "
    "octet pour octet",
], MARGIN, Inches(4.85), CW, Inches(1.5), size=16, gap=0.5)

# --------------------------------------------------------------------------- page numbers
for i, (p, col) in enumerate(_pages, start=1):
    _run(p, f"{i:02d} / {len(prs.slides):02d}", 9, col, MONO, 60)

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(str(OUT))
print(f"écrit : {OUT} ({len(prs.slides)} diapositives)")
