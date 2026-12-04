"""Evaluate EVA-Guard and the baselines on the real P2P lab dataset (Eclipse, P2P DoS).

    py -3.12 -X utf8 scripts/p2p_evaluate.py            # needs data/p2p/p2p_dataset.csv

Same protocol as scripts/lab_evaluate.py:
* 4-fold cross-validation by episode (column `fold` written by p2p_record.py),
  stratified by scenario and intensity: every episode is tested exactly once, by a
  detector trained and calibrated on the 3 other folds only;
* open world: the "unseen" benign scenarios (node_restart, network_degradation)
  are never used for training;
* nothing is tuned on these data: same detector, same agents, same confirmation
  rule (k >= 3 proofs from >= 2 sources, no counter-proof) as the simulated
  experiment. The window length is 2 s instead of 10 s, and the confirmation
  agent uses the "lab_p2p" evidence profile (evaguard/tools.py PROFILES), fixed
  after the 6-episode pilot run, which is not part of this campaign.

Outputs (results/p2p/): episodes.csv, evidence.csv, summary.csv, per_scenario.csv,
per_variant.csv, p2p_stats.csv, overfit.csv (training vs test scores),
summary.md, figures/p2p_*.png, reports/p2p_*.md
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import lab_evaluate as LE  # noqa: E402  (shared loading, styles and helpers)
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from evaguard import config as C  # noqa: E402
from evaguard import evaluation as E  # noqa: E402
from evaguard import theme as T  # noqa: E402
from evaguard.agents import Orchestrator  # noqa: E402
from evaguard.detection import Detector  # noqa: E402
from evaguard.tools import calibrate  # noqa: E402

METHODS, MAIN, COL, INK, INT, SHOW = LE.METHODS, LE.MAIN, LE.COL, LE.INK, LE.INT, LE.SHOW
HYP = ("eclipse", "p2p_dos")
PROFILE = "lab_p2p"
SCEN = {"eclipse": "Eclipse", "p2p_dos": "DoS P2P", "legit_tx_burst": "Pic de tx légitime",
        "honest_churn": "Rotation des pairs", "node_restart": "Redémarrage*",
        "network_degradation": "Dégradation réseau*", "normal": "Normal"}
VAR = {("eclipse", "squat"): "Eclipse par occupation", ("eclipse", "restart"): "Eclipse au redémarrage",
       ("p2p_dos", ""): "DoS P2P (inondation de tx)"}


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
            orch = None if s is None else Orchestrator(det, calib, s.variant(llm_backend="offline",
                                                                              profile=PROFILE))
            for eid, ep in test.groupby("episode_id", sort=True):
                ep_scores = scores.loc[ep.index]
                if s is None:
                    res = E.b1_incidents(ep_scores.reset_index(drop=True), E.B1_FLAGS[m])
                else:
                    res = orch.analyze_episode(ep, ep_scores)
                rec = E.episode_record(ep, res)
                rec.update(method=m, seed=int(k), protocol="p2p_lab", fold=int(k))
                rows.append(rec)
                if m != "EVA-Guard (proposition)":
                    continue
                keep[eid] = (ep, ep_scores.reset_index(drop=True), res, det, calib)
                for r in res:
                    for ev in r["evidence"]:
                        if ev["hypothesis"] not in HYP:
                            continue
                        for c in ev["support"] + ev["counter"]:
                            evidence.append({"episode_id": eid, "scenario": rec["scenario"],
                                             "variant": rec["variant"], "intensity": rec["intensity"],
                                             "event_start": rec["event_start"], "event_end": rec["event_end"],
                                             "hypothesis": ev["hypothesis"], "t": ev["t"],
                                             "status": ev["status"],
                                             **{x: c[x] for x in ("check", "kind", "source", "observable",
                                                                  "value", "threshold", "passed", "available")}})
    return pd.DataFrame(rows), pd.DataFrame(evidence), keep


def overfit_check(df: pd.DataFrame, episodes: pd.DataFrame) -> pd.DataFrame:
    """Overfitting check. In every fold, the models are also scored on their own
    training episodes. A large gap between training and test scores means the models
    memorise the ~30 training episodes instead of learning the attacks. Test scores
    are also given on the scenarios seen in training only, since the full test set
    adds the unseen benign events (open world), which is a different effect.
    Diagnostic only: nothing here feeds back into the method."""
    from sklearn.metrics import f1_score
    from evaguard.detection import build_features
    rows, train_eps = [], []
    for k in sorted(df["fold"].unique()):
        train = df[(df["fold"] != k) & ~df["scenario"].isin(C.UNSEEN_BENIGN)]
        test = df[df["fold"] == k]
        det = Detector().fit(train)
        calib = calibrate(train)
        for split, part in (("train", train), ("test", test)):    # window level, RandomForest labels
            pred = det.rf.predict(det.scaler.transform(build_features(part)[det.feature_names]))
            rows.append({"fold": int(k), "split": split, "rf_macro_f1": f1_score(part["label"], pred, average="macro")})
        scores = det.score(train)
        for m in ("B1 : ML seul", "EVA-Guard (proposition)"):
            st = E.METHODS[m]
            orch = None if st is None else Orchestrator(det, calib, st.variant(llm_backend="offline", profile=PROFILE))
            for eid, ep in train.groupby("episode_id", sort=True):
                ep_scores = scores.loc[ep.index]
                res = (E.b1_incidents(ep_scores.reset_index(drop=True), E.B1_FLAGS[m]) if st is None
                       else orch.analyze_episode(ep, ep_scores))
                rec = E.episode_record(ep, res)
                rec.update(method=m, fold=int(k))
                train_eps.append(rec)
    win = pd.DataFrame(rows).groupby("split")["rf_macro_f1"].agg(["mean", "min", "max"])
    tr = pd.DataFrame(train_eps)
    out = []
    for m in ("B1 : ML seul", "EVA-Guard (proposition)"):
        te = episodes[episodes["method"] == m]
        per_fold_tr = [E.metrics(g)["f1"] for _, g in tr[tr["method"] == m].groupby("fold")]
        per_fold_te = [E.metrics(g)["f1"] for _, g in te.groupby("fold")]
        a, b, c = E.metrics(tr[tr["method"] == m]), E.metrics(te), E.metrics(te[~te["unseen"]])
        out.append({"method": m, "f1_train": a["f1"], "f1_test_seen": c["f1"], "f1_test": b["f1"],
                    "f1_test_fold_min": min(per_fold_te), "f1_test_fold_max": max(per_fold_te),
                    "f1_train_fold_min": min(per_fold_tr),
                    "fpr_train": a["fpr"], "fpr_test_seen": c["fpr"], "fpr_test": b["fpr"],
                    "recall_train": a["recall"], "recall_test": b["recall"]})
    out = pd.DataFrame(out)
    out.attrs["rf_window"] = win
    return out


def overfit_md(ov: pd.DataFrame) -> list[str]:
    w = ov.attrs["rf_window"]
    f = lambda v: LE.cell(v, 2)
    L = ["", "## Contrôle du surapprentissage", "",
         "Les mêmes modèles sont aussi évalués sur leurs propres épisodes d'entraînement. Un grand écart "
         "entre entraînement et test signale un modèle qui mémorise les ~30 épisodes d'entraînement. "
         "« Test, scénarios vus » retire les bénins jamais vus (redémarrage, dégradation réseau), dont "
         "l'effet relève du monde ouvert et non du surapprentissage. Diagnostic seulement : rien n'est "
         "réajusté.", "",
         "| Méthode | F1 entraînement | F1 test, scénarios vus | F1 test | F1 test par pli (min – max) "
         "| Taux FP entraînement | Taux FP test, scénarios vus | Taux FP test | Rappel entraînement | Rappel test |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in ov.iterrows():
        L.append(f"| {r['method']} | {f(r['f1_train'])} | {f(r['f1_test_seen'])} | {f(r['f1_test'])} | "
                 f"{f(r['f1_test_fold_min'])} – {f(r['f1_test_fold_max'])} | {f(r['fpr_train'])} | "
                 f"{f(r['fpr_test_seen'])} | {f(r['fpr_test'])} | {f(r['recall_train'])} | {f(r['recall_test'])} |")
    L += ["", f"RandomForest, par fenêtre (F1 macro sur les étiquettes normal / eclipse / p2p_dos) : "
              f"entraînement {f(w.loc['train', 'mean'])}, test {f(w.loc['test', 'mean'])} "
              f"(plis : {f(w.loc['test', 'min'])} – {f(w.loc['test', 'max'])})."]
    return L


STAT_COLS = {"peer_count": "pairs", "obs_known_peer_share": "part connue",
             "obs_unique_subnet_ratio": "diversité /24", "obs_head_lag_blocks": "retard (blocs)",
             "p2p_msg_rate": "msg P2P/s", "tx_announce_rate": "annonces tx/s",
             "p2p_ingress_kbps": "entrée (ko/s)", "obs_top_src_ip_share": "part 1re IP",
             "obs_geth_cpu_pct": "CPU geth (%)", "obs_block_import_ms": "import bloc (ms)",
             "obs_probe_latency_ms": "sonde RPC (ms)"}


def p2p_stats(df: pd.DataFrame) -> pd.DataFrame:
    ev = df[(df["event_start"] < 0) | ((df["t"] >= df["event_start"]) & (df["t"] < df["event_end"]))]
    key = ev["scenario"] + np.where(ev["variant"] != "", " / " + ev["variant"], "")
    out = ev.groupby(key)[list(STAT_COLS)].mean().rename(columns=STAT_COLS)
    out["retard (blocs)"] = ev.groupby(key)["obs_head_lag_blocks"].max()   # worst lag of the event
    out = out.rename(columns={"retard (blocs)": "retard max (blocs)"})
    out.insert(0, "épisodes", ev.groupby(key)["episode_id"].nunique())
    return out.round(2)


def summary_tables(episodes: pd.DataFrame):
    summ = pd.DataFrame([{"method": m, **E.metrics(g)} for m, g in episodes.groupby("method", sort=False)])
    g = episodes.copy()
    g["rate"] = np.where(g["kind"] == "attack", g["detected"], g["alerted"]).astype(float)
    per_sc = g.groupby(["method", "scenario"], sort=False)["rate"].mean().unstack("scenario")
    att = g[g["kind"] == "attack"]
    per_var = att.groupby(["method", "scenario", "variant", "intensity"], sort=False)["detected"].mean() \
        .unstack(["scenario", "variant", "intensity"])
    cols = [(s, v, i) for (s, v) in VAR for i in INT if (s, v, i) in per_var.columns]
    return summ, per_sc, per_var[cols]


def evidence_table(ev: pd.DataFrame) -> list[str]:
    """Last check of each kind during the event, on the hypothesis that matches the attack."""
    if not len(ev):
        return []
    during = ev[(ev["t"] >= ev["event_start"]) & (ev["t"] <= ev["event_end"] + C.DETECTION["cooldown"])
                & (ev["hypothesis"] == ev["scenario"])]
    last = during.sort_values("t").groupby(["episode_id", "check"]).tail(1).copy()
    last["grp"] = list(zip(last["scenario"], last["variant"]))
    last["row"] = np.where(last["kind"] == "counter", last["check"] + " (contre-preuve)", last["check"])
    last["src_row"] = last["row"] + " — " + last["source"]
    out = []
    for hyp in HYP:
        sub = last[last["scenario"] == hyp]
        if not len(sub):
            continue
        grps = [g for g in VAR if g[0] == hyp and g in set(sub["grp"])]
        n_ep = sub.groupby("grp")["episode_id"].nunique()
        out += ["", f"### Hypothèse {SCEN[hyp]}", "",
                "| Vérification — source | " + " | ".join(f"{VAR[g]} (n={n_ep[g]})" for g in grps) + " |",
                "|---|" + "---|" * len(grps)]
        rows = sorted(sub["src_row"].unique(), key=lambda r: ("contre" in r, r))
        for r in rows:
            cells = []
            for g in grps:
                x = sub[(sub["src_row"] == r) & (sub["grp"] == g)]
                if not len(x):
                    cells.append("—")
                    continue
                avail = x["available"].mean()
                txt = f"{x['passed'].mean():.0%}"
                if avail < 1:
                    txt += f" (mesurable {avail:.0%})"
                cells.append(txt)
            out.append(f"| {r} | " + " | ".join(cells) + " |")
    return out


def md(summ, per_sc, per_var, stats, ev, meta, elapsed) -> str:
    L = ["# Résultats EVA-Guard sur le laboratoire P2P réel (Eclipse, DoS P2P)", "",
         f"Données : {meta['n_episodes']} épisodes réels enregistrés sur un réseau local de 15 nœuds geth "
         f"{meta['geth']} (fenêtres de {C.WINDOW_SECONDS} s, {C.EPISODE_WINDOWS} fenêtres par épisode). "
         f"Validation croisée à 4 plis par épisode, protocole ouvert. Durée de l'évaluation : {elapsed:.0f} s.",
         "Aucun seuil n'a été ajusté sur ces données : mêmes modèles et même règle de confirmation "
         "que l'expérience simulée. L'agent de confirmation utilise le profil de preuves « lab_p2p », "
         "figé après le pilote de 6 épisodes (hors campagne) : planchers absolus d'échelle mainnet "
         "retirés (CPU, import de bloc, sonde), vérifications de type de message remplacées par le "
         "volume entrant capturé et le pool de transactions.", "",
         "## Comparaison (épisodes de test regroupés)", "",
         "| Méthode | " + " | ".join(c[1] for c in SHOW) + " | VP / FN / FP / VN |",
         "|---|" + "---|" * (len(SHOW) + 1)]
    for _, r in summ.iterrows():
        name = f"**{r['method']}**" if r["method"] == "EVA-Guard (proposition)" else r["method"]
        L.append(f"| {name} | " + " | ".join(LE.cell(r[k], nd) for k, _, nd in SHOW)
                 + f" | {r['tp']} / {r['fn']} / {r['fp']} / {r['tn']} |")
    order = [s for s in SCEN if s in per_sc.columns]
    L += ["", "## Taux d'alerte par scénario", "",
          "Attaque : taux de détection (plus haut = mieux). Bénins et normal : taux de fausses alertes "
          "(plus bas = mieux). * = jamais vu à l'entraînement.", "",
          "| Méthode | " + " | ".join(SCEN[s] for s in order) + " |", "|---|" + "---|" * len(order)]
    for m in per_sc.index:
        L.append(f"| {m} | " + " | ".join(LE.cell(per_sc.loc[m, s] * 100, 0) + " %" for s in order) + " |")
    L += ["", "## Détection par type d'attaque et intensité", "",
          "Intensité : Eclipse = 2 / 4 / 6 nœuds attaquants ; DoS P2P = 200 / 450 / 800 tx/s.", "",
          "| Méthode | " + " | ".join(f"{VAR[(s, v)]} {INT[i]}" for s, v, i in per_var.columns) + " |",
          "|---|" + "---|" * len(per_var.columns)]
    for m in per_var.index:
        L.append(f"| {m} | " + " | ".join(LE.cell(per_var.loc[m, c] * 100, 0) + " %"
                                          for c in per_var.columns) + " |")
    ev_lines = evidence_table(ev)
    if ev_lines:
        L += ["", "## Preuves réunies par l'agent de confirmation (dernière vérification pendant l'attaque)", "",
              "Part des épisodes d'attaque testés où la vérification est positive, sur l'hypothèse qui "
              "correspond à l'attaque. « mesurable » = part des cas où l'observable existait (pas de pair "
              "connecté, nœud arrêté : valeur absente). Une contre-preuve positive réfute l'hypothèse."]
        L += ev_lines
    L += ["", "## Mesures réelles par scénario (moyenne sur les fenêtres de l'événement)", "",
          "| Scénario | " + " | ".join(stats.columns) + " |", "|---|" + "---|" * len(stats.columns)]
    for idx, r in stats.iterrows():
        L.append(f"| {idx} | " + " | ".join("—" if pd.isna(v) else f"{v:g}" for v in r.values) + " |")
    return "\n".join(L) + "\n"


def fig_setup(path: Path, geth: str):
    """Block diagram of the P2P lab (everything on the loopback interface)."""
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    fig, ax = plt.subplots(figsize=(13.5, 6.2))
    ax.set_xlim(0, 13.5)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    def box(x, y, w, h, title, sub, color):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12",
                                    fc=T.box_colors(color)[0], ec=T.box_colors(color)[1], lw=1.4))
        ax.text(x + w / 2, y + h - 0.18, title, ha="center", va="top", fontsize=9.8, weight="semibold", color=INK)
        ax.text(x + w / 2, y + h - 0.52, sub, ha="center", va="top", fontsize=7.9, color=T.GRAPHITE,
                linespacing=1.3)

    def arrow(x1, y1, x2, y2, label="", color=T.MUTED, dy=0.12, rad=0.0):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13, color=color,
                                     lw=1.3, connectionstyle=f"arc3,rad={rad}"))
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", fontsize=7.4, color=color)

    box(3.6, 4.75, 6.2, 0.95, "Pilote de consensus (API engine, JWT)",
        "un bloc toutes les 2 s, envoyé à tous les nœuds ; pendant l'Eclipse, ni les attaquants\n"
        "ni la victime ne le reçoivent (moitié consensus de l'attaque, modélisée)",
        "#ede9fe")
    box(0.2, 3.2, 3.0, 1.35, "Producteur + nœud de référence", "construit les blocs (txpool)\n"
        "la référence donne la tête attendue", "#f6f8fa")
    box(0.2, 1.65, 3.0, 1.35, "6 pairs honnêtes h0 à h5", "6 sous-réseaux /24 distincts, clés connues\n"
        "connexions de 90 s en moyenne,\nretour après 10 à 30 s", "#e8f5e9")
    box(0.2, 0.1, 3.0, 1.35, "6 nœuds attaquants a0 à a5", "tous dans 127.0.66.0/24, clés inconnues\n"
        "Eclipse : prennent les places, tête figée\nDoS : inondation de tx valides", "#fde2e1")
    box(3.95, 0.85, 2.5, 3.0, "Relais TCP", "« Internet » sur la boucle locale :\nchaque pair a sa propre\n"
        "adresse source 127.x.y.z\n\noctets reçus par IP\n(capture de flux)\n\nlatence + pertes\n(dégradation réseau)",
        "#f6f8fa")
    box(7.0, 1.45, 2.7, 2.4, f"Victime geth {geth}", "4 cœurs dédiés\n7 pairs max, entrants seuls\n"
        "JSON-RPC derrière un proxy\n(journal d'accès)\n/debug/metrics", "#dbeafe")
    box(10.4, 0.1, 2.9, 4.45, "Collecteur (fenêtres de 2 s)", "· admin_peers toutes les 0,5 s :\n"
        "  pairs, /24, clés connues, rotation\n· métriques geth : messages par\n  type, octets, échecs de pairs\n"
        "· relais : part de la 1re IP\n· tête victime vs référence\n· durée engine_newPayload\n"
        "· psutil, sonde RPC, journal proxy\n\nmêmes colonnes que le simulateur\n→ EVA-Guard inchangé", "#dbeafe")
    box(7.0, 0.1, 2.7, 1.05, "Trafic légitime", "240 comptes, clients RPC,\npics de transactions", "#fff4d6")
    arrow(3.2, 2.3, 3.95, 2.3)
    arrow(3.2, 0.8, 3.95, 1.3, color=T.CORAL_DARK)
    arrow(6.45, 2.4, 7.0, 2.4, "P2P eth/68")
    arrow(3.2, 3.9, 7.0, 3.6, "P2P direct (ref, prod)", dy=0.18)
    arrow(6.7, 4.75, 8.35, 3.85)
    arrow(9.7, 2.6, 10.4, 2.6)
    arrow(8.35, 1.15, 8.35, 1.45)
    arrow(6.45, 3.4, 10.4, 4.3, "flux par IP", rad=-0.25, dy=0.55)
    ax.text(6.75, 6.05, "Laboratoire P2P réel : 15 nœuds geth sur une chaîne privée en preuve d'enjeu "
            "(tout sur 127.0.0.1, rien ne sort de la machine)", ha="center", fontsize=11.2, weight="semibold",
            color=INK, fontfamily=T.HEAD)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_by_type(episodes: pd.DataFrame, path: Path):
    att = episodes[(episodes["kind"] == "attack") & episodes["method"].isin(MAIN)].copy()
    att["grp"] = list(zip(att["scenario"], att["variant"]))
    g = att.groupby(["grp", "method"])["detected"].mean().unstack("method")
    g = g.loc[[v for v in VAR if v in g.index], [m for m in MAIN if m in g.columns]]
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = np.arange(len(g.index))
    for i, m in enumerate(g.columns):
        ax.bar(x + (i - 1) * 0.26, g[m], 0.26, color=COL[m], label=m, edgecolor="white", linewidth=0.8)
    ax.set_xticks(x, [VAR[v] for v in g.index], fontsize=8.5)
    ax.set_ylim(0, 1.1)
    ax.set_ylabel("taux de détection")
    ax.set_title("Laboratoire P2P réel : détection par type d'attaque", fontsize=10.5, fontfamily=T.HEAD)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


FEATS = {"eclipse": [("peer_count", "pairs"), ("obs_known_peer_share", "part de pairs connus"),
                     ("obs_unique_subnet_ratio", "diversité des /24"), ("obs_head_lag_blocks", "retard (blocs)")],
         "p2p_dos": [("tx_announce_rate", "annonces tx /s"), ("obs_top_src_ip_share", "part de la 1re IP"),
                     ("obs_geth_cpu_pct", "CPU geth (%)"), ("obs_block_import_ms", "import d'un bloc (ms)")],
         "node_restart": [("peer_count", "pairs"), ("obs_known_peer_share", "part de pairs connus"),
                          ("obs_head_lag_blocks", "retard (blocs)"), ("obs_probe_fail_rate", "échecs sonde RPC")]}


def fig_episode(ep, scores, res, path: Path, title: str, feats):
    t = ep["t"].values * C.WINDOW_SECONDS
    es, ee = int(ep["event_start"].iloc[0]), int(ep["event_end"].iloc[0])
    fig, axes = plt.subplots(len(feats) + 1, 1, figsize=(10, 7.2), sharex=True)
    for ax, (f, lbl) in zip(axes, feats):
        ax.plot(t, ep[f].values, color=T.GRAPHITE, lw=1.2, marker=".", ms=2.5)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "p2p" / "p2p_dataset.csv"))
    ap.add_argument("--out", default=str(ROOT / "results" / "p2p"))
    a = ap.parse_args()
    data = Path(a.data)
    meta_run = json.loads(data.with_suffix(".json").read_text(encoding="utf-8"))
    C.WINDOW_SECONDS = meta_run["window_seconds"]           # 2 s windows in the lab
    C.EPISODE_WINDOWS = meta_run["episode_windows"]
    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "reports").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    df = LE.load(data)
    # lab-only deep observables (C.LAB_OBSERVABLES) under their evidence names:
    # bytes counted by the per-peer relays (our capture point on :30303) and the
    # victim's txpool.status pending count. Neither is an ML feature.
    df["obs_capture_bytes_in"] = df["bytes_in_total"]
    df["obs_txpool_pending"] = df["pool_pending"]
    episodes, ev, keep = run(df)
    elapsed = time.time() - t0
    summ, per_sc, per_var = summary_tables(episodes)
    stats = p2p_stats(df)
    episodes.to_csv(out / "episodes.csv", index=False)
    ev.to_csv(out / "evidence.csv", index=False)
    summ.to_csv(out / "summary.csv", index=False)
    per_sc.to_csv(out / "per_scenario.csv")
    per_var.to_csv(out / "per_variant.csv")
    stats.to_csv(out / "p2p_stats.csv")
    ver = " ".join(meta_run["geth_version"]).replace("Geth", "").strip()
    meta = {"n_episodes": int(df["episode_id"].nunique()), "geth": ver.split()[-1] if ver else "?"}
    ov = overfit_check(df, episodes)
    ov.to_csv(out / "overfit.csv", index=False)
    (out / "summary.md").write_text(md(summ, per_sc, per_var, stats, ev, meta, elapsed)
                                    + "\n".join(overfit_md(ov)) + "\n", encoding="utf-8")
    fig_by_type(episodes, out / "figures" / "p2p_detection_by_type.png")
    fig_setup(out / "figures" / "p2p_setup.png", meta["geth"])
    examples = [("p2p_eclipse_restart", [dict(scenario="eclipse", variant="restart", intensity="high", detected=True),
                                         dict(scenario="eclipse", variant="restart", detected=True),
                                         dict(scenario="eclipse", variant="restart")],
                 "Eclipse réelle au redémarrage de la victime", "eclipse"),
                ("p2p_eclipse_squat", [dict(scenario="eclipse", variant="squat", intensity="high"),
                                       dict(scenario="eclipse", variant="squat")],
                 "Eclipse réelle par occupation des places", "eclipse"),
                ("p2p_dos", [dict(scenario="p2p_dos", intensity="high", detected=True),
                             dict(scenario="p2p_dos", detected=True), dict(scenario="p2p_dos")],
                 "DoS P2P réel (inondation de transactions)", "p2p_dos"),
                ("p2p_restart", [dict(scenario="node_restart")], "Redémarrage de la victime (bénin, jamais vu)",
                 "node_restart")]
    for name, conds, title, fk in examples:
        eid, cond = next(((LE.pick(episodes, **c), c) for c in conds if LE.pick(episodes, **c) is not None),
                         (None, None))
        if eid is None:
            continue
        ep, sc, res, det, calib = keep[eid]
        if ep["intensity"].iloc[0]:
            title += f" ({INT[ep['intensity'].iloc[0]]})"
        fig_episode(ep.reset_index(drop=True), sc, res, out / "figures" / f"{name}.png", title, FEATS[fk])
        orch = Orchestrator(det, calib, E.BASE.variant(llm_backend="offline", profile=PROFILE))
        full = orch.analyze_episode(ep, report=True)
        if full:
            hdr = (f"<!-- épisode réel n°{eid} du laboratoire P2P ({cond.get('scenario')}"
                   f"{' / ' + ep['variant'].iloc[0] if ep['variant'].iloc[0] else ''}"
                   f"{' / ' + ep['intensity'].iloc[0] if ep['intensity'].iloc[0] else ''}) -->\n\n")
            best = next((r for r in full if r["verdict"] == "attack"), full[0])
            text = best["report"].replace("données issues du jumeau numérique simulé",
                                          "données réelles du laboratoire P2P : 15 nœuds geth locaux")
            (out / "reports" / f"{name}.md").write_text(hdr + text, encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
