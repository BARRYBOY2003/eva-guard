# Résultats EVA-Guard sur le laboratoire P2P réel (Eclipse, DoS P2P)

Données : 40 épisodes réels enregistrés sur un réseau local de 15 nœuds geth 1.17.10-stable (fenêtres de 2 s, 45 fenêtres par épisode). Validation croisée à 4 plis par épisode, protocole ouvert. Durée de l'évaluation : 7 s.
Aucun seuil n'a été ajusté sur ces données : mêmes modèles et même règle de confirmation que l'expérience simulée. L'agent de confirmation utilise le profil de preuves « lab_p2p », figé après le pilote de 6 épisodes (hors campagne) : planchers absolus d'échelle mainnet retirés (CPU, import de bloc, sonde), vérifications de type de message remplacées par le volume entrant capturé et le pool de transactions.

## Comparaison (épisodes de test regroupés)

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai détection (s) | Délai alerte (s) | Appels LLM / épisode | VP / FN / FP / VN |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0.65 | 0.94 | 0.77 | 0.33 | 0.50 | 5.2 | 5.2 | 0.00 | 15 / 1 / 8 / 16 |
| B1b : ML seul (RF + IF) | 0.55 | 1.00 | 0.71 | 0.54 | 0.75 | 4.6 | 4.6 | 0.00 | 16 / 0 / 13 / 11 |
| B2 : ML + LLM/RAG | 1.00 | 0.12 | 0.22 | 0.00 | 0.00 | 2.0 | 11.0 | 2.90 | 2 / 14 / 0 / 24 |
| **EVA-Guard (proposition)** | 0.82 | 0.88 | 0.85 | 0.12 | 0.00 | 3.1 | 5.7 | 1.77 | 14 / 2 / 3 / 21 |
| sans contre-preuves | 0.78 | 0.88 | 0.82 | 0.17 | 0.00 | 3.1 | 5.7 | 1.70 | 14 / 2 / 4 / 20 |
| 1 source suffit | 0.82 | 0.88 | 0.85 | 0.12 | 0.00 | 3.1 | 5.7 | 1.77 | 14 / 2 / 3 / 21 |
| sans confirmation | 1.00 | 0.31 | 0.48 | 0.00 | 0.00 | 2.0 | 8.0 | 2.73 | 5 / 11 / 0 / 24 |

## Taux d'alerte par scénario

Attaque : taux de détection (plus haut = mieux). Bénins et normal : taux de fausses alertes (plus bas = mieux). * = jamais vu à l'entraînement.

| Méthode | Eclipse | DoS P2P | Pic de tx légitime | Rotation des pairs | Redémarrage* | Dégradation réseau* | Normal |
|---|---|---|---|---|---|---|---|
| B1 : ML seul | 100 % | 88 % | 75 % | 0 % | 100 % | 0 % | 12 % |
| B1b : ML seul (RF + IF) | 100 % | 100 % | 100 % | 25 % | 100 % | 50 % | 25 % |
| B2 : ML + LLM/RAG | 12 % | 12 % | 0 % | 0 % | 0 % | 0 % | 0 % |
| EVA-Guard (proposition) | 75 % | 100 % | 75 % | 0 % | 0 % | 0 % | 0 % |
| sans contre-preuves | 75 % | 100 % | 100 % | 0 % | 0 % | 0 % | 0 % |
| 1 source suffit | 75 % | 100 % | 75 % | 0 % | 0 % | 0 % | 0 % |
| sans confirmation | 0 % | 62 % | 0 % | 0 % | 0 % | 0 % | 0 % |

## Détection par type d'attaque et intensité

Intensité : Eclipse = 2 / 4 / 6 nœuds attaquants ; DoS P2P = 200 / 450 / 800 tx/s.

| Méthode | Eclipse par occupation faible | Eclipse par occupation moyenne | Eclipse par occupation forte | Eclipse au redémarrage faible | Eclipse au redémarrage moyenne | Eclipse au redémarrage forte | DoS P2P (inondation de tx) faible | DoS P2P (inondation de tx) moyenne | DoS P2P (inondation de tx) forte |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 50 % | 100 % | 100 % |
| B1b : ML seul (RF + IF) | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |
| B2 : ML + LLM/RAG | 0 % | 0 % | 0 % | 100 % | 0 % | 0 % | 0 % | 0 % | 33 % |
| EVA-Guard (proposition) | 0 % | 0 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |
| sans contre-preuves | 0 % | 0 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |
| 1 source suffit | 0 % | 0 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |
| sans confirmation | 0 % | 0 % | 0 % | 0 % | 0 % | 0 % | 0 % | 67 % | 100 % |

## Preuves réunies par l'agent de confirmation (dernière vérification pendant l'attaque)

Part des épisodes d'attaque testés où la vérification est positive, sur l'hypothèse qui correspond à l'attaque. « mesurable » = part des cas où l'observable existait (pas de pair connecté, nœud arrêté : valeur absente). Une contre-preuve positive réfute l'hypothèse.

### Hypothèse Eclipse

| Vérification — source | Eclipse par occupation (n=4) | Eclipse au redémarrage (n=4) |
|---|---|---|
| head_lag — Sync | 100% | 75% |
| src_ip_concentration — Network | 0% | 25% |
| stale_head — Sync | 50% | 25% |
| subnet_concentration_high — P2P-audit | 50% | 100% |
| subnet_diversity_low — P2P-audit | 25% | 75% |
| unknown_peers — P2P-audit | 50% | 100% |
| known_peers_normal (contre-preuve) — P2P-audit | 0% | 0% |
| subnet_diversity_normal (contre-preuve) — P2P-audit | 0% | 0% |

### Hypothèse DoS P2P

| Vérification — source | DoS P2P (inondation de tx) (n=8) |
|---|---|
| geth_cpu_saturation — System | 88% |
| p2p_ingress_surge — Network | 100% |
| probe_latency — RPC-probe | 0% |
| slow_block_import — Sync | 100% |
| src_ip_concentration — Network | 100% |
| txpool_flood — Mempool | 100% |
| p2p_volume_normal (contre-preuve) — Network | 0% |
| src_ip_spread (contre-preuve) — Network | 0% |

## Mesures réelles par scénario (moyenne sur les fenêtres de l'événement)

| Scénario | épisodes | pairs | part connue | diversité /24 | retard max (blocs) | msg P2P/s | annonces tx/s | entrée (ko/s) | part 1re IP | CPU geth (%) | import bloc (ms) | sonde RPC (ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| eclipse / restart | 4 | 5.65 | 0.33 | 0.51 | 28 | 60.72 | 60.43 | 107.81 | 0.2 | 1.7 | 2.94 | 90.84 |
| eclipse / squat | 4 | 6.51 | 0.67 | 0.82 | 25 | 56.26 | 51.29 | 73.95 | 0.23 | 0.78 | 3 | 1.07 |
| honest_churn | 4 | 3.6 | 1 | 1 | 0 | 36.47 | 34.13 | 47.35 | 0.38 | 0.79 | 3.43 | 1.02 |
| legit_tx_burst | 4 | 4.44 | 1 | 1 | 0 | 486.75 | 472.79 | 638.61 | 0.25 | 4.88 | 18.28 | 1.08 |
| network_degradation | 4 | 4.14 | 1 | 1 | 0 | 41.69 | 39.78 | 53.93 | 0.29 | 0.64 | 3.18 | 1.06 |
| node_restart | 4 | 1.28 | 1 | 1 | 5 | 7.5 | 6.15 | 94.16 | 0.82 | 9.64 | 3.86 | 714.58 |
| normal | 8 | 5.04 | 1 | 1 | 0 | 41.78 | 39.42 | 52.6 | 0.25 | 0.82 | 3.51 | 1.12 |
| p2p_dos | 8 | 5.95 | 0.83 | 1 | 0 | 608.76 | 592.02 | 924.2 | 0.6 | 9.37 | 40.41 | 1.29 |

## Contrôle du surapprentissage

Les mêmes modèles sont aussi évalués sur leurs propres épisodes d'entraînement. Un grand écart entre entraînement et test signale un modèle qui mémorise les ~30 épisodes d'entraînement. « Test, scénarios vus » retire les bénins jamais vus (redémarrage, dégradation réseau), dont l'effet relève du monde ouvert et non du surapprentissage. Diagnostic seulement : rien n'est réajusté.

| Méthode | F1 entraînement | F1 test, scénarios vus | F1 test | F1 test par pli (min – max) | Taux FP entraînement | Taux FP test, scénarios vus | Taux FP test | Rappel entraînement | Rappel test |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 1.00 | 0.86 | 0.77 | 0.73 – 0.80 | 0.00 | 0.25 | 0.33 | 1.00 | 0.94 |
| EVA-Guard (proposition) | 0.90 | 0.85 | 0.85 | 0.50 – 1.00 | 0.06 | 0.19 | 0.12 | 0.88 | 0.88 |

RandomForest, par fenêtre (F1 macro sur les étiquettes normal / eclipse / p2p_dos) : entraînement 1.00, test 0.85 (plis : 0.81 – 0.92).
