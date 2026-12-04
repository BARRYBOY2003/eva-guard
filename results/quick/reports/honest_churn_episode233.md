> Scénario réel (vérité terrain) : **Churn honnête des pairs** — intensité — — variante —

# Rapport d'incident EVA-Guard — épisode 233

- **Période** : fenêtres 50–68 (08:20 → 11:30, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Churn honnête des pairs
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 08:20 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.04 (p2p_dos) ; score IF=0.52 |
| 08:20 | Interprétation (LLM+RAG) | analyse n°1 | H1=Churn honnête des pairs (0.89) ; docs RAG : honest_churn, network_degradation, p2p_dos, node_restart |
| 08:20 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.02 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 08:50 | Interprétation (LLM+RAG) | analyse n°2 | H1=Churn honnête des pairs (0.96) ; docs RAG : honest_churn, network_degradation, eclipse, p2p_dos |
| 08:50 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.02 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 09:20 | Interprétation (LLM+RAG) | analyse n°3 | H1=Churn honnête des pairs (0.98) ; docs RAG : honest_churn, network_degradation, eclipse, p2p_dos |
| 09:20 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.03 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 09:50 | Interprétation (LLM+RAG) | analyse n°4 | H1=Churn honnête des pairs (0.98) ; docs RAG : honest_churn, network_degradation, p2p_dos, eclipse |
| 09:50 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.03 ; couches anormales : P2P ; 0 hypothèse(s) à tester |
| 09:50 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Churn honnête des pairs |
| 09:50 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.01 | 0.04 | oui | 0.03 |
| Déni de service P2P | 0.01 | 0.01 | oui | 0.01 |
| Inondation RPC | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Churn honnête des pairs | | | | 0.96 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Churn honnête des pairs (rotation naturelle du réseau) » (une anomalie bénigne, confiance 0.98).
- **Churn honnête des pairs** (0.98) : Correspondance de signature 0.93 ; concordant : peer_churn en hausse (z=+9.3), peer_count en baisse (z=-3.4), dial_failures normal (z=-1.7), p2p_msg_rate normal (z=+2.5).
- **Attaque Eclipse** (0.01) : Correspondance de signature 0.57 ; concordant : inbound_ratio en hausse (z=+2.8), peer_churn en hausse (z=+9.3), rpc_rate normal (z=+2.2), rpc_latency_p95_ms normal (z=+2.1) ; discordant : tx_announce_rate en baisse (z=-1.1), p2p_msg_rate en baisse (z=+2.5).
- **Déni de service P2P** (0.01) : Correspondance de signature 0.54 ; concordant : p2p_msg_rate en hausse (z=+2.5), cpu_pct en hausse (z=+2.7), peer_count en baisse (z=-3.4), rpc_rate normal (z=+2.2) ; discordant : p2p_ingress_kbps en hausse (z=-2.3), tcp_conns en hausse (z=+0.6).

## Documents consultés (RAG)

- `honest_churn` (similarité 0.26)
- `network_degradation` (similarité 0.22)
- `p2p_dos` (similarité 0.16)
- `eclipse` (similarité 0.15)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*