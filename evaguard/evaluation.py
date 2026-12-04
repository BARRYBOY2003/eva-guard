"""Evaluation of the baselines, the proposal and the ablations.

Unit of evaluation = one test episode (15 minutes of node activity).

* attack episode  -> TP if at least one alert falls in [event_start, event_end + cooldown]
                     (the episode is "detected"), FN otherwise
* benign / normal -> FP if at least one alert is raised, TN otherwise

Precision, recall, F1 and FPR are computed on these episode counts. We also report
the alert-level precision (share of all alerts that are correct), the typed
accuracy (right attack name), detection and confirmation delays, the number of LLM
calls (cost) and, for RAG methods, the retrieval hit rate and H1 accuracy.

Protocols
* open   : the ML model never sees the "unseen" benign scenarios during training
           (node_restart, network_degradation, indexer_backfill) -> realistic
* closed : the ML model is trained on every scenario -> optimistic upper bound
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from .agents import Orchestrator, PipelineSettings
from .detection import Detector, segment_incidents
from .simulator import generate_dataset
from .tools import calibrate

BASE = PipelineSettings(name="EVA-Guard (proposition)")

# name -> settings ; the B1 baselines have no agents (value None, see B1_FLAGS)
B1_FLAGS = {"B1 : ML seul": "rf_alert",               # supervised RF classifier (k-of-n)
            "B1b : ML seul (RF + IF)": "anomalous"}   # RF or IsolationForest anomaly
METHODS: dict[str, PipelineSettings | None] = {
    "B1 : ML seul": None,
    "B1b : ML seul (RF + IF)": None,
    "B2 : ML + LLM/RAG": BASE.variant(name="B2 : ML + LLM/RAG", mode="b2"),
    "B2b : ML (RF) + LLM/RAG": BASE.variant(name="B2b : ML (RF) + LLM/RAG", mode="b2",
                                            detection_flag="rf_alert"),
    "EVA-Guard (proposition)": BASE,
    "sans RAG": BASE.variant(name="sans RAG", use_rag=False),
    "sans corrélation": BASE.variant(name="sans corrélation", use_corr=False),
    "sans confirmation": BASE.variant(name="sans confirmation", use_confirm=False),
    "sans contre-preuves": BASE.variant(name="sans contre-preuves", use_counter=False),
    "k = 2 preuves": BASE.variant(name="k = 2 preuves", k_min=2),
    "k = 4 preuves": BASE.variant(name="k = 4 preuves", k_min=4),
    "1 source suffit": BASE.variant(name="1 source suffit", min_sources=1),
    "sans nouvelle tentative": BASE.variant(name="sans nouvelle tentative", retries=0),
    "H1 seulement": BASE.variant(name="H1 seulement", max_hypotheses=1),
    "détection RF seule (sans IF)": BASE.variant(name="détection RF seule (sans IF)", detection_flag="rf_alert"),
}
MAIN_METHODS = ["B1 : ML seul", "B2 : ML + LLM/RAG", "EVA-Guard (proposition)"]


def split_data(df: pd.DataFrame, protocol: str):
    train = df[df["split"] == "train"]
    if protocol == "open":
        train = train[~train["scenario"].isin(C.UNSEEN_BENIGN)]
    test = df[df["split"] == "test"]
    return train, test


def b1_incidents(ep_scores: pd.DataFrame, flag: str = "rf_alert") -> list[dict]:
    """Baseline 1: every ML incident is an alert, typed by the RandomForest."""
    out = []
    for inc in segment_incidents(None, ep_scores[flag].values.astype(int)):
        o = inc["open_t"]
        out.append({**inc, "verdict": "attack", "attack_type": ep_scores["rf_type"].iloc[o], "alert_t": o,
                    "attempts": 0, "retrieved_first": [], "h1_first": None})
    return out


def episode_record(ep: pd.DataFrame, results: list[dict]) -> dict:
    sc = ep["scenario"].iloc[0]
    es, ee = int(ep["event_start"].iloc[0]), int(ep["event_end"].iloc[0])
    alerts = [r for r in results if r["verdict"] == "attack"]
    is_attack = sc in C.ATTACKS
    hi = ee + C.DETECTION["cooldown"]
    in_win = [r for r in alerts if is_attack and es <= r["alert_t"] <= hi]
    first = min(in_win, key=lambda r: r["alert_t"]) if in_win else None
    # first incident that overlaps the event (for retrieval / H1 accuracy)
    overlap = [r for r in results if es >= 0 and r["open_t"] <= hi and r["close_t"] >= es]
    first_inc = min(overlap, key=lambda r: r["open_t"]) if overlap else None
    return {
        "episode_id": int(ep["episode_id"].iloc[0]), "scenario": sc, "kind": ep["kind"].iloc[0],
        "intensity": ep["intensity"].iloc[0], "variant": ep["variant"].iloc[0],
        "unseen": sc in C.UNSEEN_BENIGN, "event_start": es, "event_end": ee,
        "n_incidents": len(results), "n_alerts": len(alerts), "n_true_alerts": len(in_win),
        "llm_calls": int(sum(r.get("attempts", 0) for r in results)),
        "alerted": bool(alerts), "detected": first is not None,
        "pred_type": first["attack_type"] if first else (alerts[0]["attack_type"] if alerts else None),
        "type_ok": bool(first is not None and first["attack_type"] == sc),
        "det_delay_s": (first["open_t"] - es) * C.WINDOW_SECONDS if first else np.nan,
        "conf_delay_s": (first["alert_t"] - es) * C.WINDOW_SECONDS if first else np.nan,
        "incident_seen": first_inc is not None,
        "retrieval_hit": (sc in first_inc["retrieved_first"]) if first_inc and first_inc["retrieved_first"] else np.nan,
        "h1_ok": (first_inc["h1_first"] == sc) if first_inc and first_inc["h1_first"] else np.nan,
    }


def prepare(seed: int, protocol: str):
    """Dataset, trained detector, evidence calibration and test-window scores."""
    df = generate_dataset(seed)
    train, test = split_data(df, protocol)
    det = Detector().fit(train)
    calib = calibrate(train)
    scores = det.score(test)
    return df, test, det, calib, scores


def run_protocol(seed: int, protocol: str, methods=None, llm_backend: str = "offline",
                 limit: int | None = None):
    methods = methods or list(METHODS)
    df, test, det, calib, scores = prepare(seed, protocol)
    episodes = list(test.groupby("episode_id", sort=True))
    if limit:  # small stratified subset (used with a real LLM, which is slow)
        by_sc: dict[str, list] = {}
        for eid, ep in episodes:
            by_sc.setdefault(ep["scenario"].iloc[0], []).append((eid, ep))
        episodes = [x for v in by_sc.values() for x in v[:limit]]
    rows = []
    for m in methods:
        s = METHODS[m]
        orch = None if s is None else Orchestrator(det, calib, s.variant(llm_backend=llm_backend))
        for eid, ep in episodes:
            ep_scores = scores.loc[ep.index]
            res = b1_incidents(ep_scores.reset_index(drop=True), B1_FLAGS[m]) if s is None else \
                orch.analyze_episode(ep, ep_scores)
            rec = episode_record(ep, res)
            rec.update(method=m, seed=seed, protocol=protocol)
            rows.append(rec)
    return pd.DataFrame(rows)


def metrics(ep: pd.DataFrame) -> dict:
    att = ep[ep["kind"] == "attack"]
    neg = ep[ep["kind"] != "attack"]
    tp = int(att["detected"].sum())
    fn = len(att) - tp
    fp = int(neg["alerted"].sum())
    tn = len(neg) - fp
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    n_alerts = ep["n_alerts"].sum()
    return {
        "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0,
        "fpr": fp / (fp + tn) if fp + tn else 0.0,
        "fpr_benign": float(neg[neg["kind"] == "benign"]["alerted"].mean()),
        "fpr_unseen": float(neg[neg["unseen"]]["alerted"].mean()) if neg["unseen"].any() else np.nan,
        "fpr_normal": float(neg[neg["kind"] == "normal"]["alerted"].mean()),
        "alert_precision": ep["n_true_alerts"].sum() / n_alerts if n_alerts else 0.0,
        "typed_acc": float(att.loc[att["detected"], "type_ok"].mean()) if tp else 0.0,
        "det_delay_s": float(att["det_delay_s"].mean()),
        "conf_delay_s": float(att["conf_delay_s"].mean()),
        "llm_calls_per_ep": float(ep["llm_calls"].mean()),
        "retrieval_hit": float(ep["retrieval_hit"].astype(float).mean()),
        "h1_acc": float(ep["h1_ok"].astype(float).mean()),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
    }


def summarize(episodes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    per_seed = (episodes.groupby(["protocol", "method", "seed"], sort=False)
                .apply(lambda g: pd.Series(metrics(g))).reset_index())
    keys = ["precision", "recall", "f1", "fpr", "fpr_benign", "fpr_unseen", "fpr_normal",
            "alert_precision", "typed_acc", "det_delay_s", "conf_delay_s", "llm_calls_per_ep",
            "retrieval_hit", "h1_acc"]
    agg = per_seed.groupby(["protocol", "method"], sort=False)[keys].agg(["mean", "std"])
    agg.columns = [f"{a}_{b}" for a, b in agg.columns]
    return per_seed, agg.reset_index()


def per_scenario(episodes: pd.DataFrame) -> pd.DataFrame:
    """Alert rate (attacks: detection rate) per scenario and method."""
    g = episodes.copy()
    g["rate"] = np.where(g["kind"] == "attack", g["detected"], g["alerted"]).astype(float)
    return (g.groupby(["protocol", "method", "scenario"], sort=False)["rate"].mean()
            .unstack("scenario").reset_index())
