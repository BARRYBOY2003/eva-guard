# Team prep guide (internal — not part of the deliverable)

Everything already runs end to end. Each person owns one part: read the files, rerun it, and be able to defend it. Slide notes in `report/presentation.pptx` contain the talking points.

## Before Monday (everyone)

1. Install the packages: `py -3.12 -m pip install -r requirements.txt`.
2. Smoke test: `py -3.12 -X utf8 scripts/run_all.py --quick`. It takes about 40 s and writes to `results/quick/`.
3. Open the dashboard: `py -3.12 -m streamlit run dashboard/app.py`.
4. Replace `[Nom 1]` … `[Nom 4]` in `report/rapport.md`, `scripts/build_slides.py` (title slide) and the README.
5. Rebuild the outputs: `scripts/build_report.py` and `scripts/build_slides.py`, then `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/export_docs.ps1` (fills the table of contents, embeds the fonts, writes both PDFs). Install the Poppins font if you edit the deck or the report on your own machine.
6. Check the claims about the 3 papers against the PDFs: authors, year, method, dataset (rapport section 2).

## Person 1 — Platform, data and RPC lab (slides 1, 2, 5, 15, 16, 19, 21)

- **Files:** `evaguard/simulator.py`, `evaguard/config.py`, `data/dataset_seed42.csv`, `lab/` (node, proxy, traffic, collector), `scripts/lab_record.py`, `scripts/lab_evaluate.py`, `results/lab/summary.md`.
- **Know (digital twin):**
  - An episode is 90 windows of 10 s.
  - There are 15 ML metrics and 16 evidence observables (`obs_*`) that only the tools see.
  - Scenarios: 3 attacks × 3 intensities, plus 5 benign events. 3 of the benign events are never shown to the ML in the open protocol.
  - 305 episodes per seed, 40 % of them in test; 4 % of values are missing.
- **Know (real lab, rapport sections 4.5 and 9.8):**
  - Real geth 1.17.10 `--dev` node on 127.0.0.1 only, P2P off, 4 cores. Our own node is the only target.
  - A logging RPC proxy sits in front of geth. Each client has its own 127.x.y.z source address, so the log sees real distinct IPs.
  - 8 known clients make the normal traffic. Real benign events: tx burst, indexer backfill, geth restart.
  - Real RPC flood from non-allowlisted IPs: heavy (costly `eth_call` + `eth_getLogs`), light (cheap calls), distributed (16 IPs), 3 intensities each.
  - 36 episodes of 80 s (40 windows of 2 s). 4-fold cross-validation, because 36 episodes are too few for a fixed split.
  - Same pipeline, same rules, same window counts. Only the collector changes. Thresholds are recalibrated on real normal windows.
  - 8 of 16 observables are unavailable on a single node without peers (NaN). The agents say so in the report.
- **Know (lab numbers, `results/lab/summary.md`):**
  - EVA-Guard: precision 1.00, recall 0.33, F1 0.50, 0 false positives out of 24 benign episodes.
  - B1 (RF alone): precision 0.75, recall 1.00, F1 0.86, 17 % false positives (30 % on unseen benign events).
  - B2 (ML + LLM): F1 0.44, 54 % false positives. It alerts on every restart and every backfill.
  - Confirmed: heavy floods at medium and high intensity, 2 s after the start (geth CPU 76 %, p95 latency 163 ms).
  - Real measurements: normal traffic is 24 req/s with p95 1.5 ms; the backfill is 1209 req/s from a known client; a restart gives 24 % errors.
- **Likely question:** "Why simulated?"
  - The main evaluation (5 seeds, 305 episodes per seed) uses the digital twin: it is the only way to get that many varied episodes in the time we had.
  - All 3 attacks were also run for real, against our own local nodes on 127.0.0.1:
    - the RPC flood on a single geth `--dev` node (RPC lab, rapport 4.5 and 9.8);
    - Eclipse and P2P DoS on a 15-node private geth network (P2P lab, rapport 4.6 and 9.9; Person 2 presents it).
  - The pipeline did not change between the twin and the labs; only the collector did.
  - Say the limits plainly (rapport section 11).
- **Likely question:** "Is the attack real?"
  - Yes: real HTTP JSON-RPC requests, real geth CPU load, real latency. It runs only on 127.0.0.1 against our own node.
  - The attacker and the clients are traffic generators we wrote. That is how a lab attack is always done.
- **Likely question:** "Why is recall so low on the real lab?"
  - Light floods are cheap calls: geth CPU stays at 12 %. Only the proxy sees them, so there is 1 source and the rule needs 2.
  - Heavy floods at low intensity load geth to about 45 % CPU, under the 50 % floor.
  - Distributed floods use 16 addresses, so the counter-proof "clients are spread out" fires and refutes them. This is a flaw in that counter-proof.
  - We did not fix it on the test data: that would be tuning on the answers. We report it (rapport sections 9.8 and 11).
  - The trade-off is the point: 0 false alarms against 17 % for B1, at the cost of recall.

## Person 2 — Related work, ML detection and P2P lab (slides 3, 6, 13, 17, 18)

- **Files:** `evaguard/detection.py`, `evaguard/rag/corpus/ref_papers.md`, rapport sections 2 and 5; P2P lab: `lab/p2pnet.py`, `lab/cl_driver.py`, `lab/relay.py`, `lab/p2p_traffic.py`, `lab/p2p_collector.py`, `scripts/p2p_record.py`, `scripts/p2p_evaluate.py`, `results/p2p/summary.md`, rapport sections 4.6 and 9.9.
- **Know:**
  - RandomForest: 300 trees, 31 features (raw values plus the delta against the previous 6 windows).
  - IsolationForest is trained on normal data only.
  - A window is anomalous if RF or IF flags it. An incident opens on 2 anomalous windows out of 3.
  - B1 = RF alone. B1b = RF + IF with no agents, which gives 74 % false positives.
  - Detection takes about 10 s. The alert takes about 22 s.
- **Know (P2P lab setup, rapport section 4.6):**
  - 15 geth 1.17.10 nodes on a private proof-of-stake chain (chain id 7331), all on 127.0.0.1. Our own nodes are the only targets.
  - Roles: 1 block producer, 1 reference node, 6 honest peers, 6 attacker nodes, 1 victim.
  - The victim never dials out (NoDial) and accepts at most 7 peers, so every slot is an inbound connection an attacker can take. It runs on 4 reserved cores.
  - A small Python driver plays the consensus client: one block every 2 s through the engine API.
  - A relay gives each peer its own 127.x.y.z address and counts the bytes per source. Honest peers sit in 6 different /24 subnets; attackers all sit in 127.0.66.0/24.
  - Scenarios: Eclipse (squat or restart variant; 2, 4 or 6 attacker nodes), P2P DoS (200, 450 or 800 valid tx/s), and 4 real benign events (tx burst, fast peer churn, victim restart, network degradation).
  - Campaign: 40 episodes of 90 s (45 windows of 2 s), about 70 min. 8 normal, 4 of each benign type, 8 Eclipse, 8 DoS.
  - 4-fold cross-validation by episode. Restart and network degradation are never shown to the ML (open protocol).
  - Commands: `py -3.12 -X utf8 scripts/p2p_record.py --pilot` (6-episode dry run), `scripts/p2p_record.py` (full campaign), `scripts/p2p_evaluate.py` (evaluation; writes `results/p2p/`).
- **Know (P2P lab numbers, `results/p2p/summary.md`):**
  - EVA-Guard: precision 0.82, recall 0.88, **F1 0.85**, 12 % false positives, **0 false positives on the unseen benign events** (TP 14, FN 2, FP 3, TN 21).
  - B1 (RF alone): precision 0.65, recall 0.94, F1 0.77, 33 % false positives, 50 % on unseen benign events. It flags all 4 victim restarts as attacks.
  - B2 (ML + LLM/RAG): precision 1.00 but recall 0.12, F1 0.22. At the first incident its top hypothesis is never the right attack (0 of 16); it is almost always a benign explanation.
  - Ablations: without counter-proofs F1 0.82 and FP 17 %; without confirmation F1 0.48.
  - EVA-Guard confirms 100 % of P2P DoS and 100 % of restart Eclipses. Detection after 3.1 s, alert after 5.7 s on average.
  - It misses the squat Eclipse at low and medium intensity (it gets the high one).
  - It wrongly confirms 3 of the 4 legitimate tx bursts. Churn, restart, degradation and normal: 0 false alarms.
  - Real attack traces: a restart Eclipse takes 3.8 of 7 slots on average (up to 5.6); a squat takes 1.6 to 3. The DoS multiplies P2P ingress by about 17 and block import time by about 12.
- **Know (overfitting check):**
  - RF per window: F1 1.00 on its training folds, 0.85 on test folds (folds 0.81 to 0.92). The RF memorises its episodes.
  - B1 per episode: F1 1.00 train, 0.77 test (folds 0.73 to 0.80).
  - EVA-Guard per episode: F1 0.90 train, 0.85 test (folds 0.50 to 1.00). FP rate 6 % train, 12 % test. Recall 0.88 on both.
  - So the full system shows no strong overfitting: the evidence check absorbs what the RF memorised.
- **Likely question:** "Why not just use the RF?"
  - In the closed world it is excellent (F1 0.989).
  - In the open world it has 21 % false positives on unseen benign events and 64 % on the indexer backfill.
  - On the P2P lab it is the same story: F1 0.77 and 33 % false positives. It calls every real victim restart an attack.
- **Likely question:** "Is the Eclipse real?"
  - The devp2p part is real: attacker geth nodes take the victim's peer slots over real RLPx connections. A restart Eclipse holds 3.8 of 7 slots on average.
  - The consensus (beacon) half is modeled. Since the Merge a node gets new blocks from its consensus client, not from its execution peers. Our consensus client is a small driver, so during the attack it stops feeding blocks to the victim, as if the attacker also held its beacon peers.
  - Why: without that half, the pilot showed the victim asks its attacker peers for the missing blocks, gets nothing and drops them. Running real consensus clients (Kurtosis) is future work.
  - Everything is measured, not injected: peers, head lag, message counters, relay bytes.
- **Likely question:** "Why a special evidence profile (`lab_p2p`)?"
  - The checks were written for a mainnet node. On our lab chain the normal baseline is about 50 times lower: block import about 3 ms instead of 150 ms, geth CPU about 1 %. An absolute floor hides every effect, so the profile drops the CPU, block-import and probe floors and uses the 99.5 % quantile of normal training episodes instead.
  - The twin assumed tx announcements are about 65 % of normal P2P traffic; on a real network they are already about 78 %. So "one message type dominates" could not separate a flood from normal traffic. The profile replaces it with "abnormal ingress volume at the relay" and "flooded tx pool".
  - The profile was fixed on the 6 pilot episodes only, and frozen before the campaign was evaluated. Nothing was tuned on the 40 test episodes.
- **Likely question:** "40 episodes is small. Can you trust it?"
  - That is why we use 4-fold cross-validation by episode: every episode is tested exactly once, by a model that never saw it.
  - The folds spread from 0.50 to 1.00 F1 for EVA-Guard, so read the numbers as a trend, not a precise value.
  - The trend matches the simulated evaluation and the RPC lab: the evidence check removes false alarms on unseen benign events.
- **Likely question:** "Why does it confirm the legitimate tx bursts?"
  - A legitimate burst looks like a flood: ingress, tx pool and import time all go up. It passes 4 checks from 4 sources.
  - The one check that tells them apart is "one source address dominates the traffic". It correctly fails on a burst (top-source share about 0.25), but a missing proof is neutral: it does not refute.
  - The counter-proof "traffic spread over many sources" only fires below the normal 25 % quantile (0.28), so it rejected only 1 of the 4 bursts.
  - Fix, for future work: make source concentration mandatory for a P2P DoS. We did not apply it: that would be tuning on the test answers. It is reported in rapport sections 9.9 and 11.
- **Likely question:** "Why does it miss the squat Eclipse?"
  - At low and medium intensity the attacker holds only about 2 of 7 slots. The victim keeps enough honest peers, so the peer checks stay normal.
  - Only the Sync evidence (head lag) shows the attack. That is 1 source, and the rule needs 2, so the status stays "insufficient".
  - The "one source is enough" ablation does not help either: these episodes also lack a third proof.
  - At high intensity (6 attacker nodes) it is confirmed.
- **Likely question:** "Is it overfitting?"
  - The RF alone, yes: F1 1.00 on training, 0.85 on test windows.
  - The full system, no strong sign: F1 0.90 on training, 0.85 on test, same recall 0.88. The details are in `results/p2p/summary.md` ("Contrôle du surapprentissage") and `results/p2p/overfit.csv`.

## Person 3 — Agents (slides 4, 7, 8, 9)

- **Files:** `evaguard/llm.py`, `evaguard/rag/`, `evaguard/tools.py`, `evaguard/agents.py`, `results/reports/eclipse_episode15.md`.
- **Know:**
  - RAG: TF-IDF plus direction tokens, top-4. The right document is in the top 4 in 99.4 % of cases.
  - Correlation score: 0.5·LLM + 0.5·RF, halved if the main layer is calm.
  - Confirmation rule: 3 proofs, 2 sources, 0 counter-proofs. Up to 3 retries, 30 s apart.
  - Thresholds come from normal-window quantiles.
  - Episode 15 walkthrough:
    - At 06:00 the evidence is insufficient: 1 source only.
    - At 06:30 the network capture adds a second source, and the attack is confirmed.
- **Likely question:** "Did you use a real LLM?"
  - The main numbers come from the deterministic offline reasoner.
  - Real-LLM check: `qwen2.5:7b` via Ollama on 27 episodes (rapport section 9.7, `results/llm_ollama/check.md`).
    - EVA-Guard decisions are identical: F1 0.941, 0 false positives.
    - qwen is a worse interpreter. It proposes an attack in 51 % of calls on benign episodes; the offline reasoner does so in 6 %.
    - B2 drops from F1 0.857 to 0.625. Its H1 is often right, but its confidence stays under the 0.5 alert threshold.
    - 9.6 % of answers were unusable JSON; the offline fallback took over. Each call takes about 8 s.
  - You can show it live in the dashboard: pick "Backend LLM" in the sidebar. Ollama must be running.
  - The LLM never decides alone; the evidence does.

## Person 4 — Evaluation and demo (slides 10, 11, 12, 14, 20)

- **Files:** `evaguard/evaluation.py`, `evaguard/figures.py`, `dashboard/app.py`, `results/summary.md`.
- **Know:**
  - In the open protocol, EVA-Guard has a 1.1 % FP rate, against 10.9 % for B1 and 12.3 % for B2. F1 is 0.977.
  - Ablation results:
    - Without confirmation, the FP rate rises to 10 %.
    - Without retries, recall falls to 0.61.
    - Without counter-proofs, the FP rate is 2.6× higher.
  - The closed protocol is an honest loss on recall.
- **Demo:** use the dashboard and rehearse it once.
  1. Show the Eclipse episode 15 with the slider.
  2. Show the indexer backfill in episode 209, which is rejected because of the counter-proof.
  3. Show the Résultats tab.
  - Keep the slide figures as a backup.
- **Likely question:** "Is 5 seeds enough?"
  - The tables report mean ± std over 5 seeds.
  - The open-world gap (1.1 % vs 10.9 % FP) is much larger than the spread.
