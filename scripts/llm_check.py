"""Real-LLM check: run B1, B2 and EVA-Guard on a stratified subset of test episodes,
once with the offline reasoner and once with a real LLM backend, on the SAME episodes.

    py -3.12 -X utf8 scripts/llm_check.py --llm ollama --limit 3
    py -3.12 -X utf8 scripts/llm_check.py --llm anthropic --limit 3   # needs ANTHROPIC_API_KEY

Every LLM call is logged: backend actually used (a failed call falls back to offline and is
counted as a fallback), latency, top hypothesis of the real LLM and of the offline reasoner on
the identical context. Outputs in results/llm_<backend>/:
    check_episodes.csv   one row per (backend, method, episode)
    check_calls.csv      one row per LLM call
    check.md             tables used in the report (section 9.7)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from evaguard import config as C
from evaguard import evaluation as E
from evaguard.agents import Orchestrator
from evaguard.llm import LLMClient, offline_interpret

METHODS = E.MAIN_METHODS  # B1 (no LLM, reference), B2, EVA-Guard


class LoggingClient(LLMClient):
    """LLMClient that records every call and what the offline reasoner says on the same context."""

    def __init__(self, backend: str):
        super().__init__(backend)
        self.calls: list[dict] = []
        self.where: dict = {}

    def interpret(self, context: dict) -> dict:
        t0 = time.perf_counter()
        out = super().interpret(context)
        dt = time.perf_counter() - t0
        ref = offline_interpret(context) if context["docs"] else {"hypotheses": []}
        top = out["hypotheses"][0]["id"] if out["hypotheses"] else None
        ref_top = ref["hypotheses"][0]["id"] if ref["hypotheses"] else None
        sc = self.where.get("scenario")
        ids = [d.id for d in context["docs"]]
        self.calls.append({
            **self.where, "backend_used": out["backend"],
            "fallback": out["backend"] != self.backend, "latency_s": dt,
            "h1": top, "h1_offline": ref_top, "agree_offline": top == ref_top,
            "true_doc_retrieved": sc in ids, "h1_ok": top == sc, "h1_offline_ok": ref_top == sc,
        })
        return out


def subset(test: pd.DataFrame, limit: int):
    by_sc: dict[str, list] = {}
    for eid, ep in test.groupby("episode_id", sort=True):
        by_sc.setdefault(ep["scenario"].iloc[0], []).append((eid, ep))
    return [x for v in by_sc.values() for x in v[:limit]]


def run(backend: str, seed: int, protocol: str, limit: int):
    _, test, det, calib, scores = E.prepare(seed, protocol)
    episodes = subset(test, limit)
    client = LoggingClient(backend)
    rows = []
    for m in METHODS:
        s = E.METHODS[m]
        orch = None if s is None else Orchestrator(det, calib, s.variant(llm_backend=backend), llm=client)
        t_m = time.perf_counter()
        for i, (eid, ep) in enumerate(episodes):
            client.where = {"method": m, "episode_id": int(eid), "scenario": ep["scenario"].iloc[0]}
            ep_scores = scores.loc[ep.index]
            res = (E.b1_incidents(ep_scores.reset_index(drop=True), E.B1_FLAGS[m]) if s is None
                   else orch.analyze_episode(ep, ep_scores))
            rec = E.episode_record(ep, res)
            rec.update(method=m, seed=seed, protocol=protocol, backend=backend)
            rows.append(rec)
            if s is not None and backend != "offline":
                print(f"  [{backend}] {m[:12]:12s} {i + 1:3d}/{len(episodes)} "
                      f"calls={len(client.calls)} ({time.perf_counter() - t_m:.0f} s)", flush=True)
    return pd.DataFrame(rows), pd.DataFrame(client.calls)


def fmt(x, nd=3, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"{100 * x:.1f} %".replace(".", ",") if pct else f"{x:.{nd}f}".replace(".", ",")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--llm", default="ollama", choices=["ollama", "anthropic"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--protocol", default="open", choices=["open", "closed"])
    ap.add_argument("--limit", type=int, default=3, help="episodes per scenario")
    a = ap.parse_args()

    out = C.RESULTS_DIR / f"llm_{a.llm}"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    ep_off, calls_off = run("offline", a.seed, a.protocol, a.limit)
    ep_llm, calls_llm = run(a.llm, a.seed, a.protocol, a.limit)
    elapsed = time.time() - t0
    episodes = pd.concat([ep_off, ep_llm], ignore_index=True)
    episodes.to_csv(out / "check_episodes.csv", index=False)
    calls_llm.to_csv(out / "check_calls.csv", index=False)

    model = C.OLLAMA_MODEL if a.llm == "ollama" else C.ANTHROPIC_MODEL
    n_ep = ep_off["episode_id"].nunique()
    n_att = int((ep_off.drop_duplicates("episode_id")["kind"] == "attack").sum())
    L = [f"# Vérification avec un vrai LLM — `{a.llm}` (`{model}`)", "",
         f"Graine {a.seed}, protocole {a.protocol}, {a.limit} épisodes de test par scénario : "
         f"{n_ep} épisodes ({n_att} attaques, {n_ep - n_att} négatifs). "
         f"Mêmes épisodes pour les deux backends. Durée totale : {elapsed:.0f} s.", "",
         "## Détection (sous-ensemble)", "",
         "| Backend | Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai alerte (s) "
         "| Appels LLM / épisode | H1 correcte |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for be, ep in (("offline", ep_off), (a.llm, ep_llm)):
        for m in METHODS:
            k = E.metrics(ep[ep["method"] == m])
            L.append(f"| {be} | {m} | {fmt(k['precision'])} | {fmt(k['recall'])} | {fmt(k['f1'])} | "
                     f"{fmt(k['fpr'], pct=True)} | {fmt(k['fpr_unseen'], pct=True)} | "
                     f"{fmt(k['conf_delay_s'], 1)} | {fmt(k['llm_calls_per_ep'], 2)} | "
                     f"{fmt(k['h1_acc'], pct=True) if m != 'B1 : ML seul' else '—'} |")

    c = calls_llm
    L += ["", "## Appels au LLM", ""]
    if len(c):
        real = c[~c["fallback"]]
        on_doc = real[real["true_doc_retrieved"]]
        L += ["| Mesure | Valeur |", "|---|---|",
              f"| Appels | {len(c)} |",
              f"| Replis sur le raisonneur hors ligne (erreur, JSON invalide) | {int(c['fallback'].sum())} |",
              f"| Latence médiane / 90e centile (s) | {fmt(real['latency_s'].median(), 1)} / "
              f"{fmt(real['latency_s'].quantile(0.9), 1)} |",
              f"| H1 identique au raisonneur hors ligne | {fmt(real['agree_offline'].mean(), pct=True)} |",
              f"| H1 correcte, quand la bonne fiche est récupérée — LLM | {fmt(on_doc['h1_ok'].mean(), pct=True)} "
              f"(n = {len(on_doc)}) |",
              f"| H1 correcte, quand la bonne fiche est récupérée — hors ligne | "
              f"{fmt(on_doc['h1_offline_ok'].mean(), pct=True)} (n = {len(on_doc)}) |"]
        per_sc = (real.groupby("scenario")
                  .agg(appels=("h1", "size"), llm_ok=("h1_ok", "mean"), off_ok=("h1_offline_ok", "mean"),
                       accord=("agree_offline", "mean")).reset_index())
        L += ["", "### H1 par scénario (appels réussis)", "",
              "| Scénario | Appels | H1 correcte (LLM) | H1 correcte (hors ligne) | Accord |", "|---|---|---|---|---|"]
        for _, r in per_sc.iterrows():
            L.append(f"| {r['scenario']} | {r['appels']} | {fmt(r['llm_ok'], pct=True)} | "
                     f"{fmt(r['off_ok'], pct=True)} | {fmt(r['accord'], pct=True)} |")
    else:
        L.append("Aucun appel (aucun incident ouvert).")
    (out / "check.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"[llm_check] done in {elapsed:.0f} s -> {out}")


if __name__ == "__main__":
    main()
