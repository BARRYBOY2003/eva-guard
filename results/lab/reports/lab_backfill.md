<!-- épisode réel n°35 du laboratoire (indexer_backfill) -->

# Rapport d'incident EVA-Guard — épisode 35

- **Période** : fenêtres 15–34 (00:30 → 01:10, fenêtres de 2 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Rattrapage d'indexeur
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:30 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.86 (rpc_flood) ; score IF=0.65 |
| 00:30 | Interprétation (LLM+RAG) | analyse n°1 | H1=Inondation RPC (0.85) ; docs RAG : rpc_flood, indexer_backfill, legit_tx_burst, p2p_dos |
| 00:30 | Corrélation | fusion LLM + ML | Inondation RPC score=0.86 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:30 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:36 | Interprétation (LLM+RAG) | analyse n°2 | H1=Inondation RPC (0.85) ; docs RAG : rpc_flood, indexer_backfill, legit_tx_burst, p2p_dos |
| 00:36 | Corrélation | fusion LLM + ML | Inondation RPC score=0.85 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:36 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:42 | Interprétation (LLM+RAG) | analyse n°3 | H1=Inondation RPC (0.85) ; docs RAG : rpc_flood, indexer_backfill, legit_tx_burst, p2p_dos |
| 00:42 | Corrélation | fusion LLM + ML | Inondation RPC score=0.84 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:42 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:48 | Interprétation (LLM+RAG) | analyse n°4 | H1=Inondation RPC (0.86) ; docs RAG : rpc_flood, indexer_backfill, p2p_dos, legit_tx_burst |
| 00:48 | Corrélation | fusion LLM + ML | Inondation RPC score=0.83 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:48 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:48 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Rattrapage d'indexeur |
| 00:48 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Inondation RPC | 0.86 | 0.81 | oui | 0.83 |
| Déni de service P2P | 0.00 | 0.00 | non | 0.00 |
| Attaque Eclipse | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Rattrapage d'indexeur | | | | 0.16 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Inondation de l'interface JSON-RPC (RPC flooding) » (une attaque, confiance 0.86).
- **Inondation RPC** (0.86) : Correspondance de signature 0.78 ; concordant : rpc_rate en hausse (z=+390.3), rpc_latency_p95_ms en hausse (z=+32.7), tcp_conns en hausse (z=+13.1), cpu_pct en hausse (z=+3.1) ; discordant : rpc_error_rate en hausse (z=-0.5).
- **Rattrapage d'indexeur** (0.13) : Correspondance de signature 0.63 ; concordant : rpc_rate en hausse (z=+390.3), rpc_latency_p95_ms en hausse (z=+32.7), rpc_error_rate normal (z=-0.5) ; discordant : rpc_heavy_ratio en hausse (z=-0.2), tcp_conns normal (z=+13.1).
- **Pic légitime de transactions** (0.01) : Correspondance de signature 0.44 ; concordant : rpc_rate en hausse (z=+390.3), cpu_pct en hausse (z=+3.1), peer_count normal (z=+0.0), getheaders_rate normal (z=+0.0) ; discordant : tx_announce_rate en hausse (z=+0.0), p2p_msg_rate en hausse (z=+0.0), p2p_ingress_kbps en hausse (z=+0.0).

## Preuves — hypothèse « Inondation RPC » à 00:30 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.981 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.000142 | > 0.0386 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 0.625 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 36.2 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.981 | <= 0.275 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | >= 1 | ✔ |

## Preuves — hypothèse « Inondation RPC » à 00:36 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.983 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0386 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 0.706 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 41.8 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.983 | <= 0.275 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | >= 1 | ✔ |

## Preuves — hypothèse « Inondation RPC » à 00:42 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.984 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0.000144 | > 0.0386 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 0.593 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 43.4 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.984 | <= 0.275 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | >= 1 | ✔ |

## Preuves — hypothèse « Inondation RPC » à 00:48 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.983 | > 0.45 | ✔ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | < 0.7 | ✘ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0386 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 0.544 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 41.8 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.983 | <= 0.275 | ✘ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 1 | >= 1 | ✔ |

## Documents consultés (RAG)

- `rpc_flood` (similarité 0.28)
- `indexer_backfill` (similarité 0.24)
- `p2p_dos` (similarité 0.14)
- `legit_tx_burst` (similarité 0.14)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire : nœud geth local).*