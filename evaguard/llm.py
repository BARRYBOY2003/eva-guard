"""LLM backends for the interpretation agent.

Three backends share one interface, `LLMClient.interpret(context)`:

* offline   : deterministic reasoner that matches the incident's z-score profile
              against the SIGNATURE lines of the retrieved KB documents. No
              network, fully reproducible: this is what the evaluation uses.
* ollama    : local open model through the Ollama HTTP API (default qwen2.5:7b).
* anthropic : Claude through the official Anthropic SDK (needs ANTHROPIC_API_KEY).

Any error from a remote backend (no server, no key, invalid JSON, unknown
document id) falls back to the offline reasoner, and the fallback is recorded in
the result so that the dashboard can show which backend really answered.
"""
from __future__ import annotations

import json
import re

import numpy as np

from . import config as C

SYSTEM_PROMPT = (
    "Tu es l'agent d'interprétation d'EVA-Guard, un système de détection d'attaques sur "
    "un nœud Ethereum (geth). On te donne le profil d'un incident (écarts-types z par "
    "rapport au comportement normal, par métrique) et des documents de la base de "
    "connaissances. Propose des hypothèses classées. N'utilise que les identifiants de "
    "documents fournis. Une hypothèse bénigne est aussi valable qu'une attaque : beaucoup "
    "d'anomalies sont des opérations normales. Réponds uniquement avec un objet JSON."
)

JSON_SCHEMA_HINT = (
    '{"hypotheses": [{"id": "<id de document>", "confidence": <0..1>, '
    '"rationale": "<une ou deux phrases en français>"}], '
    '"summary": "<une phrase en français>"}'
)

DIR_FR = {"+": "en hausse", "-": "en baisse", "0": "normal"}


# ---------------------------------------------------------------------------
# Offline reasoner (signature matching)
# ---------------------------------------------------------------------------
def _match(z: float, direction: str) -> float:
    if direction == "+":
        return float(np.clip(z / 4.0, 0, 1))
    if direction == "-":
        return float(np.clip(-z / 4.0, 0, 1))
    return float(1.0 - np.clip((abs(z) - 2.0) / 4.0, 0, 1))


def signature_score(doc, zsig: dict) -> tuple[float, list[str], list[str]]:
    num = den = 0.0
    agree, disagree = [], []
    for feat, d, w in doc.signature:
        z = float(zsig.get(feat, 0.0))
        m = _match(z, d)
        num += w * m
        den += w
        tag = f"{feat} {DIR_FR[d]} (z={z:+.1f})"
        if m >= 0.6 and w >= 0.4:
            agree.append(tag)
        elif m < 0.3 and w >= 0.4:
            disagree.append(tag)
    return (num / den if den else 0.0), agree, disagree


def offline_interpret(context: dict) -> dict:
    docs = context["docs"]
    zsig = context["zsig"]
    if not docs:
        return {"hypotheses": [], "summary": "Aucun document pertinent.", "backend": "offline"}
    scored = [(d, *signature_score(d, zsig)) for d in docs]
    s = np.array([x[1] for x in scored])
    conf = np.exp((s - s.max()) / 0.08)
    conf = conf / conf.sum()
    hyps = []
    for (d, score, agree, disagree), c in sorted(zip(scored, conf), key=lambda x: -x[1]):
        why = f"Correspondance de signature {score:.2f}"
        if agree:
            why += " ; concordant : " + ", ".join(agree[:4])
        if disagree:
            why += " ; discordant : " + ", ".join(disagree[:3])
        hyps.append({"id": d.id, "type": d.type, "confidence": float(c),
                     "match": float(score), "rationale": why + "."})
    top = hyps[0]
    nature = "une attaque" if top["type"] == "attack" else "une anomalie bénigne"
    summary = (f"Le profil ressemble le plus à « {docs_title(docs, top['id'])} » ({nature}, "
               f"confiance {top['confidence']:.2f}).")
    return {"hypotheses": hyps, "summary": summary, "backend": "offline"}


def docs_title(docs, doc_id):
    for d in docs:
        if d.id == doc_id:
            return d.title
    return doc_id


# ---------------------------------------------------------------------------
# Prompt + parsing for real LLMs
# ---------------------------------------------------------------------------
def build_prompt(context: dict) -> str:
    z = context["zsig"]
    top = sorted(z.items(), key=lambda kv: -abs(kv[1]))[:10]
    lines = [f"- {f} ({C.ML_FEATURES.get(f, '?')}) : z = {v:+.1f}" for f, v in top]
    docs = "\n\n".join(d.short() for d in context["docs"])
    return (
        f"Incident sur le nœud, fenêtres t={context['open_t']}..{context['t']} "
        f"(10 s par fenêtre).\n"
        f"Probabilité d'attaque du détecteur ML : {context.get('p_attack', 0):.2f}.\n"
        f"Métriques les plus anormales :\n" + "\n".join(lines) +
        f"\n\nDocuments de la base de connaissances :\n{docs}\n\n"
        f"Classe les identifiants de documents du plus probable au moins probable. "
        f"Les confiances doivent sommer à 1. Format attendu :\n{JSON_SCHEMA_HINT}"
    )


def parse_llm_json(text: str, docs) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in LLM answer")
    data = json.loads(m.group(0))
    by_id = {d.id: d for d in docs}
    hyps = []
    for h in data.get("hypotheses", []):
        hid = str(h.get("id", "")).strip()
        if hid in by_id:
            hyps.append({"id": hid, "type": by_id[hid].type,
                         "confidence": float(h.get("confidence", 0)),
                         "rationale": str(h.get("rationale", ""))})
    if not hyps:
        raise ValueError("LLM answer has no valid document id")
    total = sum(max(h["confidence"], 0) for h in hyps) or 1.0
    for h in hyps:
        h["confidence"] = max(h["confidence"], 0) / total
    hyps.sort(key=lambda h: -h["confidence"])
    return {"hypotheses": hyps, "summary": str(data.get("summary", ""))}


class LLMClient:
    def __init__(self, backend: str = C.LLM_BACKEND):
        self.backend = backend
        self._anthropic = None

    def interpret(self, context: dict) -> dict:
        if self.backend == "offline" or not context["docs"]:
            return offline_interpret(context)
        try:
            prompt = build_prompt(context)
            text = self._ask_ollama(prompt) if self.backend == "ollama" else self._ask_anthropic(prompt)
            out = parse_llm_json(text, context["docs"])
            out["backend"] = self.backend
            out["prompt"] = prompt
            return out
        except Exception as exc:  # any backend failure -> deterministic fallback
            out = offline_interpret(context)
            out["backend"] = f"offline (repli : {self.backend} indisponible : {type(exc).__name__})"
            return out

    # -- Ollama -------------------------------------------------------------
    def _ask_ollama(self, prompt: str) -> str:
        import requests
        r = requests.post(f"{C.OLLAMA_URL}/api/chat", timeout=120, json={
            "model": C.OLLAMA_MODEL, "stream": False, "format": "json",
            "options": {"temperature": 0},
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": prompt}]})
        r.raise_for_status()
        return r.json()["message"]["content"]

    # -- Anthropic (official SDK) --------------------------------------------
    def _ask_anthropic(self, prompt: str) -> str:
        import anthropic
        if self._anthropic is None:
            self._anthropic = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        try:
            resp = self._anthropic.beta.messages.create(
                model=C.ANTHROPIC_MODEL,
                max_tokens=2000,
                system=SYSTEM_PROMPT,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.RateLimitError as exc:
            raise RuntimeError("Anthropic rate limit") from exc
        except anthropic.APIStatusError as exc:
            raise RuntimeError(f"Anthropic API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise RuntimeError("Anthropic connection error") from exc
        if resp.stop_reason == "refusal":
            raise RuntimeError("Anthropic refusal")
        return "".join(b.text for b in resp.content if b.type == "text")
