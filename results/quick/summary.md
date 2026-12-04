# Résultats EVA-Guard

Graines : 42 — backend LLM : `offline` — durée : 22 s.
Unité d'évaluation : l'épisode de test (15 min). Moyenne ± écart-type sur les graines.
Données : jumeau numérique simulé d'un nœud geth (voir rapport, section Limites).

## Protocole ouvert (bénins inconnus exclus de l'entraînement ML)

### Comparaison principale

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Précision des alertes | Type correct | Délai détection (s) | Délai alerte (s) | Appels LLM / épisode |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0.947 | 1.000 | 0.973 | 0.043 | 0.100 | 0.947 | 1.000 | 13.5 | 13.5 | 0.00 |
| B1b : ML seul (RF + IF) | 0.514 | 1.000 | 0.679 | 0.729 | 1.000 | 0.478 | 1.000 | 11.5 | 11.5 | 0.00 |
| B2 : ML + LLM/RAG | 0.871 | 1.000 | 0.931 | 0.114 | 0.233 | 0.871 | 1.000 | 11.5 | 25.4 | 2.29 |
| B2b : ML (RF) + LLM/RAG | 0.964 | 1.000 | 0.982 | 0.029 | 0.067 | 0.964 | 1.000 | 13.5 | 25.2 | 0.64 |
| **EVA-Guard (proposition)** | 1.000 | 0.981 | 0.991 | 0.000 | 0.000 | 1.000 | 1.000 | 11.1 | 20.2 | 2.35 |

### Ablation

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Précision des alertes | Type correct | Délai détection (s) | Délai alerte (s) | Appels LLM / épisode |
|---|---|---|---|---|---|---|---|---|---|---|
| **EVA-Guard (proposition)** | 1.000 | 0.981 | 0.991 | 0.000 | 0.000 | 1.000 | 1.000 | 11.1 | 20.2 | 2.35 |
| sans RAG | 1.000 | 0.981 | 0.991 | 0.000 | 0.000 | 1.000 | 1.000 | 11.1 | 20.2 | 2.35 |
| sans corrélation | 0.981 | 0.981 | 0.981 | 0.014 | 0.000 | 0.981 | 1.000 | 11.1 | 21.3 | 2.35 |
| sans confirmation | 0.885 | 1.000 | 0.939 | 0.100 | 0.233 | 0.885 | 1.000 | 11.5 | 14.8 | 2.15 |
| sans contre-preuves | 0.981 | 0.981 | 0.981 | 0.014 | 0.033 | 0.981 | 1.000 | 11.1 | 19.1 | 2.31 |
| k = 2 preuves | 1.000 | 0.981 | 0.991 | 0.000 | 0.000 | 1.000 | 1.000 | 11.1 | 19.1 | 2.33 |
| k = 4 preuves | 1.000 | 0.907 | 0.951 | 0.000 | 0.000 | 1.000 | 1.000 | 11.2 | 27.1 | 2.52 |
| 1 source suffit | 1.000 | 0.981 | 0.991 | 0.000 | 0.000 | 1.000 | 1.000 | 11.1 | 19.6 | 2.34 |
| sans nouvelle tentative | 1.000 | 0.685 | 0.813 | 0.000 | 0.000 | 1.000 | 1.000 | 11.6 | 11.6 | 0.91 |
| H1 seulement | 1.000 | 0.981 | 0.991 | 0.000 | 0.000 | 1.000 | 1.000 | 11.1 | 20.2 | 2.35 |
| détection RF seule (sans IF) | 1.000 | 0.963 | 0.981 | 0.000 | 0.000 | 1.000 | 1.000 | 13.3 | 20.2 | 0.65 |

### Taux d'alerte par scénario

Attaques : taux de détection (plus haut = mieux). Bénins / normal : taux de fausses alertes (plus bas = mieux).

| Méthode | Eclipse | DoS P2P | Inondation RPC | Redémarrage* | Dégradation réseau* | Pic de tx légitime | Rattrapage indexeur* | Churn honnête | Normal |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 100% | 100% | 100% | 0% | 0% | 0% | 30% | 0% | 0% |
| B1b : ML seul (RF + IF) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 5% |
| B2 : ML + LLM/RAG | 100% | 100% | 100% | 0% | 0% | 10% | 70% | 0% | 0% |
| B2b : ML (RF) + LLM/RAG | 100% | 100% | 100% | 0% | 0% | 0% | 20% | 0% | 0% |
| EVA-Guard (proposition) | 94% | 100% | 100% | 0% | 0% | 0% | 0% | 0% | 0% |

### Qualité de l'interprétation

| Méthode | Bon document dans le top-4 RAG | H1 correcte |
|---|---|---|
| EVA-Guard (proposition) | 1.000 | 0.817 |
| sans RAG | — | 0.490 |
