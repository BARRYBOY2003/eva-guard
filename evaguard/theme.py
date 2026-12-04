"""Visual identity shared by the figures, the slide deck and the report.

Dark graphite ink, one teal accent (EVA-Guard, "confirmed / safe") and a coral
accent used sparingly for attacks. Headings use Poppins, body text Segoe UI,
numbers and labels Consolas.
"""
from __future__ import annotations

# --- palette ---------------------------------------------------------------
INK = "#0F1417"          # dark backgrounds, table headers
GRAPHITE = "#1B2328"     # body text on white
MUTED = "#5B6770"        # secondary text, arrows
LINE = "#C9D1D5"         # hairlines
GRID = "#E6EBED"         # chart grid
PAPER = "#F3F6F7"        # zebra rows, light panels
TEAL = "#0FB5A0"         # accent on white
TEAL_DARK = "#0B8F7E"    # teal text on white (contrast)
TEAL_NEON = "#2EE6C4"    # accent on dark
TEAL_SOFT = "#DDF5F0"    # highlight rows, incident spans
CORAL = "#FF5A5F"        # attacks
CORAL_DARK = "#E5484D"
CORAL_SOFT = "#FFE3E4"
VIOLET = "#7B6CF6"       # B2 baseline
SLATE = "#9AA5B1"        # B1 baseline
AMBER = "#F2B33D"        # benign events, IF anomalies

# --- fonts -----------------------------------------------------------------
HEAD = "Poppins"
BODY = "Segoe UI"
MONO = "Consolas"

# method colours used by every chart
METHOD_COL = {"B1 : ML seul": SLATE, "B2 : ML + LLM/RAG": VIOLET, "EVA-Guard (proposition)": TEAL}
ABLATION_COL = "#9FE3D7"  # EVA-Guard variants in the ablation chart

# old diagram fills -> (fill, edge) in the new identity
_BOX = {"#dbeafe": ("#E7F8F5", TEAL),        # agents / EVA-Guard parts
        "#f6f8fa": (PAPER, "#B8C2C7"),       # infrastructure
        "#fff4d6": ("#FFF6E0", AMBER),       # knowledge / benign events
        "#e8f5e9": ("#EEF7F1", "#6CBF92"),   # honest peers, known clients
        "#fde2e1": ("#FFECEC", CORAL),       # attackers
        "#ede9fe": ("#F0EEFF", VIOLET)}      # consensus driver


def box_colors(fill: str) -> tuple[str, str]:
    """Map a legacy fill colour to (face, edge) colours of the new theme."""
    return _BOX.get(fill.lower(), (PAPER, "#B8C2C7"))


def apply_matplotlib() -> None:
    """Install the chart style (call once, before drawing)."""
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": [BODY, "DejaVu Sans"], "font.size": 10,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.edgecolor": LINE, "axes.linewidth": 0.9, "axes.labelcolor": GRAPHITE,
        "axes.titleweight": "semibold", "axes.titlecolor": INK, "axes.titlepad": 10,
        "axes.titlelocation": "left", "axes.grid": False,
        "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelcolor": GRAPHITE,
        "ytick.labelcolor": GRAPHITE, "ytick.major.size": 0, "xtick.major.size": 3,
        "grid.color": GRID, "grid.linewidth": 0.8, "grid.alpha": 1.0,
        "legend.frameon": False, "figure.facecolor": "white", "savefig.facecolor": "white",
        "figure.titleweight": "semibold", "figure.titlesize": 12,
        "errorbar.capsize": 2.5, "lines.solid_capstyle": "round",
    })


def heat_cmap():
    """Coral (bad) -> white -> teal (good) colour map for the per-scenario grid."""
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("eva", [CORAL, "#FFB3B5", "#F7F9FA", "#9FE3D7", TEAL])
