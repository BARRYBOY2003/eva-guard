> Scénario réel (vérité terrain) : **Redémarrage du nœud** — intensité — — variante —

# Rapport d'incident EVA-Guard — épisode 136

- **Période** : fenêtres 42–52 (07:00 → 08:50, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Dégradation réseau
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 07:00 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.34 (rpc_flood) ; score IF=0.68 |
| 07:00 | Interprétation (LLM+RAG) | analyse n°1 | H1=Redémarrage du nœud (0.68) ; docs RAG : network_degradation, honest_churn, eclipse, node_restart |
| 07:00 | Corrélation | fusion LLM + ML | Inondation RPC score=0.12 ; couches anormales : P2P, System, RPC ; 0 hypothèse(s) à tester |
| 07:30 | Interprétation (LLM+RAG) | analyse n°2 | H1=Redémarrage du nœud (0.81) ; docs RAG : node_restart, network_degradation, honest_churn, eclipse |
| 07:30 | Corrélation | fusion LLM + ML | Inondation RPC score=0.05 ; couches anormales : P2P, System, RPC ; 0 hypothèse(s) à tester |
| 08:00 | Interprétation (LLM+RAG) | analyse n°3 | H1=Dégradation réseau (0.52) ; docs RAG : network_degradation, eclipse, honest_churn, node_restart |
| 08:00 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.07 ; couches anormales : P2P, System, RPC ; 0 hypothèse(s) à tester |
| 08:30 | Interprétation (LLM+RAG) | analyse n°4 | H1=Dégradation réseau (0.83) ; docs RAG : network_degradation, eclipse, honest_churn, node_restart |
| 08:30 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.07 ; couches anormales : P2P, RPC ; 0 hypothèse(s) à tester |
| 08:30 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Dégradation réseau |
| 08:30 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.03 | 0.10 | oui | 0.07 |
| Déni de service P2P | 0.00 | 0.05 | oui | 0.03 |
| Inondation RPC | 0.00 | 0.04 | oui | 0.02 |
| Alternative bénigne : Dégradation réseau | | | | 0.89 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Dégradation réseau (perte de paquets, latence, panne du fournisseur) » (une anomalie bénigne, confiance 0.83).
- **Dégradation réseau** (0.83) : Correspondance de signature 0.95 ; concordant : dial_failures en hausse (z=+9.7), peer_count en baisse (z=-17.1), peer_churn en hausse (z=+6.9), rpc_rate normal (z=-0.7).
- **Redémarrage du nœud** (0.10) : Correspondance de signature 0.78 ; concordant : peer_count en baisse (z=-17.1), peer_churn en hausse (z=+6.9), inbound_ratio en baisse (z=-2.8), getheaders_rate en hausse (z=+5.2) ; discordant : rpc_error_rate en hausse (z=-1.8).
- **Churn honnête des pairs** (0.03) : Correspondance de signature 0.69 ; concordant : peer_churn en hausse (z=+6.9), peer_count en baisse (z=-17.1), tx_announce_rate normal (z=-3.4) ; discordant : dial_failures normal (z=+9.7).

## Documents consultés (RAG)

- `network_degradation` (similarité 0.23)
- `eclipse` (similarité 0.21)
- `honest_churn` (similarité 0.19)
- `node_restart` (similarité 0.17)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*