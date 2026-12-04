> Scénario réel (vérité terrain) : **Dégradation réseau** — intensité — — variante —

# Rapport d'incident EVA-Guard — épisode 162

- **Période** : fenêtres 33–63 (05:30 → 10:40, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Dégradation réseau
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 05:30 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.19 (eclipse) ; score IF=0.64 |
| 05:30 | Interprétation (LLM+RAG) | analyse n°1 | H1=Dégradation réseau (0.78) ; docs RAG : network_degradation, honest_churn, node_restart, eclipse |
| 05:30 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.08 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 06:00 | Interprétation (LLM+RAG) | analyse n°2 | H1=Dégradation réseau (0.83) ; docs RAG : network_degradation, honest_churn, eclipse, p2p_dos |
| 06:00 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.05 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 06:30 | Interprétation (LLM+RAG) | analyse n°3 | H1=Dégradation réseau (0.77) ; docs RAG : network_degradation, honest_churn, eclipse, node_restart |
| 06:30 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.04 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 07:00 | Interprétation (LLM+RAG) | analyse n°4 | H1=Dégradation réseau (0.77) ; docs RAG : network_degradation, honest_churn, eclipse, node_restart |
| 07:00 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.05 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 07:00 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Dégradation réseau |
| 07:00 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.02 | 0.08 | oui | 0.05 |
| Déni de service P2P | 0.00 | 0.01 | oui | 0.00 |
| Inondation RPC | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Dégradation réseau | | | | 0.95 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Dégradation réseau (perte de paquets, latence, panne du fournisseur) » (une anomalie bénigne, confiance 0.77).
- **Dégradation réseau** (0.77) : Correspondance de signature 0.92 ; concordant : dial_failures en hausse (z=+12.0), peer_count en baisse (z=-6.9), peer_churn en hausse (z=+3.7), rpc_rate normal (z=+2.2).
- **Churn honnête des pairs** (0.20) : Correspondance de signature 0.81 ; concordant : peer_churn en hausse (z=+3.7), peer_count en baisse (z=-6.9), p2p_msg_rate normal (z=-2.2), tx_announce_rate normal (z=-2.0) ; discordant : dial_failures normal (z=+12.0).
- **Redémarrage du nœud** (0.02) : Correspondance de signature 0.63 ; concordant : peer_count en baisse (z=-6.9), peer_churn en hausse (z=+3.7), inbound_ratio en baisse (z=-2.5), dial_failures en hausse (z=+12.0) ; discordant : getheaders_rate en hausse (z=-2.1).

## Documents consultés (RAG)

- `network_degradation` (similarité 0.29)
- `honest_churn` (similarité 0.21)
- `eclipse` (similarité 0.17)
- `node_restart` (similarité 0.17)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*

---

# Rapport d'incident EVA-Guard — épisode 162

- **Période** : fenêtres 85–85 (14:10 → 14:20, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Rattrapage d'indexeur
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 14:10 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.00 (p2p_dos) ; score IF=0.51 |
| 14:10 | Interprétation (LLM+RAG) | analyse n°1 | H1=Rattrapage d'indexeur (0.44) ; docs RAG : rpc_flood, node_restart, indexer_backfill, p2p_dos |
| 14:10 | Corrélation | fusion LLM + ML | Inondation RPC score=0.11 ; couches anormales : aucune ; 0 hypothèse(s) à tester |
| 14:40 | Interprétation (LLM+RAG) | analyse n°2 | H1=Rattrapage d'indexeur (0.42) ; docs RAG : rpc_flood, indexer_backfill, node_restart, network_degradation |
| 14:40 | Corrélation | fusion LLM + ML | Inondation RPC score=0.10 ; couches anormales : aucune ; 0 hypothèse(s) à tester |
| 14:40 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Rattrapage d'indexeur |
| 14:40 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Inondation RPC | 0.41 | 0.00 | non | 0.10 |
| Attaque Eclipse | 0.00 | 0.00 | non | 0.00 |
| Déni de service P2P | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Rattrapage d'indexeur | | | | 0.90 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Rattrapage d'un indexeur interne (backfill eth_getLogs) » (une anomalie bénigne, confiance 0.42).
- **Rattrapage d'indexeur** (0.42) : Correspondance de signature 0.52 ; concordant : rpc_error_rate normal (z=+2.6), tcp_conns normal (z=-2.2) ; discordant : rpc_heavy_ratio en hausse (z=-2.8).
- **Inondation RPC** (0.41) : Correspondance de signature 0.52 ; concordant : rpc_error_rate en hausse (z=+2.6), cpu_pct en hausse (z=+2.4), p2p_msg_rate normal (z=-1.3) ; discordant : tcp_conns en hausse (z=-2.2).
- **Dégradation réseau** (0.16) : Correspondance de signature 0.45 ; concordant : rpc_rate normal (z=+1.6), cpu_pct normal (z=+2.4) ; discordant : peer_count en baisse (z=+1.7), peer_churn en hausse (z=-1.2).

## Documents consultés (RAG)

- `rpc_flood` (similarité 0.15)
- `indexer_backfill` (similarité 0.11)
- `node_restart` (similarité 0.11)
- `network_degradation` (similarité 0.09)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*