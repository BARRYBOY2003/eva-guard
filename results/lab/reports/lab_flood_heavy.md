<!-- épisode réel n°16 du laboratoire (rpc_flood / heavy / high) -->

# Rapport d'incident EVA-Guard — épisode 16

- **Période** : fenêtres 14–31 (00:28 → 01:04, fenêtres de 2 s)
- **Verdict** : 🚨 **Attaque confirmée — Inondation RPC** à 00:28 (fenêtre 14)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:28 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.99 (rpc_flood) ; score IF=0.70 |
| 00:28 | Interprétation (LLM+RAG) | analyse n°1 | H1=Rattrapage d'indexeur (0.66) ; docs RAG : indexer_backfill, rpc_flood, p2p_dos, legit_tx_burst |
| 00:28 | Corrélation | fusion LLM + ML | Inondation RPC score=0.66 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:28 | Confirmation | test Inondation RPC | 3 preuves / 2 sources / 0 contre-preuves → confirmée |
| 00:28 | Confirmation | ALERTE | attaque confirmée : Inondation RPC |
| 00:28 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Inondation RPC | 0.33 | 0.99 | oui | 0.66 |
| Déni de service P2P | 0.00 | 0.00 | non | 0.00 |
| Attaque Eclipse | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Rattrapage d'indexeur | | | | 0.34 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Rattrapage d'un indexeur interne (backfill eth_getLogs) » (une anomalie bénigne, confiance 0.66).
- **Rattrapage d'indexeur** (0.66) : Correspondance de signature 0.85 ; concordant : rpc_rate en hausse (z=+12.1), rpc_heavy_ratio en hausse (z=+11.1), rpc_latency_p95_ms en hausse (z=+1703.3), rpc_error_rate normal (z=-0.5) ; discordant : tcp_conns normal (z=+34.4).
- **Inondation RPC** (0.33) : Correspondance de signature 0.79 ; concordant : rpc_rate en hausse (z=+12.1), rpc_latency_p95_ms en hausse (z=+1703.3), tcp_conns en hausse (z=+34.4), cpu_pct en hausse (z=+3.6) ; discordant : rpc_error_rate en hausse (z=-0.5).
- **Pic légitime de transactions** (0.00) : Correspondance de signature 0.45 ; concordant : rpc_rate en hausse (z=+12.1), cpu_pct en hausse (z=+3.6), peer_count normal (z=+0.0), getheaders_rate normal (z=+0.0) ; discordant : tx_announce_rate en hausse (z=+0.0), p2p_msg_rate en hausse (z=+0.0), p2p_ingress_kbps en hausse (z=+0.0).

## Preuves — hypothèse « Inondation RPC » à 00:28 : **confirmée**

3 preuve(s) concordante(s), sources : Journaux du proxy RPC, Inspection du processus geth ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.724 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.276 | < 0.7 | ✔ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0386 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 10.3 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 82.7 | > 50 | ✔ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.724 | <= 0.275 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.276 | >= 1 | ✘ |

## Recommandations (base de connaissances)

- Placer le RPC derrière un reverse proxy avec limitation de débit par client (nginx limit_req)
- bloquer les clients inconnus
- désactiver les méthodes coûteuses exposées publiquement (debug_*, eth_getLogs sans bornes)
- fixer --rpc.gascap et --rpc.evmtimeout
- ne jamais exposer 8545 sans authentification.

## Documents consultés (RAG)

- `indexer_backfill` (similarité 0.32)
- `rpc_flood` (similarité 0.24)
- `p2p_dos` (similarité 0.14)
- `legit_tx_burst` (similarité 0.12)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire : nœud geth local).*