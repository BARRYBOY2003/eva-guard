"""Evaluate EVA-Guard and the baselines on the real lab dataset.

    py -3.12 -X utf8 scripts/lab_evaluate.py            # needs data/lab/lab_dataset.csv

Protocol
* 4-fold cross-validation by episode, stratified by scenario and intensity (column
  `fold` written by lab_record.py): every episode is tested exactly once, by a
  detector trained and calibrated on the 3 other folds only.
* open world: the "unseen" benign scenarios (indexer_backfill, node_restart) are
  never used for training, as in the simulated experiment.
* nothing is tuned on the lab data: the detector, the agents, the floors of the
  checks and the confirmation rule (k >= 3 proofs from >= 2 sources, no
  counter-proof) are exactly those of the simulated experiment. Only the window
  length changes (2 s instead of 10 s).

Outputs (results/lab/):
    episodes.csv       one row per (method, test episode)
    evidence.csv       for EVA-Guard, every check run on the rpc_flood hypothesis
    summary.csv        pooled metrics per method (with TP / FN / FP / TN)
    per_scenario.csv   alert rate per scenario; per_variant.csv detection per flood type
    lab_stats.csv      real measurements per scenario (event windows)
    summary.md         tables used in the report
    figures/lab_*.png  figures; reports/lab_*.md example incident reports
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from evaguard import config as C  # noqa: E402
from evaguard import evaluation as E  # noqa: E402
from evaguard import theme as T  # noqa: E402
from evaguard.agents import Orchestrator  # noqa: E402
from evaguard.detection import Detector  # noqa: E402
from evaguard.tools import calibrate  # noqa: E402

METHODS = ["B1 : ML seul", "B1b : ML seul (RF + IF)", "B2 : ML + LLM/RAG", "EVA-Guard (proposition)",
           "sans contre-preuves", "1 source suffit", "sans confirmation"]
MAIN = ["B1 : ML seul", "B2 : ML + LLM/RAG", "EVA-Guard (proposition)"]
COL = T.METHOD_COL
INK = T.INK
SCEN = {"rpc_flood": "Inondation RPC", "legit_tx_burst": "Pic de tx légitime",
        "indexer_backfill": "Rattrapage indexeur*", "node_restart": "Redémarrage*", "normal": "Normal"}
VAR = {"heavy": "lourde (eth_call / getLogs)", "light": "légère (appels simples)",
       "distributed": "distribuée (16 adresses)"}
INT = {"low": "faible", "medium": "moyenne", "high": "forte"}
SHOW = [("precision", "Précision", 2), ("recall", "Rappel", 2), ("f1", "F1", 2), ("fpr", "Taux FP", 2),
        ("fpr_unseen", "FP bénins inconnus", 2), ("det_delay_s", "Délai détection (s)", 1),
        ("conf_delay_s", "Délai alerte (s)", 1), ("llm_calls_per_ep", "Appels LLM / épisode", 2)]
T.apply_matplotlib()


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, keep_default_na=True)
    for c in ("intensity", "variant"):
        df[c] = df[c].fillna("")
    # ML inputs must be finite: a missing system sample keeps the previous value
    ml = list(C.ML_FEATURES)
    df[ml] = df.groupby("episode_id")[ml].ffill().fillna(0.0)
    return df


def run(df: pd.DataFrame):
    rows, evidence, keep = [], [], {}
    for k in sorted(df["fold"].unique()):
        train = df[(df["fold"] != k) & ~df["scenario"].isin(C.UNSEEN_BENIGN)]
        test = df[df["fold"] == k]
        det = Detector().fit(train)
        calib = calibrate(train)
        scores = det.score(test)
        for m in METHODS:
            s = E.METHODS[m]
            orch = None if s is None else Orchestrator(det, calib, s.variant(llm_backend="offline"))
            for eid, ep in test.groupby("episode_id", sort=True):
                ep_scores = scores.loc[ep.index]
                if s is None:
                    res = E.b1_incidents(ep_scores.reset_index(drop=True), E.B1_FLAGS[m])
                else:
                    res = orch.analyze_episode(ep, ep_scores)
                rec = E.episode_record(ep, res)
                rec.update(method=m, seed=int(k), protocol="lab", fold=int(k))
                rows.append(rec)
                if m == "EVA-Guard (proposition)":
                    keep[eid] = (ep, ep_scores.reset_index(drop=True), res, det, calib)
                    for r in res:
                        for ev in r["evidence"]:
                            if ev["hypothesis"] != "rpc_flood":
                                continue
                            for c in ev["support"] + ev["counter"]:
                                evidence.append({"episode_id": eid, "scenario": rec["scenario"],
                                                 "variant": rec["variant"], "intensity": rec["intensity"],
                                                 "event_start": rec["event_start"],
                                                 "event_end": rec["event_end"],
                                                 "t": ev["t"], "status": ev["status"], **{
                                                     x: c[x] for x in ("check", "kind", "source", "observable",
                                                                       "value", "threshold", "passed",
                                                                       "available")}})
    return pd.DataFrame(rows), pd.DataFrame(evidence), keep


def lab_stats(df: pd.DataFrame) -> pd.DataFrame:
    ev = df[(df["event_start"] < 0) | ((df["t"] >= df["event_start"]) & (df["t"] < df["event_end"]))]
    cols = {"rpc_rate": "req/s", "rpc_latency_p95_ms": "p95 (ms)", "rpc_error_rate": "erreurs",
            "obs_rpc_top_client_share": "part du 1er client", "obs_rpc_known_client_share": "part connue",
            "obs_probe_latency_ms": "sonde (ms)", "obs_geth_cpu_pct": "CPU geth (%)"}
    key = ev["scenario"] + np.where(ev["variant"] != "", " / " + ev["variant"], "")
    out = ev.groupby(key)[list(cols)].mean().rename(columns=cols)
    out.insert(0, "épisodes", ev.groupby(key)["episode_id"].nunique())
    return out.round(3)


def cell(v, nd):
    return "—" if pd.isna(v) else f"{v:.{nd}f}"


def summary_tables(episodes: pd.DataFrame):
    summ = pd.DataFrame([{"method": m, **E.metrics(g)} for m, g in episodes.groupby("method", sort=False)])
    g = episodes.copy()
    g["rate"] = np.where(g["kind"] == "attack", g["detected"], g["alerted"]).astype(float)
    per_sc = g.groupby(["method", "scenario"], sort=False)["rate"].mean().unstack("scenario")
    att = g[g["kind"] == "attack"]
    per_var = att.groupby(["method", "variant", "intensity"], sort=False)["detected"].mean().unstack(
        ["variant", "intensity"])
    cols = [(v, i) for v in VAR for i in INT if (v, i) in per_var.columns]
    return summ, per_sc, per_var[cols]


def md(summ, per_sc, per_var, stats, ev, meta, elapsed) -> str:
    n = meta["n_episodes"]
    L = ["# Résultats EVA-Guard sur le laboratoire réel", "",
         f"Données : {n} épisodes réels enregistrés sur un nœud geth {meta['geth']} local "
         f"(fenêtres de {C.WINDOW_SECONDS} s, {C.EPISODE_WINDOWS} fenêtres par épisode). "
         f"Validation croisée à 4 plis par épisode, protocole ouvert. Durée de l'évaluation : {elapsed:.0f} s.",
         "Aucun seuil n'a été ajusté sur ces données : mêmes modèles, mêmes planchers, même règle "
         "de confirmation que l'expérience simulée.", "",
         "## Comparaison (épisodes de test regroupés)", "",
         "| Méthode | " + " | ".join(c[1] for c in SHOW) + " | VP / FN / FP / VN |",
         "|---|" + "---|" * (len(SHOW) + 1)]
    for _, r in summ.iterrows():
        name = f"**{r['method']}**" if r["method"] == "EVA-Guard (proposition)" else r["method"]
        L.append(f"| {name} | " + " | ".join(cell(r[k], nd) for k, _, nd in SHOW)
                 + f" | {r['tp']} / {r['fn']} / {r['fp']} / {r['tn']} |")
    order = [s for s in SCEN if s in per_sc.columns]
    L += ["", "## Taux d'alerte par scénario", "",
          "Attaque : taux de détection (plus haut = mieux). Bénins et normal : taux de fausses alertes "
          "(plus bas = mieux). * = jamais vu à l'entraînement.", "",
          "| Méthode | " + " | ".join(SCEN[s] for s in order) + " |", "|---|" + "---|" * len(order)]
    for m in per_sc.index:
        L.append(f"| {m} | " + " | ".join(f"{per_sc.loc[m, s]:.0%}" for s in order) + " |")
    L += ["", "## Détection de l'inondation RPC par type et intensité", "",
          "| Méthode | " + " | ".join(f"{VAR[v].split(' ')[0]} {INT[i]}" for v, i in per_var.columns) + " |",
          "|---|" + "---|" * len(per_var.columns)]
    for m in per_var.index:
        L.append(f"| {m} | " + " | ".join(f"{per_var.loc[m, c]:.0%}" for c in per_var.columns) + " |")
    if len(ev):
        during = ev[(ev["t"] >= ev["event_start"]) & (ev["t"] <= ev["event_end"] + C.DETECTION["cooldown"])]
        last = during.sort_values("t").groupby(["episode_id", "check"]).tail(1)
        att = last[last["scenario"] == "rpc_flood"].copy()
        att["row"] = np.where(att["kind"] == "counter", att["check"] + " (contre-preuve)", att["check"])
        tab = att.groupby(["variant", "row"])["passed"].mean().unstack("variant")
        tab = tab[[v for v in VAR if v in tab.columns]]
        tab = tab.loc[sorted(tab.index, key=lambda r: ("contre" in r, r))]
        n_ep = att.groupby("variant")["episode_id"].nunique()
        L += ["", "## Preuves réunies par l'agent de confirmation (inondations, dernière vérification "
              "pendant l'événement)", "",
              "Part des épisodes testés où la vérification est positive. Une contre-preuve positive "
              "réfute l'hypothèse.", "",
              "| Vérification | " + " | ".join(f"{VAR[v]} (n={n_ep[v]})" for v in tab.columns) + " |",
              "|---|" + "---|" * len(tab.columns)]
        for c in tab.index:
            L.append(f"| {c} | " + " | ".join(f"{tab.loc[c, v]:.0%}" for v in tab.columns) + " |")
    L += ["", "## Mesures réelles par scénario (fenêtres de l'événement)", "",
          "| Scénario | " + " | ".join(stats.columns) + " |", "|---|" + "---|" * len(stats.columns)]
    for idx, r in stats.iterrows():
        L.append(f"| {idx} | " + " | ".join(f"{v:g}" for v in r.values) + " |")
    return "\n".join(L) + "\n"


def fig_lab_setup(path: Path, geth: str):
    """Block diagram of the real lab (everything on the loopback interface)."""
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    fig, ax = plt.subplots(figsize=(13, 5.6))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 5.6)
    ax.axis("off")

    def box(x, y, w, h, title, sub, color):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12",
                                    fc=T.box_colors(color)[0], ec=T.box_colors(color)[1], lw=1.4))
        ax.text(x + w / 2, y + h - 0.2, title, ha="center", va="top", fontsize=10, weight="semibold", color=INK)
        ax.text(x + w / 2, y + h - 0.55, sub, ha="center", va="top", fontsize=8, color=T.GRAPHITE,
                linespacing=1.3)

    def arrow(x1, y1, x2, y2, label="", color=T.MUTED, dy=0.12, rad=0.0):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14, color=color,
                                     lw=1.3, connectionstyle=f"arc3,rad={rad}"))
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", fontsize=7.6, color=color)

    box(0.2, 3.55, 2.9, 1.3, "8 clients connus", "127.0.0.2 à .9 (liste blanche)\nportefeuilles, dApps, explorateur,\n"
        "indexeur, relais : arrivées de Poisson", "#e8f5e9")
    box(0.2, 2.05, 2.9, 1.3, "Événements bénins", "pic de transactions légitime\nrattrapage de l'indexeur (127.0.0.7)\n"
        "redémarrage de geth", "#fff4d6")
    box(0.2, 0.55, 2.9, 1.3, "Attaquant : inondation RPC", "127.0.1.10 à .25 (hors liste)\n"
        "lourde : eth_call coûteux + getLogs\nlégère · distribuée (16 adresses)", "#fde2e1")
    box(4.0, 2.05, 2.6, 2.1, "Proxy RPC :18600", "point d'entrée public\njournal d'accès type nginx :\n"
        "heure, IP client, méthode,\nlatence, statut", "#f6f8fa")
    box(4.0, 0.3, 2.6, 1.3, "Sonde RPC externe", "eth_blockNumber toutes les 0,5 s\nvia le proxy (127.0.0.250)",
        "#f6f8fa")
    box(7.5, 2.05, 2.6, 2.1, f"geth {geth} --dev", "un bloc toutes les 2 s\nJSON-RPC 127.0.0.1:18545\n"
        "4 cœurs (GOMAXPROCS)\naucun pair P2P", "#dbeafe")
    box(10.75, 1.0, 2.05, 3.6, "Collecteur", "fenêtres de 2 s\n\n· journaux du proxy\n· sonde externe\n"
        "· processus geth (psutil)\n· âge du dernier bloc\n\nmêmes colonnes\nque le simulateur\n↓\nEVA-Guard inchangé",
        "#dbeafe")
    arrow(3.1, 4.2, 4.0, 3.75)
    arrow(3.1, 2.7, 4.0, 2.9)
    arrow(3.1, 1.2, 4.0, 2.25, color=T.CORAL_DARK)
    arrow(6.6, 3.1, 7.5, 3.1, "JSON-RPC")
    arrow(5.3, 1.6, 5.3, 2.05)
    arrow(10.1, 2.6, 10.75, 2.6, "psutil", dy=-0.28)
    arrow(5.3, 4.15, 11.2, 4.6, "journal d'accès", rad=-0.18, dy=0.55)
    arrow(6.6, 0.95, 10.75, 1.5, "latence, échecs")
    ax.text(6.5, 5.42, "Laboratoire réel : un nœud geth local et une vraie inondation RPC "
            "(tout sur 127.0.0.1, rien ne sort de la machine)", ha="center", fontsize=11.5, weight="semibold",
            color=INK, fontfamily=T.HEAD)
    ax.text(0.2, 0.02, "Pas de P2P (--dev, 0 pair) : Eclipse et DoS P2P restent simulés. Audit des pairs, "
            "capture :30303 et nœuds de référence : indisponibles (NaN), signalés comme tels par les agents.",
            fontsize=7.8, color=T.MUTED)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_variants(episodes: pd.DataFrame, path: Path):
    att = episodes[(episodes["kind"] == "attack") & episodes["method"].isin(MAIN)]
    g = att.groupby(["variant", "method"])["detected"].mean().unstack("method")
    g = g.loc[[v for v in VAR if v in g.index], [m for m in MAIN if m in g.columns]]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    x = np.arange(len(g.index))
    for i, m in enumerate(g.columns):
        ax.bar(x + (i - 1) * 0.26, g[m], 0.26, color=COL[m], label=m, edgecolor="white", linewidth=0.8)
    ax.set_xticks(x, [VAR[v] for v in g.index], fontsize=8.5)
    ax.set_ylim(0, 1.1)
    ax.set_ylabel("taux de détection")
    ax.set_title("Laboratoire réel : détection par type d'inondation RPC", fontsize=10.5, fontfamily=T.HEAD)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_episode(ep: pd.DataFrame, scores: pd.DataFrame, res: list[dict], path: Path, title: str):
    feats = [("rpc_rate", "requêtes RPC /s"), ("obs_rpc_top_client_share", "part du 1er client"),
             ("obs_geth_cpu_pct", "CPU geth (%)"), ("obs_probe_latency_ms", "latence sonde (ms)")]
    t = ep["t"].values * C.WINDOW_SECONDS
    es, ee = int(ep["event_start"].iloc[0]), int(ep["event_end"].iloc[0])
    fig, axes = plt.subplots(len(feats) + 1, 1, figsize=(10, 7.2), sharex=True)
    for ax, (f, lbl) in zip(axes, feats):
        ax.plot(t, ep[f].values, color=T.GRAPHITE, lw=1.2)
        ax.set_ylabel(lbl, fontsize=8)
    axes[-1].plot(t, scores["p_attack"].values, color=T.TEAL, lw=1.6, label="P(attaque) RF")
    axes[-1].plot(t, scores["if_anomaly"].astype(float).values * 0.95, ".", color=T.AMBER, ms=4,
                  label="anomalie IF")
    axes[-1].set_ylim(-0.05, 1.05)
    axes[-1].set_ylabel("détection", fontsize=8)
    axes[-1].legend(fontsize=7.5, loc="upper left")
    axes[-1].set_xlabel("temps (s)")
    ws = C.WINDOW_SECONDS
    for ax in axes:
        ax.grid(axis="y")
        if es >= 0:
            ax.axvspan(es * ws, ee * ws, color=T.CORAL_SOFT, alpha=0.8, lw=0)
        for r in res:
            ax.axvspan(r["open_t"] * ws, r["close_t"] * ws, color=T.TEAL_SOFT, alpha=0.75, lw=0)
            if r.get("alert_t") is not None:
                ax.axvline(r["alert_t"] * ws, color=T.CORAL_DARK, lw=1.8)
    axes[0].set_title(title + "\nrose = événement réel · turquoise = incident ouvert · trait rouge = alerte confirmée",
                      fontsize=10, fontfamily=T.HEAD)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def pick(episodes: pd.DataFrame, **cond):
    g = episodes[episodes["method"] == "EVA-Guard (proposition)"]
    for k, v in cond.items():
        g = g[g[k] == v]
    return int(g["episode_id"].iloc[0]) if len(g) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "lab" / "lab_dataset.csv"))
    ap.add_argument("--out", default=str(ROOT / "results" / "lab"))
    a = ap.parse_args()
    data = Path(a.data)
    meta_run = json.loads(data.with_suffix(".json").read_text(encoding="utf-8"))
    C.WINDOW_SECONDS = meta_run["window_seconds"]           # 2 s windows in the lab
    C.EPISODE_WINDOWS = meta_run["episode_windows"]
    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "reports").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    df = load(data)
    episodes, ev, keep = run(df)
    elapsed = time.time() - t0
    summ, per_sc, per_var = summary_tables(episodes)
    stats = lab_stats(df)
    episodes.to_csv(out / "episodes.csv", index=False)
    ev.to_csv(out / "evidence.csv", index=False)
    summ.to_csv(out / "summary.csv", index=False)
    per_sc.to_csv(out / "per_scenario.csv")
    per_var.to_csv(out / "per_variant.csv")
    stats.to_csv(out / "lab_stats.csv")
    geth = " ".join(meta_run["geth_version"]).replace("Geth", "").strip()
    meta = {"n_episodes": int(df["episode_id"].nunique()), "geth": geth.split()[-1] if geth else "?"}
    (out / "summary.md").write_text(md(summ, per_sc, per_var, stats, ev, meta, elapsed), encoding="utf-8")
    fig_variants(episodes, out / "figures" / "lab_detection_by_variant.png")
    fig_lab_setup(out / "figures" / "lab_setup.png", meta["geth"])
    # example episodes: a confirmed heavy flood, a distributed flood, an indexer backfill
    examples = [("lab_flood_heavy", [dict(scenario="rpc_flood", variant="heavy", intensity="high", detected=True),
                                     dict(scenario="rpc_flood", variant="heavy", detected=True),
                                     dict(scenario="rpc_flood", variant="heavy")],
                 "Inondation RPC lourde réelle"),
                ("lab_flood_distributed", [dict(scenario="rpc_flood", variant="distributed", intensity="high"),
                                           dict(scenario="rpc_flood", variant="distributed")],
                 "Inondation RPC distribuée réelle"),
                ("lab_backfill", [dict(scenario="indexer_backfill")], "Rattrapage de l'indexeur (bénin, jamais vu)")]
    for name, conds, title in examples:
        eid, cond = next(((pick(episodes, **c), c) for c in conds if pick(episodes, **c) is not None), (None, None))
        if eid is None:
            continue
        if keep[eid][0]["intensity"].iloc[0]:
            title += f" ({INT[keep[eid][0]['intensity'].iloc[0]]})"
        ep, sc, res, det, calib = keep[eid]
        fig_episode(ep.reset_index(drop=True), sc, res, out / "figures" / f"{name}.png", title)
        orch = Orchestrator(det, calib, E.BASE.variant(llm_backend="offline"))
        full = orch.analyze_episode(ep, report=True)
        if full:
            hdr = (f"<!-- épisode réel n°{eid} du laboratoire ({cond.get('scenario')}"
                   f"{' / ' + ep['variant'].iloc[0] if ep['variant'].iloc[0] else ''}"
                   f"{' / ' + ep['intensity'].iloc[0] if ep['intensity'].iloc[0] else ''}) -->\n\n")
            best = next((r for r in full if r["verdict"] == "attack"), full[0])
            text = best["report"].replace("données issues du jumeau numérique simulé",
                                          "données réelles du laboratoire : nœud geth local")
            (out / "reports" / f"{name}.md").write_text(hdr + text, encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
