"""Central configuration for EVA-Guard."""
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
ROOT = PKG_DIR.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"
CORPUS_DIR = PKG_DIR / "rag" / "corpus"

SEED = 42

# --- Time model -----------------------------------------------------------
WINDOW_SECONDS = 10          # one observation window = 10 s of telemetry
EPISODE_WINDOWS = 90         # one episode = 15 min
EVENT_START_RANGE = (30, 50) # attack / benign event starts in this window range
EVENT_LEN_RANGE = (20, 35)   # and lasts this many windows

# --- Scenarios -------------------------------------------------------------
ATTACKS = ["eclipse", "p2p_dos", "rpc_flood"]
BENIGN = ["node_restart", "network_degradation", "legit_tx_burst",
          "indexer_backfill", "honest_churn"]
# Open-world protocol: these benign situations are NEVER seen by the ML model
# during training (they happen in production but are not in the lab dataset).
UNSEEN_BENIGN = ["node_restart", "network_degradation", "indexer_backfill"]
INTENSITIES = {"low": 0.4, "medium": 0.7, "high": 1.0}

# number of episodes per scenario generated for the dataset
EPISODES_PER_ATTACK_INTENSITY = 15   # x3 intensities x3 attacks = 135
EPISODES_PER_BENIGN = 24             # x5 kinds = 120
EPISODES_NORMAL = 50
TEST_FRACTION = 0.4
BENIGN_STRENGTH_RANGE = (0.6, 1.5)   # magnitude of benign events
OBS_MISSING_RATE = 0.04             # evidence tool unavailable (monitoring gap)

# --- Feature sets ----------------------------------------------------------
# Passive monitoring stream used by the ML detector (Prometheus-like metrics).
ML_FEATURES = {
    "peer_count": "P2P",
    "inbound_ratio": "P2P",
    "peer_churn": "P2P",
    "dial_failures": "P2P",
    "p2p_msg_rate": "P2P",
    "p2p_ingress_kbps": "P2P",
    "tx_announce_rate": "P2P",
    "getheaders_rate": "P2P",
    "cpu_pct": "System",
    "mem_pct": "System",
    "tcp_conns": "System",
    "rpc_rate": "RPC",
    "rpc_latency_p95_ms": "RPC",
    "rpc_error_rate": "RPC",
    "rpc_heavy_ratio": "RPC",
}

# Deep observables, only reachable by the confirmation tools (peer audit,
# reference nodes, packet capture, RPC proxy logs, external probes).
# They are NOT given to the ML model -> evidence independent from detection.
EVIDENCE_OBSERVABLES = {
    "obs_unique_subnet_ratio": "P2P",      # admin_peers audit
    "obs_top_subnet_share": "P2P",
    "obs_known_peer_share": "P2P",
    "obs_head_lag_blocks": "Sync",         # victim head vs 2 reference nodes
    "obs_block_age_s": "Sync",
    "obs_block_import_ms": "Sync",
    "obs_top_src_ip_share": "Network",     # packet capture on :30303
    "obs_dominant_msg_share": "Network",
    "obs_getheaders_share": "Network",
    "obs_geth_cpu_pct": "System",          # per-process inspection
    "obs_geth_mem_pct": "System",
    "obs_probe_latency_ms": "RPC",         # external synthetic probe
    "obs_probe_fail_rate": "RPC",
    "obs_rpc_top_client_share": "RPC",     # RPC proxy logs
    "obs_rpc_known_client_share": "RPC",
    "obs_rpc_error_rate": "RPC",
}
# Extra deep observables recorded only by the real P2P lab (lab/p2p_collector.py):
# inbound bytes counted at the capture point (per-peer relay on :30303) and the
# victim's pending transaction pool (txpool.status). Used by the lab_p2p profile.
LAB_OBSERVABLES = {
    "obs_capture_bytes_in": "Network",
    "obs_txpool_pending": "Mempool",
}

# --- Detection ---------------------------------------------------------------
DETECTION = {
    "if_contamination": 0.01,   # IsolationForest trained on normal windows
    "rf_attack_threshold": 0.5, # P(attack) from RandomForest
    "trigger_k": 2,             # alert if >=2 anomalous windows ...
    "trigger_n": 3,             # ... among the last 3
    "cooldown": 6,              # incident closes after 6 quiet windows
}

# --- Confirmation ------------------------------------------------------------
CONFIRMATION = {
    "k_min": 3,             # minimum concordant evidence items
    "min_sources": 2,       # coming from at least 2 distinct source categories
    "max_hypotheses": 2,    # agent tests H1 then H2 if H1 is rejected
    "retries": 3,           # re-collect evidence while incident stays open
    "retry_gap": 3,         # windows between two evidence collections
    "b2_threshold": 0.5,    # Baseline 2: LLM confidence needed to call an attack
    "min_attack_score": 0.15,  # correlation: attack hypotheses below this are not tested
    "layer_penalty": 0.5,   # correlation: x0.5 if the attack's primary layer is calm
    "no_confirm_threshold": 0.5,  # ablation without confirmation: alert if fused score >= this
}

# --- LLM ---------------------------------------------------------------------
LLM_BACKEND = "offline"   # offline | ollama | anthropic
OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "qwen2.5:7b"
ANTHROPIC_MODEL = "claude-opus-5-5"
RAG_TOP_K = 4

# --- Evaluation ----------------------------------------------------------------
SEEDS = [42, 43, 44, 45, 46]
PROTOCOLS = ["open", "closed"]   # open-world: UNSEEN_BENIGN excluded from ML training
# Primary telemetry layer of each attack (used by the correlation agent)
PRIMARY_LAYER = {"eclipse": "P2P", "p2p_dos": "P2P", "rpc_flood": "RPC"}
