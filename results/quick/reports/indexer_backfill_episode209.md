> Scénario réel (vérité terrain) : **Rattrapage d'indexeur** — intensité — — variante known-client

# Rapport d'incident EVA-Guard — épisode 209

- **Période** : fenêtres 49–82 (08:10 → 13:50, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Rattrapage d'indexeur
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 08:10 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.48 (rpc_flood) ; score IF=0.56 |
| 08:10 | Interprétation (LLM+RAG) | analyse n°1 | H1=Rattrapage d'indexeur (0.86) ; docs RAG : indexer_backfill, rpc_flood, legit_tx_burst, p2p_dos |
| 08:10 | Corrélation | fusion LLM + ML | Inondation RPC score=0.30 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 08:10 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 08:40 | Interprétation (LLM+RAG) | analyse n°2 | H1=Rattrapage d'indexeur (0.65) ; docs RAG : indexer_backfill, rpc_flood, legit_tx_burst, p2p_dos |
| 08:40 | Corrélation | fusion LLM + ML | Inondation RPC score=0.40 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 08:40 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 09:10 | Interprétation (LLM+RAG) | analyse n°3 | H1=Rattrapage d'indexeur (0.56) ; docs RAG : indexer_backfill, rpc_flood, legit_tx_burst, p2p_dos |
| 09:10 | Corrélation | fusion LLM + ML | Inondation RPC score=0.43 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 09:10 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 09:40 | Interprétation (LLM+RAG) | analyse n°4 | H1=Rattrapage d'indexeur (0.59) ; docs RAG : indexer_backfill, rpc_flood, legit_tx_burst, p2p_dos |
| 09:40 | Corrélation | fusion LLM + ML | Inondation RPC score=0.40 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 09:40 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 09:40 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Rattrapage d'indexeur |
| 09:40 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Inondation RPC | 0.40 | 0.40 | oui | 0.40 |
| Déni de service P2P | 0.00 | 0.01 | non | 0.00 |
| Attaque Eclipse | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Rattrapage d'indexeur | | | | 0.60 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Rattrapage d'un indexeur interne (backfill eth_getLogs) » (une anomalie bénigne, confiance 0.59).
- **Rattrapage d'indexeur** (0.59) : Correspondance de signature 0.92 ; concordant : rpc_rate en hausse (z=+31.9), rpc_heavy_ratio en hausse (z=+21.7), rpc_latency_p95_ms en hausse (z=+16.1), tcp_conns normal (z=+1.7).
- **Inondation RPC** (0.40) : Correspondance de signature 0.89 ; concordant : rpc_rate en hausse (z=+31.9), rpc_latency_p95_ms en hausse (z=+16.1), rpc_error_rate en hausse (z=+3.7), cpu_pct en hausse (z=+3.6).
- **Pic légitime de transactions** (0.01) : Correspondance de signature 0.62 ; concordant : tx_announce_rate en hausse (z=+2.5), rpc_rate en hausse (z=+31.9), cpu_pct en hausse (z=+3.6), peer_count normal (z=-0.9) ; discordant : p2p_msg_rate en hausse (z=-2.1), p2p_ingress_kbps en hausse (z=-2.5).

## Preuves — hypothèse « Inondation RPC » à 08:10 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.889 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.953 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.0135 | > 0.03 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 49.1 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0.025 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 32 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.889 | <= 0.338 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.953 | >= 0.87 | ✔ |

## Preuves — hypothèse « Inondation RPC » à 08:40 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.962 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.92 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.0137 | > 0.03 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 51.3 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 36.3 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.962 | <= 0.338 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.92 | >= 0.87 | ✔ |

## Preuves — hypothèse « Inondation RPC » à 09:10 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.834 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.92 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.015 | > 0.03 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 59.5 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 31 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.834 | <= 0.338 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.92 | >= 0.87 | ✔ |

## Preuves — hypothèse « Inondation RPC » à 09:40 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.805 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.928 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.0106 | > 0.03 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 56.6 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 30.3 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.805 | <= 0.338 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.928 | >= 0.87 | ✔ |

## Documents consultés (RAG)

- `indexer_backfill` (similarité 0.32)
- `rpc_flood` (similarité 0.25)
- `legit_tx_burst` (similarité 0.11)
- `p2p_dos` (similarité 0.11)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*