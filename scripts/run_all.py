"""Run the whole EVA-Guard experiment and write every artefact.

    python -X utf8 scripts/run_all.py                 # 5 seeds x 2 protocols x all methods (~2 min)
    python -X utf8 scripts/run_all.py --quick         # 1 seed, open protocol only (smoke test)
    python -X utf8 scripts/run_all.py --llm ollama --limit 3 --methods main
                                                      # real LLM on a small stratified subset

Outputs (offline backend -> results/, other backends -> results/llm_<backend>/,
--quick -> a quick/ sub-folder of those):
    episodes.csv          one row per (method, seed, protocol, test episode)
    metrics_by_seed.csv   metrics per seed
    summary.csv           mean and std over seeds
    per_scenario.csv      alert / detection rate per scenario
    summary.md            the tables used in the report
    figures/*.png         figures used in the report and the slides
    reports/*.md          example incident reports (one per scenario)
plus data/dataset_seed42.(parquet|csv), models/detector_<protocol>.joblib and
models/calibration_<protocol>.json, used by the dashboard.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402

from evaguard import config as C  # noqa: E402
from evaguard import evaluation as E  # noqa: E402
from evaguard import figures as F  # noqa: E402
from evaguard.agents import NAMES_FR, Orchestrator  # noqa: E402
from evaguard.detection import Detector  # noqa: E402
from evaguard.simulator import generate_dataset  # noqa: E402
from evaguard.tools import calibrate  # noqa: E402

SHOW = [("precision", "Précision", 3), ("recall", "Rappel", 3), ("f1", "F1", 3), ("fpr", "Taux FP", 3),
        ("fpr_unseen", "FP bénins inconnus", 3), ("alert_precision", "Précision des alertes", 3),
        ("typed_acc", "Type correct", 3), ("det_delay_s", "Délai détection (s)", 1),
        ("conf_delay_s", "Délai alerte (s)", 1), ("llm_calls_per_ep", "Appels LLM / épisode", 2)]


def job(seed, protocol, methods, llm, limit):
    t0 = time.time()
    ep = E.run_protocol(seed, protocol, methods, llm_backend=llm, limit=limit)
    return ep, time.time() - t0


def cell(row, key, nd):
    m, s = row[f"{key}_mean"], row[f"{key}_std"]
    if pd.isna(m):
        return "—"
    return f"{m:.{nd}f}" if pd.isna(s) else f"{m:.{nd}f} ± {s:.{nd}f}"


def md_table(agg, protocol, methods, cols=SHOW):
    sub = agg[agg["protocol"] == protocol].set_index("method")
    lines = ["| Méthode | " + " | ".join(c[1] for c in cols) + " |",
             "|---|" + "---|" * len(cols)]
    for m in methods:
        if m in sub.index:
            name = f"**{m}**" if m == "EVA-Guard (proposition)" else m
            lines.append(f"| {name} | " + " | ".join(cell(sub.loc[m], k, nd) for k, _, nd in cols) + " |")
    return "\n".join(lines)


def scenario_table(per_sc, protocol, methods):
    order = [s for s in C.ATTACKS + C.BENIGN + ["normal"] if s in per_sc.columns]
    sub = per_sc[per_sc["protocol"] == protocol].set_index("method")
    lines = ["| Méthode | " + " | ".join(F.SCEN_FR[s] for s in order) + " |", "|---|" + "---|" * len(order)]
    for m in methods:
        if m in sub.index:
            lines.append(f"| {m} | " + " | ".join(f"{sub.loc[m, s]:.0%}" for s in order) + " |")
    return "\n".join(lines)


def write_summary(out, agg, per_sc, methods, seeds, llm, elapsed):
    proto_fr = {"open": "ouvert (bénins inconnus exclus de l'entraînement ML)",
                "closed": "fermé (tous les scénarios vus à l'entraînement)"}
    main = [m for m in ["B1 : ML seul", "B1b : ML seul (RF + IF)", "B2 : ML + LLM/RAG",
                         "B2b : ML (RF) + LLM/RAG", "EVA-Guard (proposition)"] if m in methods]
    abl = [m for m in methods if m not in main or m == "EVA-Guard (proposition)"]
    L = ["# Résultats EVA-Guard", "",
         f"Graines : {', '.join(map(str, seeds))} — backend LLM : `{llm}` — durée : {elapsed:.0f} s.",
         "Unité d'évaluation : l'épisode de test (15 min). Moyenne ± écart-type sur les graines.",
         "Données : jumeau numérique simulé d'un nœud geth (voir rapport, section Limites).", ""]
    for p in sorted(agg["protocol"].unique(), key=lambda x: C.PROTOCOLS.index(x)):
        L += [f"## Protocole {proto_fr[p]}", "", "### Comparaison principale", "", md_table(agg, p, main), ""]
        if len(abl) > 1:
            L += ["### Ablation", "", md_table(agg, p, abl), ""]
        L += ["### Taux d'alerte par scénario", "",
              "Attaques : taux de détection (plus haut = mieux). Bénins / normal : taux de fausses alertes "
              "(plus bas = mieux).", "", scenario_table(per_sc, p, main), ""]
        rag = agg[(agg["protocol"] == p) & agg["method"].isin(["EVA-Guard (proposition)", "sans RAG"])]
        if len(rag):
            L += ["### Qualité de l'interprétation", "", "| Méthode | Bon document dans le top-4 RAG | H1 correcte |",
                  "|---|---|---|"]
            for _, r in rag.iterrows():
                L.append(f"| {r['method']} | {cell(r, 'retrieval_hit', 3)} | {cell(r, 'h1_acc', 3)} |")
            L.append("")
    (out / "summary.md").write_text("\n".join(L), encoding="utf-8")


def save_artifacts(seed=C.SEED, report_dir=None, fig_dir=None):
    """Dataset, trained models, calibration and example reports for the dashboard."""
    for d in (C.DATA_DIR, C.MODELS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    df = generate_dataset(seed)
    df.to_parquet(C.DATA_DIR / f"dataset_seed{seed}.parquet", index=False)
    df.to_csv(C.DATA_DIR / f"dataset_seed{seed}.csv", index=False)
    models = {}
    for p in C.PROTOCOLS:
        train, _ = E.split_data(df, p)
        det = Detector().fit(train)
        calib = calibrate(train)
        det.save(C.MODELS_DIR / f"detector_{p}.joblib")
        (C.MODELS_DIR / f"calibration_{p}.json").write_text(json.dumps(calib, indent=1), encoding="utf-8")
        models[p] = (det, calib)
    if report_dir is None:
        return df
    # one example report per scenario (open protocol, medium intensity when possible)
    det, calib = models["open"]
    orch = Orchestrator(det, calib, E.BASE)
    test = df[df["split"] == "test"]
    report_dir.mkdir(parents=True, exist_ok=True)
    index = ["# Exemples de rapports d'incident (protocole ouvert, graine 42)", ""]
    for sc in C.ATTACKS + C.BENIGN + ["normal"]:
        eps = test[test["scenario"] == sc]
        ids = list(eps[eps["intensity"].isin(["medium", ""]) | eps["intensity"].isna()]["episode_id"].unique()) \
            + list(eps["episode_id"].unique())
        chosen = None
        for eid in ids:
            ep = test[test["episode_id"] == eid]
            res = orch.analyze_episode(ep, report=True)
            if res:
                chosen = (eid, ep, res)
                break
        if chosen is None:
            index.append(f"- {NAMES_FR[sc]} : aucun incident ouvert sur les épisodes de test (pas de rapport).")
            continue
        eid, ep, res = chosen
        path = report_dir / f"{sc}_episode{eid}.md"
        head = (f"> Scénario réel (vérité terrain) : **{NAMES_FR[sc]}** — intensité "
                f"{ep['intensity'].iloc[0] or '—'} — variante {ep['variant'].iloc[0] or '—'}\n\n")
        path.write_text(head + "\n\n---\n\n".join(r["report"] for r in res), encoding="utf-8")
        verdicts = ", ".join(f"{NAMES_FR[r['attack_type']]} (alerte)" if r["verdict"] == "attack" else "rejeté"
                             for r in res)
        index.append(f"- [{NAMES_FR[sc]}]({path.name}) — épisode {eid} : {len(res)} incident(s) → {verdicts}")
        if fig_dir is not None and sc in ("eclipse", "node_restart"):
            scores = det.score(ep).reset_index(drop=True)
            first = next((r for r in res if r["verdict"] == "attack"), res[0])
            F.example_episode(ep.reset_index(drop=True), scores, first, fig_dir / f"example_{sc}.png",
                              f"Épisode {eid} — {NAMES_FR[sc]} (vérité terrain)")
    (report_dir / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    return df


def draw_figures(fig_dir, episodes, agg, per_sc, protocols, n_seeds, methods):
    agg.attrs["n_seeds"] = n_seeds
    F.architecture(fig_dir / "architecture.png")
    F.main_results(agg, fig_dir / "main_results.png")
    if len(methods) > 4:
        for p in protocols:
            F.ablation(agg, fig_dir / f"ablation_{p}.png", protocol=p)
    for p in protocols:
        F.scenario_rates(per_sc, fig_dir / f"scenario_rates_{p}.png", protocol=p)
    F.delays(episodes, fig_dir / "delays.png", protocol=protocols[0])
    F.intensity_recall(episodes, fig_dir / "intensity_recall.png", protocol=protocols[0])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, nargs="+", default=C.SEEDS)
    ap.add_argument("--protocols", nargs="+", default=C.PROTOCOLS, choices=C.PROTOCOLS)
    ap.add_argument("--methods", default="all", help="all | main | comma-separated method names")
    ap.add_argument("--llm", default="offline", choices=["offline", "ollama", "anthropic"])
    ap.add_argument("--limit", type=int, default=None, help="episodes per scenario (subset for real LLMs)")
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--quick", action="store_true", help="seed 42, open protocol only")
    ap.add_argument("--figures-only", action="store_true",
                    help="redraw the figures from the saved episodes.csv (no new evaluation)")
    a = ap.parse_args()
    if a.quick:
        a.seeds, a.protocols = [C.SEED], ["open"]
    methods = list(E.METHODS) if a.methods == "all" else (
        E.MAIN_METHODS if a.methods == "main" else [m.strip() for m in a.methods.split(",")])
    unknown = [m for m in methods if m not in E.METHODS]
    if unknown:
        ap.error(f"unknown method(s): {unknown}; choose among {list(E.METHODS)}")
    out = C.RESULTS_DIR if a.llm == "offline" else C.RESULTS_DIR / f"llm_{a.llm}"
    if a.quick:
        out = out / "quick"  # never overwrite the full 5-seed results used by the report
    fig_dir = out / "figures"
    for d in (out, fig_dir):
        d.mkdir(parents=True, exist_ok=True)

    if a.figures_only:
        episodes = pd.read_csv(out / "episodes.csv")
        info = json.loads((out / "run_info.json").read_text(encoding="utf-8"))
        _, agg = E.summarize(episodes)
        draw_figures(fig_dir, episodes, agg, E.per_scenario(episodes), info["protocols"],
                     len(info["seeds"]), info["methods"])
        print(f"[run_all] figures redrawn -> {fig_dir}")
        return

    tasks = [(s, p) for s in a.seeds for p in a.protocols]
    # real LLM backends are rate-limited / single-GPU: run them sequentially
    n_jobs = 1 if a.llm != "offline" else (a.jobs or max(1, min(len(tasks), (os.cpu_count() or 2) - 2)))
    print(f"[run_all] {len(tasks)} run(s) x {len(methods)} method(s), backend={a.llm}, jobs={n_jobs}")
    t0 = time.time()
    done = Parallel(n_jobs=n_jobs, verbose=0)(delayed(job)(s, p, methods, a.llm, a.limit) for s, p in tasks)
    for (s, p), (_, dt) in zip(tasks, done):
        print(f"  seed {s} / {p}: {dt:.0f} s")
    episodes = pd.concat([d[0] for d in done], ignore_index=True)
    elapsed = time.time() - t0

    per_seed, agg = E.summarize(episodes)
    per_sc = E.per_scenario(episodes)
    episodes.to_csv(out / "episodes.csv", index=False)
    per_seed.to_csv(out / "metrics_by_seed.csv", index=False)
    agg.to_csv(out / "summary.csv", index=False)
    per_sc.to_csv(out / "per_scenario.csv", index=False)
    write_summary(out, agg, per_sc, methods, a.seeds, a.llm, elapsed)
    (out / "run_info.json").write_text(json.dumps({
        "seeds": a.seeds, "protocols": a.protocols, "methods": methods, "llm": a.llm, "limit": a.limit,
        "elapsed_s": round(elapsed, 1), "date": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")

    draw_figures(fig_dir, episodes, agg, per_sc, a.protocols, len(a.seeds), methods)

    if a.llm == "offline":
        save_artifacts(C.SEED, report_dir=out / "reports", fig_dir=fig_dir)

    # console summary
    show = agg[agg["method"].isin(E.MAIN_METHODS)]
    cols = ["protocol", "method", "precision_mean", "recall_mean", "f1_mean", "fpr_mean", "conf_delay_s_mean"]
    with pd.option_context("display.width", 160, "display.max_columns", 20):
        print(show[cols].round(3).to_string(index=False))
    print(f"[run_all] done in {time.time() - t0:.0f} s -> {out}")


if __name__ == "__main__":
    main()
