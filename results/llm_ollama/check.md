# Vérification avec un vrai LLM — `ollama` (`qwen2.5:7b`)

Graine 42, protocole open, 3 épisodes de test par scénario : 27 épisodes (9 attaques, 18 négatifs). Mêmes épisodes pour les deux backends. Durée totale : 1429 s.

## Détection (sous-ensemble)

| Backend | Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai alerte (s) | Appels LLM / épisode | H1 correcte |
|---|---|---|---|---|---|---|---|---|---|
| offline | B1 : ML seul | 0,900 | 1,000 | 0,947 | 5,6 % | 11,1 % | 15,6 | 0,00 | — |
| offline | B2 : ML + LLM/RAG | 0,750 | 1,000 | 0,857 | 16,7 % | 22,2 % | 36,7 | 2,85 | 83,3 % |
| offline | EVA-Guard (proposition) | 1,000 | 0,889 | 0,941 | 0,0 % | 0,0 % | 33,8 | 3,04 | 83,3 % |
| ollama | B1 : ML seul | 0,900 | 1,000 | 0,947 | 5,6 % | 11,1 % | 15,6 | 0,00 | — |
| ollama | B2 : ML + LLM/RAG | 0,714 | 0,556 | 0,625 | 11,1 % | 22,2 % | 16,0 | 3,15 | 70,8 % |
| ollama | EVA-Guard (proposition) | 1,000 | 0,889 | 0,941 | 0,0 % | 0,0 % | 33,8 | 3,04 | 70,8 % |

## Appels au LLM

| Mesure | Valeur |
|---|---|
| Appels | 167 |
| Replis sur le raisonneur hors ligne (erreur, JSON invalide) | 16 |
| Latence médiane / 90e centile (s) | 8,3 / 9,9 |
| H1 identique au raisonneur hors ligne | 46,4 % |
| H1 correcte, quand la bonne fiche est récupérée — LLM | 35,9 % (n = 145) |
| H1 correcte, quand la bonne fiche est récupérée — hors ligne | 77,9 % (n = 145) |

### H1 par scénario (appels réussis)

| Scénario | Appels | H1 correcte (LLM) | H1 correcte (hors ligne) | Accord |
|---|---|---|---|---|
| eclipse | 20 | 70,0 % | 55,0 % | 35,0 % |
| honest_churn | 24 | 8,3 % | 100,0 % | 8,3 % |
| indexer_backfill | 11 | 0,0 % | 54,5 % | 45,5 % |
| legit_tx_burst | 24 | 66,7 % | 91,7 % | 75,0 % |
| network_degradation | 28 | 35,7 % | 85,7 % | 35,7 % |
| node_restart | 24 | 0,0 % | 50,0 % | 50,0 % |
| p2p_dos | 8 | 25,0 % | 75,0 % | 50,0 % |
| rpc_flood | 12 | 66,7 % | 66,7 % | 100,0 % |
