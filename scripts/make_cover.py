"""Draw the cover illustration used by the slide deck and the report.

It shows the real P2P lab topology (15 geth nodes on 127.0.0.1): the block
producer and the reference node, six honest peers, six attacker nodes sharing
127.0.66.0/24, and the victim whose peer slots the attackers take during an
Eclipse. Purely decorative: no number in it comes from the results.

Usage:  python -X utf8 scripts/make_cover.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse, RegularPolygon  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaguard import theme as T  # noqa: E402

OUT = ROOT / "report" / "assets" / "cover_network.png"
DIM = "#2A353C"      # idle links
SOFT = "#8A979F"     # labels on dark


def main() -> None:
    T.apply_matplotlib()
    fig, ax = plt.subplots(figsize=(6.4, 7.2))
    fig.patch.set_facecolor(T.INK)
    ax.set_facecolor(T.INK)
    ax.set_xlim(-3.3, 3.65)
    ax.set_ylim(-3.6, 3.8)
    ax.set_aspect("equal")
    ax.axis("off")

    # faint hexagonal dot grid
    for row in range(-9, 10):
        for col in range(-8, 9):
            x = col * 0.42 + (0.21 if row % 2 else 0)
            y = row * 0.364
            ax.plot(x, y, ".", color="#1E282E", ms=2.2, zorder=0)

    victim = (0.0, -0.15)
    prod, ref = (-0.75, 2.85), (0.75, 2.85)
    honest = [(-2.55 + 0.25 * math.sin(i), 1.6 - i * 0.78) for i in range(6)]
    attackers = []
    for i in range(6):
        a = math.radians(-58 + i * 23.5)
        attackers.append((victim[0] + 2.45 * math.cos(a) + 0.25, victim[1] + 2.15 * math.sin(a) - 0.35))

    def link(p, q, color, lw, alpha=1.0, ls="-", z=1):
        ax.plot([p[0], q[0]], [p[1], q[1]], color=color, lw=lw, alpha=alpha, ls=ls,
                solid_capstyle="round", zorder=z)

    # honest mesh: peers talk to each other and to the producer
    for i, h in enumerate(honest):
        link(h, prod, DIM, 1.0)
        if i:
            link(h, honest[i - 1], DIM, 1.0)
    link(prod, ref, T.TEAL_NEON, 1.6, 0.9)
    # displaced honest connections (the slots the attackers took)
    for h in honest[1:5]:
        link(h, victim, "#3A464E", 1.0, ls=(0, (2, 3)))
    # attackers hold the victim's peer slots
    for a in attackers:
        link(a, victim, T.CORAL, 2.0, 0.9, z=2)
    link(ref, victim, "#3A464E", 1.0, ls=(0, (2, 3)))

    # attacker subnet
    cx = sum(a[0] for a in attackers) / 6
    cy = sum(a[1] for a in attackers) / 6
    ax.add_patch(Ellipse((cx - 0.05, cy), 2.5, 5.1, angle=0, fill=False, ec=T.CORAL,
                         lw=1.0, ls=(0, (4, 4)), alpha=0.55, zorder=1))
    ax.text(cx - 0.05, cy - 2.65, "127.0.66.0/24", ha="center", va="top", color=T.CORAL,
            fontsize=8.5, family=T.MONO, alpha=0.9)

    def hexnode(p, r, face, edge, lw=1.6, z=4):
        ax.add_patch(RegularPolygon(p, 6, radius=r, orientation=math.radians(30),
                                    fc=face, ec=edge, lw=lw, zorder=z))

    for i, h in enumerate(honest):
        hexnode(h, 0.2, T.INK, T.TEAL_NEON)
        ax.text(h[0] - 0.34, h[1], f"h{i}", ha="right", va="center", color=SOFT, fontsize=8,
                family=T.MONO)
    for i, a in enumerate(attackers):
        hexnode(a, 0.2, T.CORAL, T.CORAL)
        ax.text(a[0] + 0.32, a[1], f"a{i}", ha="left", va="center", color=T.CORAL, fontsize=8,
                family=T.MONO)
    for p, name in ((prod, "producteur"), (ref, "référence")):
        hexnode(p, 0.22, T.INK, "#D7DEE2")
        ax.text(p[0], p[1] + 0.38, name, ha="center", va="bottom", color=SOFT, fontsize=8,
                family=T.MONO)

    # victim: glowing double ring
    for r, al in ((0.78, 0.08), (0.6, 0.14)):
        hexnode(victim, r, T.TEAL_NEON, "none", lw=0, z=3)
        ax.patches[-1].set_alpha(al)
    hexnode(victim, 0.42, T.INK, T.TEAL_NEON, lw=2.6, z=5)
    ax.text(victim[0], victim[1], "geth", ha="center", va="center", color="white", fontsize=9,
            family=T.MONO, weight="bold", zorder=6)
    ax.text(victim[0], victim[1] - 0.72, "victime · 7 pairs max", ha="center", va="top",
            color=T.TEAL_NEON, fontsize=8, family=T.MONO, zorder=6,
            bbox=dict(fc=T.INK, ec="none", pad=1.5))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=250, facecolor=T.INK, bbox_inches="tight", pad_inches=0.05)
    print("écrit :", OUT)


if __name__ == "__main__":
    main()
