"""Matplotlib figures for the report and the presentation (PNG, 200 dpi).

Colours and fonts come from evaguard.theme so the charts match the slides and the report.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from . import config as C  # noqa: E402
from . import theme as T  # noqa: E402

COL = T.METHOD_COL
INK = T.INK
T.apply_matplotlib()
SCEN_FR = {"eclipse": "Eclipse", "p2p_dos": "DoS P2P", "rpc_flood": "Inondation RPC",
           "node_restart": "Redémarrage*", "network_degradation": "Dégradation réseau*",
           "legit_tx_burst": "Pic de tx légitime", "indexer_backfill": "Rattrapage indexeur*",
           "honest_churn": "Churn honnête", "normal": "Normal"}
SPAN_NOTE = "rose = attaque réelle · turquoise = incident ouvert · trait rouge = alerte confirmée"


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def _title(ax, text, fontsize=10.5, **kw):
    ax.set_title(text, fontsize=fontsize, fontfamily=T.HEAD, fontweight="semibold", color=T.INK, **kw)


def _bar_labels(ax, bars, vals, errs, method, size=7.2):
    eva = method == "EVA-Guard (proposition)"
    for bar, v, e in zip(bars, vals, errs):
        ax.text(bar.get_x() + bar.get_width() / 2, v + e + 0.015, f"{v:.2f}", ha="center", va="bottom",
                fontsize=size, color=T.TEAL_DARK if eva else T.MUTED, fontweight="bold" if eva else "normal")


# ---------------------------------------------------------------------------
def architecture(path):
    fig, ax = plt.subplots(figsize=(13, 6.2))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    def box(x, y, w, h, title, sub, color):
        fc, ec = T.box_colors(color)
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.14",
                                    fc=fc, ec=ec, lw=1.5))
        ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="top", fontsize=10.5, weight="semibold",
                color=INK)
        ax.text(x + w / 2, y + h - 0.68, sub, ha="center", va="top", fontsize=8.4, color=T.GRAPHITE,
                linespacing=1.35)

    def arrow(x1, y1, x2, y2, label="", dy=0.13, style="-|>"):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=14,
                                     color=T.MUTED, lw=1.3))
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", fontsize=7.8, color=T.MUTED,
                    fontfamily=T.MONO)

    # top row: monitoring stream -> detection -> interpretation -> correlation
    box(0.2, 3.9, 2.3, 2.0, "Nœud Ethereum (geth)",
        "jumeau numérique simulé\nP2P · Système · RPC\nfenêtres de 10 s", "#f6f8fa")
    box(3.2, 3.9, 2.1, 2.0, "1. Détection", "RandomForest\n+ IsolationForest\ndéclenchement 2 sur 3", "#dbeafe")
    box(5.9, 3.9, 2.3, 2.0, "2. Interprétation", "LLM + RAG\nhypothèses classées\n(attaques et bénins)", "#dbeafe")
    box(8.8, 3.9, 2.0, 2.0, "3. Corrélation", "fusion LLM + ML\ncohérence des couches\nP2P / Système / RPC", "#dbeafe")
    # bottom row: knowledge base, evidence tools, confirmation
    box(2.6, 0.3, 2.9, 2.3, "Base de connaissances",
        "3 attaques · 5 bénins\nsignatures, plans de preuves,\ncontre-preuves, remèdes\n3 articles de référence",
        "#fff4d6")
    box(6.0, 0.3, 1.9, 2.3, "Outils de preuve",
        "audit admin.peers\nnœuds de référence\ncapture :30303\npidstat · sonde RPC\njournaux proxy RPC",
        "#f6f8fa")
    box(8.8, 0.3, 2.0, 2.3, "4. Confirmation", "≥ 3 preuves\n≥ 2 sources distinctes\n0 contre-preuve", "#dbeafe")
    box(11.35, 1.5, 1.5, 2.3, "5. Rapport", "rapport FR\nchronologie\npreuves\nremèdes", "#dbeafe")
    # flows
    arrow(2.5, 4.9, 3.2, 4.9, "métriques")
    arrow(5.3, 4.9, 5.9, 4.9, "incident")
    arrow(8.2, 4.9, 8.8, 4.9, "hypothèses")
    arrow(10.3, 3.9, 10.3, 2.6)
    ax.text(10.38, 3.25, "H1, H2\nà tester", fontsize=7.8, color=T.MUTED, va="center")
    arrow(5.0, 2.6, 6.3, 3.9)
    ax.text(5.15, 3.3, "RAG", fontsize=7.8, color=T.MUTED, ha="right", fontfamily=T.MONO)
    arrow(8.8, 1.85, 7.9, 1.85)
    ax.text(8.35, 1.98, "requêtes", ha="center", fontsize=7.5, color=T.MUTED)
    arrow(7.9, 1.0, 8.8, 1.0)
    ax.text(8.35, 1.13, "valeurs", ha="center", fontsize=7.5, color=T.MUTED)
    arrow(5.5, 1.45, 6.0, 1.45)
    ax.text(5.75, 1.58, "plan", ha="center", fontsize=7.5, color=T.MUTED)
    arrow(10.8, 2.0, 11.35, 2.0)
    ax.text(11.075, 1.85, "alerte /\nrejet", ha="center", va="top", fontsize=7.2, color=T.MUTED)
    ax.annotate("", xy=(7.8, 3.9), xytext=(9.0, 2.6), arrowprops=dict(arrowstyle="-|>", color=T.CORAL_DARK,
                lw=1.3, ls="--", connectionstyle="arc3,rad=0.3"))
    ax.text(7.15, 3.2, "preuves insuffisantes :\nnouvelle analyse +30 s (≤ 3×)", fontsize=7.8,
            color=T.CORAL_DARK, ha="center", va="center")
    ax.text(0.2, 0.05, "Chaque agent écrit sa décision dans la trace de l'orchestrateur "
            "(affichée dans le tableau de bord et le rapport).", fontsize=7.8, color=T.MUTED)
    ax.text(6.5, 6.05, "EVA-Guard : détection et confirmation agentiques d'attaques sur un nœud Ethereum",
            ha="center", fontsize=12.5, fontfamily=T.HEAD, weight="semibold", color=INK)
    _save(fig, path)


# ---------------------------------------------------------------------------
def main_results(agg: pd.DataFrame, path):
    metrics = [("precision", "Précision"), ("recall", "Rappel"), ("f1", "F1"), ("fpr", "Taux de FP")]
    titles = {"open": "Protocole ouvert (bénins inconnus du ML)",
              "closed": "Protocole fermé (tout vu à l'entraînement)"}
    protos = [p for p in titles if p in set(agg["protocol"])]
    fig, axes = plt.subplots(1, len(protos), figsize=(6 * len(protos), 4.2), sharey=True, squeeze=False)
    axes = axes[0]
    n_seeds = agg.attrs.get("n_seeds", 5)
    for ax, proto in zip(axes, protos):
        title = titles[proto]
        sub = agg[agg["protocol"] == proto].set_index("method")
        x = np.arange(len(metrics))
        w = 0.26
        for i, m in enumerate(COL):
            if m not in sub.index:
                continue
            vals = [sub.loc[m, f"{k}_mean"] for k, _ in metrics]
            errs = [float(np.nan_to_num(sub.loc[m, f"{k}_std"])) for k, _ in metrics]
            bars = ax.bar(x + (i - 1) * w, vals, w, yerr=errs, capsize=3, color=COL[m], label=m,
                          edgecolor="white", linewidth=0.8, error_kw={"ecolor": T.GRAPHITE, "lw": 0.9})
            _bar_labels(ax, bars, vals, errs, m)
        ax.set_xticks(x, [lbl for _, lbl in metrics])
        ax.set_ylim(0, 1.15)
        _title(ax, title)
        ax.grid(axis="y")
        ax.set_axisbelow(True)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", fontsize=9, ncol=3, bbox_to_anchor=(0.5, -0.06))
    axes[0].set_ylabel(f"score (moyenne ± écart-type, {n_seeds} graine(s))")
    _save(fig, path)


def ablation(agg: pd.DataFrame, path, protocol="open"):
    sub = agg[(agg["protocol"] == protocol) & (~agg["method"].str.startswith("B1b"))].copy()
    sub = sub.iloc[::-1]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.2), sharey=True)
    colors = [COL.get(m) or (T.VIOLET if m.startswith("B2") else T.SLATE if m.startswith("B1")
                             else T.ABLATION_COL) for m in sub["method"]]
    for ax, (k, lbl) in zip(axes, [("f1", "F1"), ("fpr", "Taux de faux positifs"),
                                   ("conf_delay_s", "Temps de confirmation (s)")]):
        ax.barh(sub["method"], sub[f"{k}_mean"].fillna(0), xerr=sub[f"{k}_std"].fillna(0),
                color=colors, capsize=2, error_kw={"ecolor": T.GRAPHITE, "lw": 0.8})
        span = float(np.nanmax(sub[f"{k}_mean"] + sub[f"{k}_std"].fillna(0))) or 1.0
        for y, (m, v, s) in enumerate(zip(sub["method"], sub[f"{k}_mean"], sub[f"{k}_std"].fillna(0))):
            eva = m == "EVA-Guard (proposition)"
            ax.text(v + s + 0.02 * span, y, f"{v:.2f}" if k != "conf_delay_s" else f"{v:.0f}",
                    va="center", fontsize=7.5, color=T.TEAL_DARK if eva else T.MUTED,
                    fontweight="bold" if eva else "normal")
        ax.set_xlim(0, span * 1.18)
        _title(ax, lbl)
        ax.grid(axis="x")
        ax.set_axisbelow(True)
    for lbl in axes[0].get_yticklabels():
        if lbl.get_text() == "EVA-Guard (proposition)":
            lbl.set_fontweight("bold")
            lbl.set_color(T.TEAL_DARK)
    fig.suptitle(f"Étude d'ablation — protocole {'ouvert' if protocol == 'open' else 'fermé'} "
                 f"({agg.attrs.get('n_seeds', 5)} graine(s))", fontfamily=T.HEAD, weight="semibold",
                 color=INK)
    _save(fig, path)


def scenario_rates(per_sc: pd.DataFrame, path, protocol="open"):
    order = C.ATTACKS + C.BENIGN + ["normal"]
    sub = per_sc[(per_sc["protocol"] == protocol) & (per_sc["method"].isin(COL))].set_index("method")
    sub = sub.loc[[m for m in COL if m in sub.index], order]
    fig, ax = plt.subplots(figsize=(12, 2.9))
    data = sub.values.astype(float)
    good = np.zeros_like(data)
    good[:, :3] = data[:, :3]
    good[:, 3:] = 1 - data[:, 3:]
    ax.imshow(good, cmap=T.heat_cmap(), vmin=0, vmax=1, aspect="auto")
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            dark = good[i, j] > 0.85 or good[i, j] < 0.15
            ax.text(j, i, f"{data[i, j]:.0%}", ha="center", va="center", fontsize=9.5,
                    color="white" if dark else INK, weight="bold", fontfamily=T.MONO)
    ax.set_xticks(range(len(order)), [SCEN_FR[s] for s in order], rotation=20, ha="right")
    ax.set_yticks(range(len(sub.index)), sub.index)
    ax.set_xticks(np.arange(-0.5, len(order), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(sub.index), 1), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="both", length=0)
    ax.axvline(2.5, color="white", lw=5)
    _title(ax, "Taux d'alerte par scénario (attaques : taux de détection ; bénins : taux de fausses alertes)"
           "\n* = bénin jamais vu par le ML (protocole ouvert)", fontsize=10)
    for s in ax.spines.values():
        s.set_visible(False)
    _save(fig, path)


def delays(episodes: pd.DataFrame, path, protocol="open"):
    sub = episodes[(episodes["protocol"] == protocol) & (episodes["kind"] == "attack")
                   & (episodes["method"].isin(COL))]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, k, title in zip(axes, ["det_delay_s", "conf_delay_s"],
                            ["Temps de détection (ouverture d'incident)", "Temps jusqu'à l'alerte confirmée"]):
        g = sub.groupby(["scenario", "method"])[k].mean().unstack("method")
        g = g.loc[C.ATTACKS, [m for m in COL if m in g.columns]]
        x = np.arange(len(g.index))
        for i, m in enumerate(g.columns):
            ax.bar(x + (i - 1) * 0.26, g[m], 0.26, color=COL[m], label=m, edgecolor="white", linewidth=0.8)
        ax.set_xticks(x, [SCEN_FR[s] for s in g.index])
        _title(ax, title)
        ax.grid(axis="y")
        ax.set_axisbelow(True)
    axes[0].set_ylabel("secondes après le début de l'attaque")
    axes[1].legend(fontsize=8)
    _save(fig, path)


def intensity_recall(episodes: pd.DataFrame, path, protocol="open"):
    sub = episodes[(episodes["protocol"] == protocol) & (episodes["kind"] == "attack")
                   & (episodes["method"].isin(COL))]
    g = sub.groupby(["intensity", "method"])["detected"].mean().unstack("method")
    g = g.loc[[i for i in C.INTENSITIES if i in g.index], [m for m in COL if m in g.columns]]
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    x = np.arange(len(g.index))
    for i, m in enumerate(g.columns):
        ax.bar(x + (i - 1) * 0.26, g[m], 0.26, color=COL[m], label=m, edgecolor="white", linewidth=0.8)
    ax.set_xticks(x, [{"low": "faible", "medium": "moyenne", "high": "forte"}[i] for i in g.index])
    ax.set_ylim(0, 1.1)
    ax.set_ylabel("rappel")
    _title(ax, "Rappel selon l'intensité de l'attaque")
    # legend below the axes so it never covers the bars
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    _save(fig, path)


def example_episode(ep: pd.DataFrame, scores: pd.DataFrame, result: dict | None, path, title: str):
    feats = [("peer_churn", "churn des pairs"), ("inbound_ratio", "part de pairs entrants"),
             ("tx_announce_rate", "annonces de tx /s"), ("rpc_rate", "requêtes RPC /s")]
    t = ep["t"].values
    fig, axes = plt.subplots(len(feats) + 1, 1, figsize=(11, 7.5), sharex=True)
    es, ee = int(ep["event_start"].iloc[0]), int(ep["event_end"].iloc[0])
    for ax, (f, lbl) in zip(axes, feats):
        ax.plot(t, ep[f].values, color=T.GRAPHITE, lw=1.2)
        ax.set_ylabel(lbl, fontsize=8)
    axes[-1].plot(t, scores["p_attack"].values, color=T.TEAL, lw=1.6, label="P(attaque) RF")
    axes[-1].plot(t, scores["if_anomaly"].astype(float).values * 0.95, ".", color=T.AMBER, ms=4,
                  label="anomalie IF")
    axes[-1].set_ylim(-0.05, 1.05)
    axes[-1].set_ylabel("détection", fontsize=8)
    axes[-1].legend(fontsize=7.5, loc="upper left")
    axes[-1].set_xlabel("fenêtre de 10 s")
    for ax in axes:
        ax.grid(axis="y")
        if es >= 0:
            ax.axvspan(es, ee, color=T.CORAL_SOFT, alpha=0.8, lw=0)
        if result:
            ax.axvspan(result["open_t"], result["close_t"], color=T.TEAL_SOFT, alpha=0.75, lw=0)
            if result.get("alert_t") is not None:
                ax.axvline(result["alert_t"], color=T.CORAL_DARK, lw=1.8)
    _title(axes[0], title + "\n" + SPAN_NOTE, fontsize=10)
    _save(fig, path)
