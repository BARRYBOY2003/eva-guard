<!-- épisode réel n°24 du laboratoire (rpc_flood / distributed / high) -->

# Rapport d'incident EVA-Guard — épisode 24

- **Période** : fenêtres 17–28 (00:34 → 00:58, fenêtres de 2 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Rattrapage d'indexeur
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:34 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.95 (rpc_flood) ; score IF=0.67 |
| 00:34 | Interprétation (LLM+RAG) | analyse n°1 | H1=Inondation RPC (0.86) ; docs RAG : indexer_backfill, rpc_flood, p2p_dos, legit_tx_burst |
| 00:34 | Corrélation | fusion LLM + ML | Inondation RPC score=0.90 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:34 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:40 | Interprétation (LLM+RAG) | analyse n°2 | H1=Inondation RPC (0.86) ; docs RAG : indexer_backfill, rpc_flood, p2p_dos, legit_tx_burst |
| 00:40 | Corrélation | fusion LLM + ML | Inondation RPC score=0.91 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:40 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:46 | Interprétation (LLM+RAG) | analyse n°3 | H1=Inondation RPC (0.86) ; docs RAG : indexer_backfill, rpc_flood, p2p_dos, legit_tx_burst |
| 00:46 | Corrélation | fusion LLM + ML | Inondation RPC score=0.90 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:46 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:52 | Interprétation (LLM+RAG) | analyse n°4 | H1=Inondation RPC (0.86) ; docs RAG : indexer_backfill, rpc_flood, p2p_dos, legit_tx_burst |
| 00:52 | Corrélation | fusion LLM + ML | Inondation RPC score=0.90 ; couches anormales : System, RPC ; 1 hypothèse(s) à tester |
| 00:52 | Confirmation | test Inondation RPC | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:52 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Rattrapage d'indexeur |
| 00:52 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Inondation RPC | 0.86 | 0.94 | oui | 0.90 |
| Déni de service P2P | 0.00 | 0.00 | non | 0.00 |
| Attaque Eclipse | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Rattrapage d'indexeur | | | | 0.10 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Inondation de l'interface JSON-RPC (RPC flooding) » (une attaque, confiance 0.86).
- **Inondation RPC** (0.86) : Correspondance de signature 0.80 ; concordant : rpc_rate en hausse (z=+766.9), rpc_latency_p95_ms en hausse (z=+19.9), tcp_conns en hausse (z=+210.2), cpu_pct en hausse (z=+5.0) ; discordant : rpc_error_rate en hausse (z=-0.5).
- **Rattrapage d'indexeur** (0.13) : Correspondance de signature 0.65 ; concordant : rpc_rate en hausse (z=+766.9), rpc_latency_p95_ms en hausse (z=+19.9), rpc_error_rate normal (z=-0.5) ; discordant : rpc_heavy_ratio en hausse (z=-3.3), tcp_conns normal (z=+210.2).
- **Pic légitime de transactions** (0.01) : Correspondance de signature 0.46 ; concordant : rpc_rate en hausse (z=+766.9), cpu_pct en hausse (z=+5.0), peer_count normal (z=+0.0), getheaders_rate normal (z=+0.0) ; discordant : tx_announce_rate en hausse (z=+0.0), p2p_msg_rate en hausse (z=+0.0), p2p_ingress_kbps en hausse (z=+0.0).

## Preuves — hypothèse « Inondation RPC » à 00:34 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0639 | > 0.45 | ✘ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.0082 | < 0.7 | ✔ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0375 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 3.07 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 12.3 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0639 | <= 0.269 | ✔ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.0082 | >= 1 | ✘ |

## Preuves — hypothèse « Inondation RPC » à 00:40 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0624 | > 0.45 | ✘ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.00754 | < 0.7 | ✔ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0375 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 3.16 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 17.7 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0624 | <= 0.269 | ✔ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.00754 | >= 1 | ✘ |

## Preuves — hypothèse « Inondation RPC » à 00:46 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0623 | > 0.45 | ✘ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.00765 | < 0.7 | ✔ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0375 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 2.55 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 12.5 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0623 | <= 0.269 | ✔ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.00765 | >= 1 | ✘ |

## Preuves — hypothèse « Inondation RPC » à 00:52 : **réfutée**

1 preuve(s) concordante(s), sources : Journaux du proxy RPC ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Un client RPC domine les requêtes | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0622 | > 0.45 | ✘ |
| preuve | Requêtes RPC venant de clients inconnus | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.00667 | < 0.7 | ✔ |
| preuve | Taux d'erreurs RPC élevé dans les journaux du proxy | Journaux du proxy RPC | `obs_rpc_error_rate` | 0 | > 0.0375 | ✘ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 3.59 | > 60 | ✘ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 16.7 | > 50 | ✘ |
| contre-preuve | Requêtes RPC réparties entre clients | Journaux du proxy RPC | `obs_rpc_top_client_share` | 0.0622 | <= 0.269 | ✔ |
| contre-preuve | Clients RPC connus et autorisés | Journaux du proxy RPC | `obs_rpc_known_client_share` | 0.00667 | >= 1 | ✘ |

## Documents consultés (RAG)

- `indexer_backfill` (similarité 0.25)
- `rpc_flood` (similarité 0.25)
- `p2p_dos` (similarité 0.16)
- `legit_tx_burst` (similarité 0.13)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire : nœud geth local).*