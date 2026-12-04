> Scénario réel (vérité terrain) : **Comportement normal** — intensité — — variante —

# Rapport d'incident EVA-Guard — épisode 297

- **Période** : fenêtres 89–89 (14:50 → 15:00, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Churn honnête des pairs
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 14:50 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.01 (eclipse) ; score IF=0.53 |
| 14:50 | Interprétation (LLM+RAG) | analyse n°1 | H1=Churn honnête des pairs (0.97) ; docs RAG : honest_churn, network_degradation, node_restart, eclipse |
| 14:50 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.01 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 14:50 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Churn honnête des pairs |
| 14:50 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.02 | 0.01 | oui | 0.01 |
| Inondation RPC | 0.00 | 0.00 | non | 0.00 |
| Déni de service P2P | 0.00 | 0.00 | oui | 0.00 |
| Alternative bénigne : Churn honnête des pairs | | | | 0.98 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Churn honnête des pairs (rotation naturelle du réseau) » (une anomalie bénigne, confiance 0.97).
- **Churn honnête des pairs** (0.97) : Correspondance de signature 0.78 ; concordant : peer_churn en hausse (z=+3.7), dial_failures normal (z=-1.2), p2p_msg_rate normal (z=-1.6), tx_announce_rate normal (z=+0.5) ; discordant : peer_count en baisse (z=+0.9).
- **Attaque Eclipse** (0.02) : Correspondance de signature 0.47 ; concordant : peer_churn en hausse (z=+3.7), rpc_rate normal (z=+0.7), rpc_latency_p95_ms normal (z=-1.8) ; discordant : inbound_ratio en hausse (z=+1.1), tx_announce_rate en baisse (z=+0.5), p2p_ingress_kbps en baisse (z=+0.5).
- **Dégradation réseau** (0.01) : Correspondance de signature 0.41 ; concordant : peer_churn en hausse (z=+3.7), rpc_rate normal (z=+0.7), cpu_pct normal (z=+2.0) ; discordant : dial_failures en hausse (z=-1.2), peer_count en baisse (z=+0.9).

## Documents consultés (RAG)

- `honest_churn` (similarité 0.19)
- `network_degradation` (similarité 0.14)
- `node_restart` (similarité 0.11)
- `eclipse` (similarité 0.10)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*