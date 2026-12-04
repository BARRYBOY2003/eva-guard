"""EVA-Guard multi-agent pipeline.

    DetectionAgent       ML baseline (RandomForest + IsolationForest) -> incidents
    InterpretationAgent  LLM + RAG -> ranked hypotheses with rationale
    CorrelationAgent     fuses LLM confidence with the ML probability and checks
                         that the anomaly sits on the attack's own layer
    ConfirmationAgent    runs evidence checks (support + counter-evidence) and
                         applies the k-of-n / multi-source rule
    ReportingAgent       French incident report (markdown)
    Orchestrator         schedules the agents for each incident and records a trace

The same code runs Baseline 2 (mode="b2": LLM verdict, no evidence) and every
ablation, through PipelineSettings.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from . import config as C
from .detection import BASE_FEATURES, Detector, segment_incidents
from .llm import LLMClient
from .rag.retriever import Retriever, get_retriever
from .tools import CHECKS, PLANS, PROFILES, SOURCES_FR, run_check

NAMES_FR = {
    "eclipse": "Attaque Eclipse", "p2p_dos": "Déni de service P2P", "rpc_flood": "Inondation RPC",
    "node_restart": "Redémarrage du nœud", "network_degradation": "Dégradation réseau",
    "legit_tx_burst": "Pic légitime de transactions", "indexer_backfill": "Rattrapage d'indexeur",
    "honest_churn": "Churn honnête des pairs", "normal": "Comportement normal",
}


def fmt_t(t: int) -> str:
    s = int(t) * C.WINDOW_SECONDS
    return f"{s // 60:02d}:{s % 60:02d}"


@dataclass
class PipelineSettings:
    name: str = "proposal"
    mode: str = "proposal"            # proposal | b2
    use_rag: bool = True
    use_corr: bool = True
    use_confirm: bool = True
    use_counter: bool = True
    k_min: int = C.CONFIRMATION["k_min"]
    min_sources: int = C.CONFIRMATION["min_sources"]
    max_hypotheses: int = C.CONFIRMATION["max_hypotheses"]
    retries: int = C.CONFIRMATION["retries"]
    retry_gap: int = C.CONFIRMATION["retry_gap"]
    detection_flag: str = "anomalous"  # anomalous (RF or IF) | rf_alert (RF only)
    llm_backend: str = C.LLM_BACKEND
    profile: str | None = None         # evidence profile (tools.PROFILES), e.g. "lab_p2p"

    def variant(self, **kw) -> "PipelineSettings":
        return replace(self, **kw)


# ---------------------------------------------------------------------------
class DetectionAgent:
    name = "Détection"

    def __init__(self, detector: Detector, flag: str = "anomalous"):
        self.detector = detector
        self.flag = flag

    def score(self, df: pd.DataFrame) -> pd.DataFrame:
        return self.detector.score(df)

    def incidents(self, ep_scores: pd.DataFrame) -> list[dict]:
        return segment_incidents(None, ep_scores[self.flag].values.astype(int))


# ---------------------------------------------------------------------------
class InterpretationAgent:
    name = "Interprétation (LLM+RAG)"

    def __init__(self, retriever: Retriever, llm: LLMClient, s: PipelineSettings):
        self.retriever, self.llm, self.s = retriever, llm, s

    @staticmethod
    def aggregate_z(z_df: pd.DataFrame, t0: int, t1: int) -> dict:
        """Per feature, the signed z with the largest magnitude over windows t0..t1."""
        block = z_df.iloc[max(t0, 0): t1 + 1].values
        idx = np.abs(block).argmax(axis=0)
        vals = block[idx, np.arange(block.shape[1])]
        return {f: float(v) for f, v in zip(z_df.columns, vals)}

    @staticmethod
    def build_query(zsig: dict) -> str:
        strong = sorted(((f, z) for f, z in zsig.items() if abs(z) > 2.5), key=lambda x: -abs(x[1]))
        if not strong:
            strong = sorted(zsig.items(), key=lambda x: -abs(x[1]))[:3]
        words = []
        for f, z in strong[:8]:
            words += [f, f"{f}__{'hausse' if z > 0 else 'baisse'}", "hausse" if z > 0 else "baisse"]
        return " ".join(words)

    def run(self, z_df, scores, inc, ta) -> dict:
        t0 = max(inc["open_t"] - 1, ta - 5) if self.s.use_corr else ta
        zsig = self.aggregate_z(z_df, t0, ta)
        p_attack = float(scores["p_attack"].iloc[ta])
        if self.s.use_rag:
            query = self.build_query(zsig)
            hits = self.retriever.search(query)
            ctx = {"zsig": zsig, "docs": [d for d, _ in hits], "open_t": inc["open_t"], "t": ta,
                   "p_attack": p_attack}
            out = self.llm.interpret(ctx)
            out["retrieved"] = [(d.id, round(s, 3)) for d, s in hits]
            out["query"] = query
        else:  # no knowledge base: hypotheses can only come from the ML classifier
            p = scores.iloc[t0: ta + 1]
            hyps = [{"id": a, "type": "attack", "confidence": float(p[f"p_{a}"].mean()) if f"p_{a}" in p else 0.0,
                     "rationale": "Probabilité du classifieur RF (sans base de connaissances)."}
                    for a in C.ATTACKS]
            hyps.append({"id": "normal", "type": "benign", "confidence": float(p["p_normal"].mean()),
                         "rationale": "Probabilité « normal » du classifieur RF."})
            hyps.sort(key=lambda h: -h["confidence"])
            out = {"hypotheses": hyps, "summary": "Hypothèses issues du classifieur RF (sans RAG).",
                   "backend": "aucun (sans RAG)", "retrieved": [], "query": ""}
        out["zsig"] = zsig
        out["t"] = ta
        return out


# ---------------------------------------------------------------------------
class CorrelationAgent:
    name = "Corrélation"

    def __init__(self, s: PipelineSettings):
        self.s = s

    @staticmethod
    def anomalous_layers(zsig: dict, thr: float = 3.0) -> dict:
        layers: dict[str, list[str]] = {}
        for f, z in zsig.items():
            if abs(z) > thr:
                layers.setdefault(C.ML_FEATURES[f], []).append(f)
        return layers

    def run(self, interp, scores, inc, ta) -> dict:
        conf = {h["id"]: h["confidence"] for h in interp["hypotheses"]}
        layers = self.anomalous_layers(interp["zsig"])
        window = scores.iloc[inc["open_t"]: ta + 1]
        hyps = []
        for a in C.ATTACKS:
            c = conf.get(a, 0.0)
            if self.s.use_corr:
                p_rf = float(window[f"p_{a}"].mean()) if f"p_{a}" in window else 0.0
                score = 0.5 * c + 0.5 * p_rf
                layer_ok = C.PRIMARY_LAYER[a] in layers
                if not layer_ok:
                    score *= C.CONFIRMATION["layer_penalty"]
            else:
                p_rf, layer_ok, score = None, None, c
            hyps.append({"id": a, "llm_conf": c, "p_rf": p_rf, "layer_ok": layer_ok, "score": score})
        hyps.sort(key=lambda h: -h["score"])
        benign = [h for h in interp["hypotheses"] if h["type"] == "benign"]
        candidates = [h for h in hyps if h["score"] >= C.CONFIRMATION["min_attack_score"]]
        return {"t": ta, "attack_hypotheses": hyps, "layers": layers,
                "benign_alternative": benign[0]["id"] if benign else None,
                "benign_score": max(0.0, 1.0 - sum(h["score"] for h in hyps)),
                "candidates": candidates[: self.s.max_hypotheses]}


# ---------------------------------------------------------------------------
class ConfirmationAgent:
    name = "Confirmation"

    def __init__(self, calib: dict, retriever: Retriever, s: PipelineSettings):
        self.calib, self.retriever, self.s = calib, retriever, s

    def plan(self, hyp_id: str) -> tuple[list[str], list[str]]:
        prof = PROFILES.get(self.s.profile or "", {})
        if hyp_id in prof.get("plans", {}):
            return prof["plans"][hyp_id]
        doc = self.retriever.get(hyp_id) if self.s.use_rag else None
        if doc is not None and doc.evidence:
            return doc.evidence, doc.counter
        return PLANS[hyp_id]

    def run(self, ep_df, ta, hyp_id) -> dict:
        support_names, counter_names = self.plan(hyp_id)
        floors = PROFILES.get(self.s.profile or "", {}).get("floors")
        support = [run_check(c, ep_df, ta, self.calib, floors=floors) for c in support_names]
        counter = [run_check(c, ep_df, ta, self.calib, floors=floors) for c in counter_names] \
            if self.s.use_counter else []
        passed = [r for r in support if r["passed"]]
        sources = sorted({r["source"] for r in passed})
        contradictions = [r for r in counter if r["passed"]]
        confirmed = (len(passed) >= self.s.k_min and len(sources) >= self.s.min_sources
                     and not contradictions)
        status = "confirmée" if confirmed else ("réfutée" if contradictions else "insuffisante")
        return {"t": ta, "hypothesis": hyp_id, "support": support, "counter": counter,
                "n_support": len(passed), "sources": sources, "n_contradictions": len(contradictions),
                "confirmed": confirmed, "status": status}


# ---------------------------------------------------------------------------
class ReportingAgent:
    name = "Rapport"

    def __init__(self, retriever: Retriever):
        self.retriever = retriever

    def run(self, ep_meta: dict, res: dict) -> str:
        L = []
        L.append(f"# Rapport d'incident EVA-Guard — épisode {ep_meta.get('episode_id', '?')}")
        L.append("")
        L.append(f"- **Période** : fenêtres {res['open_t']}–{res['close_t']} "
                 f"({fmt_t(res['open_t'])} → {fmt_t(res['close_t'] + 1)}, fenêtres de {C.WINDOW_SECONDS} s)")
        if res["verdict"] == "attack":
            L.append(f"- **Verdict** : 🚨 **Attaque confirmée — {NAMES_FR[res['attack_type']]}** "
                     f"à {fmt_t(res['alert_t'])} (fenêtre {res['alert_t']})")
        else:
            alt = res.get("benign_alternative")
            alt_txt = f" ; explication la plus probable : {NAMES_FR.get(alt, alt)}" if alt else ""
            L.append(f"- **Verdict** : ✅ Anomalie non confirmée comme attaque{alt_txt}")
        L.append(f"- **Méthode** : {res['method']} — LLM : {res.get('backend', '?')}")
        L.append("")
        L.append("## Chronologie des agents")
        L.append("")
        L.append("| Temps | Agent | Action | Résumé |")
        L.append("|---|---|---|---|")
        for s in res["trace"]:
            L.append(f"| {fmt_t(s['t'])} | {s['agent']} | {s['action']} | {s['summary']} |")
        last_corr = res.get("last_correlation")
        if last_corr:
            L.append("")
            L.append("## Hypothèses (dernière analyse)")
            L.append("")
            L.append("| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |")
            L.append("|---|---|---|---|---|")
            for h in last_corr["attack_hypotheses"]:
                prf = "—" if h["p_rf"] is None else f"{h['p_rf']:.2f}"
                lay = "—" if h["layer_ok"] is None else ("oui" if h["layer_ok"] else "non")
                L.append(f"| {NAMES_FR[h['id']]} | {h['llm_conf']:.2f} | {prf} | {lay} | {h['score']:.2f} |")
            if last_corr.get("benign_alternative"):
                L.append(f"| Alternative bénigne : {NAMES_FR.get(last_corr['benign_alternative'], '?')} "
                         f"| | | | {last_corr['benign_score']:.2f} |")
        last_interp = res.get("last_interpretation")
        if last_interp:
            L.append("")
            L.append("## Explication de l'agent d'interprétation")
            L.append("")
            L.append(last_interp.get("summary", ""))
            for h in last_interp["hypotheses"][:3]:
                L.append(f"- **{NAMES_FR.get(h['id'], h['id'])}** ({h['confidence']:.2f}) : {h['rationale']}")
        for ev in res["evidence"]:
            L.append("")
            L.append(f"## Preuves — hypothèse « {NAMES_FR[ev['hypothesis']]} » à {fmt_t(ev['t'])} : "
                     f"**{ev['status']}**")
            L.append("")
            L.append(f"{ev['n_support']} preuve(s) concordante(s), sources : "
                     f"{', '.join(SOURCES_FR[s] for s in ev['sources']) or 'aucune'} ; "
                     f"{ev['n_contradictions']} contre-preuve(s).")
            L.append("")
            L.append("| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |")
            L.append("|---|---|---|---|---|---|---|")
            for r in ev["support"] + ev["counter"]:
                typ = "preuve" if r["kind"] == "support" else "contre-preuve"
                ok = "✔" if r["passed"] else ("✘" if r.get("available", True) else "indisponible")
                val = f"{r['value']:.3g}" if r.get("available", True) else "—"
                L.append(f"| {typ} | {r['label']} | {SOURCES_FR[r['source']]} | `{r['observable']}` | "
                         f"{val} | {r['op']} {r['threshold']:.3g} | {ok} |")
        if res["verdict"] == "attack":
            doc = self.retriever.get(res["attack_type"])
            if doc is not None:
                L.append("")
                L.append("## Recommandations (base de connaissances)")
                L.append("")
                for m in doc.mitigation.split(";"):
                    if m.strip():
                        L.append(f"- {m.strip()}")
        if last_interp and last_interp.get("retrieved"):
            L.append("")
            L.append("## Documents consultés (RAG)")
            L.append("")
            for did, sim in last_interp["retrieved"]:
                L.append(f"- `{did}` (similarité {sim:.2f})")
        L.append("")
        L.append("*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard "
                 "(données issues du jumeau numérique simulé).*")
        return "\n".join(L)


# ---------------------------------------------------------------------------
class Orchestrator:
    def __init__(self, detector: Detector, calib: dict, settings: PipelineSettings | None = None,
                 retriever: Retriever | None = None, llm: LLMClient | None = None):
        self.s = settings or PipelineSettings()
        self.detector = detector
        self.retriever = retriever or get_retriever()
        self.llm = llm or LLMClient(self.s.llm_backend)
        self.detection = DetectionAgent(detector, self.s.detection_flag)
        self.interpretation = InterpretationAgent(self.retriever, self.llm, self.s)
        self.correlation = CorrelationAgent(self.s)
        self.confirmation = ConfirmationAgent(calib, self.retriever, self.s)
        self.reporting = ReportingAgent(self.retriever)

    def zscores(self, ep_df: pd.DataFrame) -> pd.DataFrame:
        return (ep_df[BASE_FEATURES] - self.detector.normal_mean) / self.detector.normal_std

    def analyze_episode(self, ep_df: pd.DataFrame, ep_scores: pd.DataFrame | None = None,
                        report: bool = False) -> list[dict]:
        ep_df = ep_df.reset_index(drop=True)
        if ep_scores is None:
            ep_scores = self.detection.score(ep_df)
        ep_scores = ep_scores.reset_index(drop=True)
        z_df = self.zscores(ep_df)
        incidents = self.detection.incidents(ep_scores)
        meta = {"episode_id": int(ep_df["episode_id"].iloc[0])}
        return [self.handle_incident(ep_df, ep_scores, z_df, inc, meta, report) for inc in incidents]

    def handle_incident(self, ep_df, scores, z_df, inc, meta, report=False) -> dict:
        s = self.s
        o, c = inc["open_t"], inc["close_t"]
        win = scores.iloc[max(0, o - C.DETECTION["trigger_n"] + 1): o + 1]
        trace = [{"t": o, "agent": DetectionAgent.name, "action": "ouverture d'incident",
                  "summary": f"{int(win[s.detection_flag].sum())}/{len(win)} fenêtres anormales ; "
                             f"P(attaque) RF={scores['p_attack'].iloc[o]:.2f} ({scores['rf_type'].iloc[o]}) ; "
                             f"score IF={scores['if_score'].iloc[o]:.2f}"}]
        res = {"open_t": o, "close_t": c, "verdict": "rejected", "attack_type": None, "alert_t": None,
               "method": s.name, "evidence": [], "trace": trace, "attempts": 0,
               "last_interpretation": None, "last_correlation": None, "benign_alternative": None,
               "retrieved_first": [], "h1_first": None, "backend": None}
        end = min(c + C.DETECTION["cooldown"], C.EPISODE_WINDOWS)
        for j in range(s.retries + 1):
            ta = o + j * s.retry_gap
            if ta >= end:
                break
            res["attempts"] += 1
            interp = self.interpretation.run(z_df, scores, inc, ta)
            res["last_interpretation"] = interp
            res["backend"] = interp["backend"]
            top = interp["hypotheses"][0] if interp["hypotheses"] else None
            if j == 0:  # kept for the evaluation (retrieval hit rate, H1 accuracy)
                res["retrieved_first"] = [d for d, _ in interp["retrieved"]]
                res["h1_first"] = top["id"] if top else None
            trace.append({"t": ta, "agent": InterpretationAgent.name, "action": f"analyse n°{j + 1}",
                          "summary": (f"H1={NAMES_FR.get(top['id'], top['id'])} ({top['confidence']:.2f})"
                                      if top else "aucune hypothèse")
                                     + (f" ; docs RAG : {', '.join(d for d, _ in interp['retrieved'])}"
                                        if interp["retrieved"] else "")})
            if top is not None and top["type"] == "benign":
                res["benign_alternative"] = top["id"]
            if s.mode == "b2":
                if top and top["type"] == "attack" and top["confidence"] >= C.CONFIRMATION["b2_threshold"]:
                    self._alert(res, ta, top["id"], "Interprétation (LLM+RAG)",
                                f"alerte B2 : {NAMES_FR[top['id']]} (conf. {top['confidence']:.2f})")
                    break
                continue
            corr = self.correlation.run(interp, scores, inc, ta)
            res["last_correlation"] = corr
            if corr["benign_alternative"]:
                res["benign_alternative"] = corr["benign_alternative"]
            h1 = corr["attack_hypotheses"][0]
            trace.append({"t": ta, "agent": CorrelationAgent.name, "action": "fusion LLM + ML",
                          "summary": f"{NAMES_FR[h1['id']]} score={h1['score']:.2f} ; couches anormales : "
                                     f"{', '.join(corr['layers']) or 'aucune'} ; "
                                     f"{len(corr['candidates'])} hypothèse(s) à tester"})
            if not s.use_confirm:
                if h1["score"] >= C.CONFIRMATION["no_confirm_threshold"]:
                    self._alert(res, ta, h1["id"], CorrelationAgent.name,
                                f"alerte sans confirmation : {NAMES_FR[h1['id']]}")
                    break
                continue
            for h in corr["candidates"]:
                ev = self.confirmation.run(ep_df, ta, h["id"])
                res["evidence"].append(ev)
                trace.append({"t": ta, "agent": ConfirmationAgent.name,
                              "action": f"test {NAMES_FR[h['id']]}",
                              "summary": f"{ev['n_support']} preuves / {len(ev['sources'])} sources / "
                                         f"{ev['n_contradictions']} contre-preuves → {ev['status']}"})
                if ev["confirmed"]:
                    self._alert(res, ta, h["id"], ConfirmationAgent.name,
                                f"attaque confirmée : {NAMES_FR[h['id']]}")
                    break
            if res["verdict"] == "attack":
                break
        if res["verdict"] != "attack":
            trace.append({"t": min(end - 1, o + (res["attempts"] - 1) * s.retry_gap) if res["attempts"] else o,
                          "agent": "Orchestrateur", "action": "clôture",
                          "summary": "aucune hypothèse d'attaque confirmée"
                                     + (f" ; bénin probable : {NAMES_FR.get(res['benign_alternative'], '')}"
                                        if res["benign_alternative"] else "")})
        if report:
            trace.append({"t": res["alert_t"] if res["alert_t"] is not None else trace[-1]["t"],
                          "agent": ReportingAgent.name, "action": "rapport", "summary": "rapport d'incident généré"})
            res["report"] = self.reporting.run(meta, res)
        return res

    @staticmethod
    def _alert(res, ta, attack, agent, summary):
        res.update(verdict="attack", attack_type=attack, alert_t=ta)
        res["trace"].append({"t": ta, "agent": agent, "action": "ALERTE", "summary": summary})
