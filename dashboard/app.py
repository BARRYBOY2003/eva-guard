"""EVA-Guard dashboard (Streamlit).

Run from the project root:

    streamlit run dashboard/app.py

Tabs
* Analyse d'épisode : replay one test episode window by window, see the ML scores,
  the agent trace, the hypotheses, the evidence and the French incident report.
* Résultats         : tables and figures produced by scripts/run_all.py.
* Architecture      : the agent architecture and the knowledge base.

The data comes from the simulated geth digital twin (evaguard/simulator.py).
If data/ or models/ is missing, the app builds them on first start (about 20 s).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaguard import config as C  # noqa: E402
from evaguard import evaluation as E  # noqa: E402
from evaguard.agents import NAMES_FR, Orchestrator, fmt_t  # noqa: E402
from evaguard.detection import Detector  # noqa: E402
from evaguard.rag.retriever import get_retriever  # noqa: E402
from evaguard.simulator import generate_dataset  # noqa: E402
from evaguard.tools import calibrate  # noqa: E402

st.set_page_config(page_title="EVA-Guard", page_icon="🛡️", layout="wide")

FEAT_FR = {
    "peer_count": "nombre de pairs", "inbound_ratio": "part de pairs entrants",
    "peer_churn": "churn des pairs", "dial_failures": "échecs de connexion",
    "p2p_msg_rate": "messages P2P /s", "p2p_ingress_kbps": "trafic P2P entrant (kb/s)",
    "tx_announce_rate": "annonces de tx /s", "getheaders_rate": "requêtes GetBlockHeaders /s",
    "cpu_pct": "CPU (%)", "mem_pct": "mémoire (%)", "tcp_conns": "connexions TCP",
    "rpc_rate": "requêtes RPC /s", "rpc_latency_p95_ms": "latence RPC p95 (ms)",
    "rpc_error_rate": "taux d'erreurs RPC", "rpc_heavy_ratio": "part d'appels RPC lourds",
}
DEFAULT_FEATS = ["peer_count", "inbound_ratio", "peer_churn", "p2p_msg_rate", "rpc_rate", "cpu_pct"]
LLM_FR = {"offline": "hors ligne (raisonneur déterministe)", "ollama": "Ollama local (qwen2.5:7b)",
          "anthropic": "API Anthropic (Claude)"}
VERDICT_ICON = {"attack": "🚨", "rejected": "✅"}


# ---------------------------------------------------------------------------
# data and models (built on first start if missing)
@st.cache_data(show_spinner="Chargement du jeu de données…")
def load_dataset(seed: int = C.SEED) -> pd.DataFrame:
    path = C.DATA_DIR / f"dataset_seed{seed}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    df = generate_dataset(seed)
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return df


@st.cache_resource(show_spinner="Chargement des modèles de détection…")
def load_models(protocol: str):
    det_path = C.MODELS_DIR / f"detector_{protocol}.joblib"
    cal_path = C.MODELS_DIR / f"calibration_{protocol}.json"
    if det_path.exists() and cal_path.exists():
        return Detector.load(det_path), json.loads(cal_path.read_text(encoding="utf-8"))
    train, _ = E.split_data(load_dataset(), protocol)
    det, calib = Detector().fit(train), calibrate(train)
    C.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    det.save(det_path)
    cal_path.write_text(json.dumps(calib, indent=1), encoding="utf-8")
    return det, calib


@st.cache_resource
def orchestrator(protocol: str, method: str, backend: str) -> Orchestrator:
    det, calib = load_models(protocol)
    return Orchestrator(det, calib, E.METHODS[method].variant(llm_backend=backend))


def analyse(protocol: str, method: str, backend: str, episode_id: int):
    """Run the pipeline once per (protocol, method, backend, episode) and keep the result."""
    key = (protocol, method, backend, int(episode_id))
    cache = st.session_state.setdefault("runs", {})
    if key not in cache:
        df = load_dataset()
        ep = df[df["episode_id"] == episode_id].reset_index(drop=True)
        det, _ = load_models(protocol)
        scores = det.score(ep).reset_index(drop=True)
        if E.METHODS[method] is None:  # B1 baselines: no agents
            res = E.b1_incidents(scores, E.B1_FLAGS[method])
            for r in res:
                r.update(trace=[{"t": r["open_t"], "agent": "Détection", "action": "ALERTE",
                                 "summary": f"alerte ML directe ({NAMES_FR.get(r['attack_type'], r['attack_type'])})"}],
                         evidence=[], last_interpretation=None, last_correlation=None, backend="aucun",
                         report=None, method=method)
        else:
            res = orchestrator(protocol, method, backend).analyze_episode(ep, scores, report=True)
        cache[key] = (ep, scores, res)
    return cache[key]


# ---------------------------------------------------------------------------
# charts
def shade_layers(ep: pd.DataFrame, res: list[dict], t_now: int, y_field: str | None = None):
    """Background layers: real event (pink), incidents (blue), confirmed alerts (red rule)."""
    es, ee = int(ep["event_start"].iloc[0]), int(ep["event_end"].iloc[0])
    layers = []
    if es >= 0 and es <= t_now:
        ev = pd.DataFrame({"start": [es], "end": [min(ee, t_now) + 1], "label": ["événement réel"]})
        layers.append(alt.Chart(ev).mark_rect(opacity=0.18, color="#e5534b")
                      .encode(x="start:Q", x2="end:Q", tooltip=["label"]))
    inc = [{"start": r["open_t"], "end": min(r["close_t"], t_now) + 1, "label": "incident ouvert"}
           for r in res if r["open_t"] <= t_now]
    if inc:
        layers.append(alt.Chart(pd.DataFrame(inc)).mark_rect(opacity=0.14, color="#1f6feb")
                      .encode(x="start:Q", x2="end:Q", tooltip=["label"]))
    al = [{"t": r["alert_t"], "label": f"alerte : {NAMES_FR.get(r['attack_type'], r['attack_type'])}"}
          for r in res if r["verdict"] == "attack" and r["alert_t"] is not None and r["alert_t"] <= t_now]
    if al:
        layers.append(alt.Chart(pd.DataFrame(al)).mark_rule(color="#c0392b", strokeWidth=2.5)
                      .encode(x="t:Q", tooltip=["label"]))
    return layers


def feature_charts(ep, res, feats, t_now):
    x = alt.X("t:Q", title="fenêtre de 10 s", scale=alt.Scale(domain=[0, C.EPISODE_WINDOWS]))
    charts = []
    for f in feats:
        d = ep.loc[ep["t"] <= t_now, ["t", f]].rename(columns={f: "valeur"})
        line = alt.Chart(d).mark_line(color="#24292f", strokeWidth=1.4).encode(
            x=x, y=alt.Y("valeur:Q", title=None, scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("t:Q", title="fenêtre"), alt.Tooltip("valeur:Q", format=".2f")])
        charts.append(alt.layer(*shade_layers(ep, res, t_now), line)
                      .properties(height=95, width="container", title=FEAT_FR.get(f, f)))
    return alt.vconcat(*charts).configure_title(fontSize=12, anchor="start").configure_view(stroke=None)


def detection_chart(ep, scores, res, t_now, flag):
    d = scores.copy()
    d["t"] = np.arange(len(d))
    d = d[d["t"] <= t_now]
    x = alt.X("t:Q", title="fenêtre de 10 s", scale=alt.Scale(domain=[0, C.EPISODE_WINDOWS]))
    p = alt.Chart(d).mark_line(color="#1f6feb").encode(
        x=x, y=alt.Y("p_attack:Q", title="P(attaque) RF", scale=alt.Scale(domain=[0, 1])),
        tooltip=[alt.Tooltip("t:Q", title="fenêtre"), alt.Tooltip("p_attack:Q", format=".2f"), "rf_type"])
    thr = alt.Chart(pd.DataFrame({"y": [C.DETECTION["rf_attack_threshold"]]})).mark_rule(
        strokeDash=[4, 4], color="#57606a").encode(y="y:Q")
    flagged = d[d[flag].astype(bool)]
    pts = alt.Chart(flagged).mark_point(color="#e8a33d", filled=True, size=28).encode(
        x="t:Q", y=alt.value(6), tooltip=[alt.Tooltip("t:Q", title="fenêtre anormale")])
    return (alt.layer(*shade_layers(ep, res, t_now), p, thr, pts)
            .properties(height=150, width="container",
                        title="Détection ML — ligne : P(attaque) ; points orange : fenêtres anormales")
            .configure_title(fontSize=12, anchor="start").configure_view(stroke=None))


# ---------------------------------------------------------------------------
# result tables
def trace_table(trace, t_now):
    rows = [{"temps": fmt_t(s["t"]), "fenêtre": s["t"], "agent": s["agent"], "action": s["action"],
             "résumé": s["summary"]} for s in trace if s["t"] <= t_now]
    return pd.DataFrame(rows)


def evidence_table(ev):
    rows = []
    for r in ev["support"] + ev["counter"]:
        val = r["value"]
        rows.append({"type": "preuve" if r["kind"] == "support" else "contre-preuve",
                     "vérification": r["label"], "outil": r["tool"], "observable": r["observable"],
                     "valeur": "indisponible" if val is None or np.isnan(val) else round(val, 3),
                     "seuil": f"{r['op']} {r['threshold']:.3g}",
                     "résultat": ("✔" if r["passed"] else "✘") if r["available"] else "—"})
    return pd.DataFrame(rows)


def hypotheses_table(interp, corr):
    rows = []
    corr_by = {h["id"]: h for h in (corr or {}).get("attack_hypotheses", [])}
    for h in interp["hypotheses"]:
        c = corr_by.get(h["id"], {})
        rows.append({"hypothèse": NAMES_FR.get(h["id"], h["id"]), "type": "attaque" if h["type"] == "attack"
                     else "bénin", "confiance LLM": round(h["confidence"], 3),
                     "P(RF) moyenne": None if c.get("p_rf") is None else round(c["p_rf"], 3),
                     "couche principale anormale": {True: "oui", False: "non"}.get(c.get("layer_ok"), ""),
                     "score fusionné": None if not c else round(c["score"], 3),
                     "justification": h.get("rationale", "")})
    return pd.DataFrame(rows)


def show_incident(i, r, t_now, ep):
    alerted_now = r["verdict"] == "attack" and r["alert_t"] is not None and r["alert_t"] <= t_now
    finished = t_now >= min(r["close_t"] + C.DETECTION["cooldown"], C.EPISODE_WINDOWS - 1)
    if alerted_now:
        head = f"🚨 Incident {i + 1} — ATTAQUE CONFIRMÉE : {NAMES_FR.get(r['attack_type'], r['attack_type'])} " \
               f"à {fmt_t(r['alert_t'])}"
    elif r["verdict"] == "attack" or not finished:
        head = f"⏳ Incident {i + 1} — analyse en cours (ouvert à {fmt_t(r['open_t'])})"
    else:
        alt_b = r.get("benign_alternative")
        head = f"✅ Incident {i + 1} — rejeté (pas d'attaque confirmée)" + \
               (f" ; bénin probable : {NAMES_FR.get(alt_b, alt_b)}" if alt_b else "")
    with st.expander(head, expanded=True):
        st.markdown(f"**Fenêtres** {r['open_t']}–{r['close_t']} · **tentatives d'analyse** : {r['attempts']} · "
                    f"**backend LLM** : `{r.get('backend') or '—'}`")
        st.markdown("**Trace des agents**")
        st.dataframe(trace_table(r["trace"], t_now), hide_index=True, width="stretch")
        interp = r.get("last_interpretation")
        if interp and interp["t"] <= t_now:
            st.markdown(f"**Hypothèses de l'agent d'interprétation** (analyse à {fmt_t(interp['t'])})")
            if interp.get("summary"):
                st.caption(interp["summary"])
            st.dataframe(hypotheses_table(interp, r.get("last_correlation")), hide_index=True, width="stretch")
            if interp.get("retrieved"):
                st.caption("Documents RAG : " + ", ".join(f"`{d}` ({s:.2f})" for d, s in interp["retrieved"]))
        evs = [ev for ev in r.get("evidence", []) if ev["t"] <= t_now]
        rule = E.METHODS.get(r.get("method")) or E.BASE
        for ev in evs:
            icon = {"confirmée": "🟥", "réfutée": "🟩", "insuffisante": "🟨"}.get(ev["status"], "")
            st.markdown(f"{icon} **Preuves — {NAMES_FR.get(ev['hypothesis'])} à {fmt_t(ev['t'])} : "
                        f"{ev['status']}** ({ev['n_support']} preuves, {len(ev['sources'])} source(s), "
                        f"{ev['n_contradictions']} contre-preuve(s) ; règle : ≥ {rule.k_min} preuves, "
                        f"≥ {rule.min_sources} sources, 0 contre-preuve)")
            st.dataframe(evidence_table(ev), hide_index=True, width="stretch")
        if r.get("report") and finished:
            st.download_button("Télécharger le rapport (markdown)", r["report"],
                               file_name=f"rapport_episode{int(ep['episode_id'].iloc[0])}_incident{i + 1}.md",
                               key=f"dl_{i}_{r['open_t']}")
            with st.popover("Voir le rapport d'incident"):
                st.markdown(r["report"])


# ---------------------------------------------------------------------------
def sidebar(df):
    st.sidebar.title("🛡️ EVA-Guard")
    st.sidebar.caption("Détection et confirmation agentiques d'attaques sur un nœud Ethereum "
                       "(jumeau numérique simulé).")
    protocol = st.sidebar.radio("Protocole", C.PROTOCOLS, format_func=lambda p: {
        "open": "ouvert (bénins inconnus du ML)", "closed": "fermé (tout vu à l'entraînement)"}[p])
    methods = list(E.METHODS)
    method = st.sidebar.selectbox("Méthode", methods, index=methods.index("EVA-Guard (proposition)"))
    backend = st.sidebar.selectbox("Backend LLM", list(LLM_FR), format_func=LLM_FR.get,
                                   help="Ollama et Anthropic retombent sur le raisonneur hors ligne en cas "
                                        "d'erreur ; le backend réellement utilisé est affiché par incident.")
    if backend == "anthropic":
        st.sidebar.caption("Nécessite la variable d'environnement `ANTHROPIC_API_KEY`.")
    st.sidebar.divider()
    test = df[df["split"] == "test"]
    scen = C.ATTACKS + C.BENIGN + ["normal"]
    sc = st.sidebar.selectbox("Scénario (vérité terrain)", scen,
                              format_func=lambda s: NAMES_FR[s] + (" *" if s in C.UNSEEN_BENIGN else ""))
    st.sidebar.caption("* bénin jamais vu par le ML en protocole ouvert")
    eps = (test[test["scenario"] == sc].groupby("episode_id")[["intensity", "variant"]].first().reset_index())
    labels = {int(r.episode_id): f"épisode {r.episode_id}"
              + (f" — {r.intensity}" if r.intensity else "") + (f" — {r.variant}" if r.variant else "")
              for r in eps.itertuples()}
    eid = st.sidebar.selectbox("Épisode de test", list(labels), format_func=labels.get)
    return protocol, method, backend, eid


def tab_episode(df, protocol, method, backend, eid):
    s = E.METHODS[method]
    if backend != "offline" and s is not None:
        key = (protocol, method, backend, int(eid))
        if key not in st.session_state.get("runs", {}):
            st.info(f"Le backend « {LLM_FR[backend]} » appelle un vrai LLM (plus lent, éventuellement payant).")
            if not st.button("Lancer l'analyse avec ce backend", type="primary"):
                return
    with st.spinner("Les agents analysent l'épisode…"):
        ep, scores, res = analyse(protocol, method, backend, eid)

    sc = ep["scenario"].iloc[0]
    es, ee = int(ep["event_start"].iloc[0]), int(ep["event_end"].iloc[0])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Vérité terrain", NAMES_FR[sc])
    c2.metric("Intensité / variante", f"{ep['intensity'].iloc[0] or '—'} / {ep['variant'].iloc[0] or '—'}")
    c3.metric("Événement réel", f"{fmt_t(es)} → {fmt_t(ee + 1)}" if es >= 0 else "aucun")
    alerts = [r for r in res if r["verdict"] == "attack"]
    if alerts:
        a0 = min(alerts, key=lambda r: r["alert_t"])
        correct = sc in C.ATTACKS and a0["attack_type"] == sc and es <= a0["alert_t"] <= ee + C.DETECTION["cooldown"]
        c4.metric("Verdict final", f"🚨 {NAMES_FR.get(a0['attack_type'], a0['attack_type'])}",
                  delta="correct" if correct else "fausse alerte",
                  delta_color="normal" if correct else "inverse")
    else:
        ok = sc not in C.ATTACKS
        c4.metric("Verdict final", "✅ pas d'alerte", delta="correct" if ok else "attaque manquée",
                  delta_color="normal" if ok else "inverse")

    t_now = st.slider("Rejouer l'épisode jusqu'à la fenêtre", 0, C.EPISODE_WINDOWS - 1, C.EPISODE_WINDOWS - 1,
                      help="Le pipeline est causal : à la fenêtre t, il n'utilise que les données ≤ t. "
                           "Faire glisser pour voir les décisions apparaître en temps réel.")
    st.caption(f"Temps simulé : {fmt_t(t_now)} (fenêtre {t_now}) · rose = événement réel · bleu = incident "
               f"ouvert · rouge = alerte confirmée")

    left, right = st.columns([3, 2])
    with left:
        flag = s.detection_flag if s is not None else E.B1_FLAGS[method]
        st.altair_chart(detection_chart(ep, scores, res, t_now, flag), width="stretch")
        feats = st.multiselect("Métriques du nœud", list(FEAT_FR), default=DEFAULT_FEATS, format_func=FEAT_FR.get)
        if feats:
            st.altair_chart(feature_charts(ep, res, feats, t_now), width="stretch")
    with right:
        st.subheader("Décisions des agents")
        shown = [r for r in res if r["open_t"] <= t_now]
        if not shown:
            st.success("Aucun incident ouvert : le détecteur ML n'a rien signalé jusqu'ici.")
        for i, r in enumerate(shown):
            show_incident(i, r, t_now, ep)


def tab_results(protocol):
    summary = C.RESULTS_DIR / "summary.md"
    if not summary.exists():
        st.warning("Aucun résultat : lancer `python -X utf8 scripts/run_all.py` (≈ 2 min).")
        return
    fig = C.FIGURES_DIR
    info_p = C.RESULTS_DIR / "run_info.json"
    if info_p.exists():
        info = json.loads(info_p.read_text(encoding="utf-8"))
        st.caption(f"Graines {info['seeds']} · backend LLM `{info['llm']}` · généré le {info['date']}")
    for name, cap in [("main_results.png", "Comparaison principale B1 / B2 / EVA-Guard"),
                      (f"ablation_{protocol}.png", "Étude d'ablation"),
                      (f"scenario_rates_{protocol}.png", "Taux d'alerte par scénario"),
                      ("delays.png", "Délais de détection et de confirmation"),
                      ("intensity_recall.png", "Rappel selon l'intensité de l'attaque")]:
        if (fig / name).exists():
            st.image(str(fig / name), caption=cap)
    with st.expander("Tableaux complets (summary.md)"):
        st.markdown(summary.read_text(encoding="utf-8"))
    csv = C.RESULTS_DIR / "summary.csv"
    if csv.exists():
        st.download_button("Télécharger summary.csv", csv.read_bytes(), file_name="summary.csv")


def tab_architecture():
    arch = C.FIGURES_DIR / "architecture.png"
    if arch.exists():
        st.image(str(arch))
    st.markdown("""
**Pipeline** : le détecteur ML (RandomForest + IsolationForest) ouvre un incident quand 2 fenêtres sur 3
sont anormales. L'agent d'interprétation interroge la base de connaissances (RAG) et propose des
hypothèses classées (attaques et causes bénignes). L'agent de corrélation fusionne la confiance du LLM
avec la probabilité du RandomForest et vérifie que la couche attendue (P2P ou RPC) est bien perturbée.
L'agent de confirmation exécute le plan de preuves de l'hypothèse : il faut **≥ 3 preuves concordantes
issues d'au moins 2 sources distinctes et aucune contre-preuve**. Sinon, il recommence 30 s plus tard
(3 fois au maximum). L'agent de rapport rédige le rapport d'incident en français.
""")
    st.subheader("Base de connaissances (RAG)")
    kb = get_retriever()
    rows = [{"id": d.id, "type": d.type, "titre": d.title,
             "signature": ", ".join(f"{f}{dd}" for f, dd, _ in d.signature),
             "plan de preuves": " ; ".join(d.evidence), "contre-preuves": " ; ".join(d.counter)}
            for d in kb.docs]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    pick = st.selectbox("Lire un document", [d.id for d in kb.docs])
    with st.container(border=True):
        st.markdown(kb.get(pick).text)


def main():
    df = load_dataset()
    protocol, method, backend, eid = sidebar(df)
    t1, t2, t3 = st.tabs(["🔎 Analyse d'épisode", "📊 Résultats", "🧩 Architecture et base de connaissances"])
    with t1:
        tab_episode(df, protocol, method, backend, eid)
    with t2:
        tab_results(protocol)
    with t3:
        tab_architecture()
    st.sidebar.divider()
    st.sidebar.caption("Données simulées (jumeau numérique d'un nœud geth). Les résultats ne remplacent pas "
                       "une validation sur un vrai nœud.")


main()
