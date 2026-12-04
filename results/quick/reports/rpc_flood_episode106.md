> Scénario réel (vérité terrain) : **Inondation RPC** — intensité medium — variante heavy

# Rapport d'incident EVA-Guard — épisode 106

- **Période** : fenêtres 43–72 (07:10 → 12:10, fenêtres de 10 s)
- **Verdict** : 🚨 **Attaque confirmée — Inondation RPC** à 07:10 (fenêtre 43)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 07:10 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=1.00 (rpc_flood) ; score IF=0.60 |
| 07:10 | Interprétation (LLM+RAG) | analyse n°1 | H1=Inondation RPC (0.97) ; docs RAG : indexer_backfill, rpc_flood, p2p_dos, legit_tx_burst |
| 07:10 | Corrélation | fusion LLM + ML | Inondation RPC score=0.99 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 07:10 | Confirmation | test Inondation RPC | 4 preuves / 2 sources / 0 contre-preuves → confirmée |
| 07:10 | Confirmation | ALERTE | attaque confirmée : Inondation RPC |
| 07:10 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Inondation RPC | 0.97 | 1.00 | oui | 0.99 |
| Déni de service P2P | 0.00 | 0.00 | non | 0.00 |
| Attaque Eclipse | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Rattrapage d'indexeur | | | | 0.01 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Inondation de l'interface JSON-RPC (RPC flooding) » (une attaque, confiance 0.97).
- **Inondation RPC** (0.97) : Correspondance de signature 1.00 ; concordant : rpc_rate en hausse (z=+24.2), rpc_latency_p95_ms en hausse (z=+32.4), rpc_error_rate en hausse (z=+31.2), tcp_conns en hausse (z=+10.5).
- **Rattrapage d'indexeur** (0.02) : Correspondance de signature 0.69 ; concordant : rpc_rate en hausse (z=+24.2), rpc_heavy_ratio en hausse (z=+8.8), rpc_latency_p95_ms en hausse (z=+32.4) ; discordant : rpc_error_rate normal (z=+31.2), tcp_conns normal (z=+10.5).
- **Pic légitime de transactions** (0.00) : Correspondance de signature 0.56 ; concordant : rpc_rate en hausse (z=+24.2), cpu_pct en hausse (z=+3.9), peer_count normal (z=-1.7), getheaders_rate normal (z=-1.6) ; discordant : tx_announce_rate en hausse (z=-0.4), p2p_msg_rate en hausse (z=+1.2).

## Preuves — hypothèse « Inondation RPC » à 07:10 : **confirmée**

4 preuve(s) concordante(s), sources : Journaux du proxy RPC, Sonde RPC externe ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.628 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.659 | < 0.7 | ✔ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.0712 | > 0.03 | ✔ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 212 | > 60 | ✔ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0.1 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 29.8 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.628 | <= 0.338 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.659 | >= 0.87 | ✘ |

## Recommandations (base de connaissances)

- Placer le RPC derrière un reverse proxy avec limitation de débit par client (nginx limit_req)
- bloquer les clients inconnus
- désactiver les méthodes coûteuses exposées publiquement (debug_*, eth_getLogs sans bornes)
- fixer --rpc.gascap et --rpc.evmtimeout
- ne jamais exposer 8545 sans authentification.

## Documents consultés (RAG)

- `indexer_backfill` (similarité 0.28)
- `rpc_flood` (similarité 0.26)
- `p2p_dos` (similarité 0.18)
- `legit_tx_burst` (similarité 0.11)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*