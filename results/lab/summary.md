# Résultats EVA-Guard sur le laboratoire réel

Données : 36 épisodes réels enregistrés sur un nœud geth 1.17.10-stable local (fenêtres de 2 s, 40 fenêtres par épisode). Validation croisée à 4 plis par épisode, protocole ouvert. Durée de l'évaluation : 4 s.
Aucun seuil n'a été ajusté sur ces données : mêmes modèles, mêmes planchers, même règle de confirmation que l'expérience simulée.

## Comparaison (épisodes de test regroupés)

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai détection (s) | Délai alerte (s) | Appels LLM / épisode | VP / FN / FP / VN |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0.75 | 1.00 | 0.86 | 0.17 | 0.30 | 2.0 | 2.0 | 0.00 | 12 / 0 / 4 / 20 |
| B1b : ML seul (RF + IF) | 0.48 | 1.00 | 0.65 | 0.54 | 1.00 | 1.8 | 1.8 | 0.00 | 12 / 0 / 13 / 11 |
| B2 : ML + LLM/RAG | 0.35 | 0.58 | 0.44 | 0.54 | 1.00 | 1.7 | 1.7 | 1.11 | 7 / 5 / 13 / 11 |
| **EVA-Guard (proposition)** | 1.00 | 0.33 | 0.50 | 0.00 | 0.00 | 2.0 | 2.0 | 2.17 | 4 / 8 / 0 / 24 |
| sans contre-preuves | 0.44 | 0.33 | 0.38 | 0.21 | 0.50 | 2.0 | 2.0 | 1.83 | 4 / 8 / 5 / 19 |
| 1 source suffit | 1.00 | 0.33 | 0.50 | 0.00 | 0.00 | 2.0 | 2.0 | 2.17 | 4 / 8 / 0 / 24 |
| sans confirmation | 0.52 | 1.00 | 0.69 | 0.46 | 0.90 | 1.8 | 2.3 | 0.78 | 12 / 0 / 11 / 13 |

## Taux d'alerte par scénario

Attaque : taux de détection (plus haut = mieux). Bénins et normal : taux de fausses alertes (plus bas = mieux). * = jamais vu à l'entraînement.

| Méthode | Inondation RPC | Pic de tx légitime | Rattrapage indexeur* | Redémarrage* | Normal |
|---|---|---|---|---|---|
| B1 : ML seul | 100% | 20% | 60% | 0% | 0% |
| B1b : ML seul (RF + IF) | 100% | 40% | 100% | 100% | 11% |
| B2 : ML + LLM/RAG | 58% | 40% | 100% | 100% | 11% |
| EVA-Guard (proposition) | 33% | 0% | 0% | 0% | 0% |
| sans contre-preuves | 33% | 0% | 0% | 100% | 0% |
| 1 source suffit | 33% | 0% | 0% | 0% | 0% |
| sans confirmation | 100% | 40% | 80% | 100% | 0% |

## Détection de l'inondation RPC par type et intensité

| Méthode | lourde faible | lourde moyenne | lourde forte | légère faible | légère moyenne | légère forte | distribuée faible | distribuée moyenne | distribuée forte |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| B1b : ML seul (RF + IF) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| B2 : ML + LLM/RAG | 0% | 50% | 0% | 100% | 100% | 100% | 100% | 100% | 100% |
| EVA-Guard (proposition) | 0% | 100% | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| sans contre-preuves | 0% | 100% | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| 1 source suffit | 0% | 100% | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| sans confirmation | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |

## Preuves réunies par l'agent de confirmation (inondations, dernière vérification pendant l'événement)

Part des épisodes testés où la vérification est positive. Une contre-preuve positive réfute l'hypothèse.

| Vérification | lourde (eth_call / getLogs) (n=6) | légère (appels simples) (n=3) | distribuée (16 adresses) (n=3) |
|---|---|---|---|
| geth_cpu_saturation | 67% | 0% | 0% |
| probe_failures | 0% | 0% | 0% |
| probe_latency | 0% | 0% | 0% |
| rpc_client_concentration | 100% | 100% | 0% |
| rpc_errors | 0% | 0% | 0% |
| rpc_unknown_clients | 100% | 100% | 100% |
| rpc_clients_known (contre-preuve) | 0% | 0% | 0% |
| rpc_clients_spread (contre-preuve) | 0% | 0% | 100% |

## Mesures réelles par scénario (fenêtres de l'événement)

| Scénario | épisodes | req/s | p95 (ms) | erreurs | part du 1er client | part connue | sonde (ms) | CPU geth (%) |
|---|---|---|---|---|---|---|---|---|
| indexer_backfill | 5 | 1208.53 | 4.98 | 0 | 0.978 | 1 | 0.781 | 29.477 |
| legit_tx_burst | 5 | 62.231 | 1.909 | 0.001 | 0.349 | 1 | 1.215 | 1.24 |
| node_restart | 5 | 14.983 | 1129.72 | 0.237 | 0.276 | 1 | 572.894 | 4.557 |
| normal | 9 | 23.833 | 1.527 | 0.005 | 0.249 | 1 | 1.163 | 0.45 |
| rpc_flood / distributed | 3 | 3539.63 | 2.805 | 0 | 0.063 | 0.006 | 2.185 | 15.908 |
| rpc_flood / heavy | 6 | 68.629 | 163.422 | 0.002 | 0.654 | 0.346 | 5.432 | 75.819 |
| rpc_flood / light | 3 | 2417.23 | 1.174 | 0 | 0.988 | 0.012 | 1.076 | 12.393 |
