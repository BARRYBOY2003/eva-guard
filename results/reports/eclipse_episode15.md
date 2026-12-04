> Scénario réel (vérité terrain) : **Attaque Eclipse** — intensité medium — variante distributed

# Rapport d'incident EVA-Guard — épisode 15

- **Période** : fenêtres 36–57 (06:00 → 09:40, fenêtres de 10 s)
- **Verdict** : 🚨 **Attaque confirmée — Attaque Eclipse** à 06:30 (fenêtre 39)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 06:00 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.91 (eclipse) ; score IF=0.54 |
| 06:00 | Interprétation (LLM+RAG) | analyse n°1 | H1=Churn honnête des pairs (0.83) ; docs RAG : honest_churn, eclipse, network_degradation, node_restart |
| 06:00 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.53 ; couches anormales : P2P ; 1 hypothèse(s) à tester |
| 06:00 | Confirmation | test Attaque Eclipse | 3 preuves / 1 sources / 0 contre-preuves → insuffisante |
| 06:30 | Interprétation (LLM+RAG) | analyse n°2 | H1=Attaque Eclipse (0.53) ; docs RAG : network_degradation, honest_churn, eclipse, node_restart |
| 06:30 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.73 ; couches anormales : P2P ; 1 hypothèse(s) à tester |
| 06:30 | Confirmation | test Attaque Eclipse | 4 preuves / 2 sources / 0 contre-preuves → confirmée |
| 06:30 | Confirmation | ALERTE | attaque confirmée : Attaque Eclipse |
| 06:30 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.53 | 0.93 | oui | 0.73 |
| Déni de service P2P | 0.00 | 0.00 | oui | 0.00 |
| Inondation RPC | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Churn honnête des pairs | | | | 0.27 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Attaque Eclipse sur un nœud Ethereum (couche P2P devp2p) » (une attaque, confiance 0.53).
- **Attaque Eclipse** (0.53) : Correspondance de signature 0.83 ; concordant : inbound_ratio en hausse (z=+6.6), peer_churn en hausse (z=+6.2), rpc_rate normal (z=+1.4), rpc_latency_p95_ms normal (z=+1.5).
- **Churn honnête des pairs** (0.42) : Correspondance de signature 0.81 ; concordant : peer_churn en hausse (z=+6.2), dial_failures normal (z=+2.9), p2p_msg_rate normal (z=-2.0), tx_announce_rate normal (z=-2.4) ; discordant : peer_count en baisse (z=+1.7).
- **Dégradation réseau** (0.05) : Correspondance de signature 0.63 ; concordant : dial_failures en hausse (z=+2.9), peer_churn en hausse (z=+6.2), rpc_rate normal (z=+1.4), cpu_pct normal (z=-1.7) ; discordant : peer_count en baisse (z=+1.7).

## Preuves — hypothèse « Attaque Eclipse » à 06:00 : **insuffisante**

3 preuve(s) concordante(s), sources : Audit des pairs (admin.peers) ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.74 | < 0.75 | ✔ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.16 | > 0.15 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.61 | < 0.65 | ✔ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 0 | > 3 | ✘ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 6.23 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.136 | > 0.15 | ✘ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.74 | >= 0.878 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.61 | >= 0.826 | ✘ |

## Preuves — hypothèse « Attaque Eclipse » à 06:30 : **confirmée**

4 preuve(s) concordante(s), sources : Capture réseau :30303, Audit des pairs (admin.peers) ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.595 | < 0.75 | ✔ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.278 | > 0.15 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.329 | < 0.65 | ✔ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 0 | > 3 | ✘ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 6.02 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.255 | > 0.15 | ✔ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.595 | >= 0.878 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.329 | >= 0.826 | ✘ |

## Recommandations (base de connaissances)

- Redémarrer la découverte avec des bootnodes de confiance
- ajouter des pairs statiques et de confiance (--trustedpeers / admin.addTrustedPeer)
- limiter les connexions entrantes par sous-réseau /24
- réduire --maxpendpeers
- vérifier la tête de chaîne auprès d'un nœud de référence avant toute décision.

## Documents consultés (RAG)

- `network_degradation` (similarité 0.22)
- `honest_churn` (similarité 0.20)
- `eclipse` (similarité 0.17)
- `node_restart` (similarité 0.13)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*