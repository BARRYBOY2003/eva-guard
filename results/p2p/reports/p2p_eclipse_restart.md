<!-- épisode réel n°14 du laboratoire P2P (eclipse / restart / high) -->

# Rapport d'incident EVA-Guard — épisode 14

- **Période** : fenêtres 13–42 (00:26 → 01:26, fenêtres de 2 s)
- **Verdict** : 🚨 **Attaque confirmée — Attaque Eclipse** à 00:32 (fenêtre 16)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:26 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.80 (eclipse) ; score IF=0.74 |
| 00:26 | Interprétation (LLM+RAG) | analyse n°1 | H1=Churn honnête des pairs (0.87) ; docs RAG : network_degradation, rpc_flood, p2p_dos, honest_churn |
| 00:26 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.40 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 00:26 | Confirmation | test Attaque Eclipse | 2 preuves / 1 sources / 0 contre-preuves → insuffisante |
| 00:32 | Interprétation (LLM+RAG) | analyse n°2 | H1=Pic légitime de transactions (0.82) ; docs RAG : legit_tx_burst, network_degradation, p2p_dos, rpc_flood |
| 00:32 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.40 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 00:32 | Confirmation | test Attaque Eclipse | 4 preuves / 2 sources / 0 contre-preuves → confirmée |
| 00:32 | Confirmation | ALERTE | attaque confirmée : Attaque Eclipse |
| 00:32 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.00 | 0.80 | oui | 0.40 |
| Inondation RPC | 0.11 | 0.00 | oui | 0.06 |
| Déni de service P2P | 0.06 | 0.04 | oui | 0.05 |
| Alternative bénigne : Pic légitime de transactions | | | | 0.50 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Pic légitime de transactions (mint NFT, airdrop, forte volatilité) » (une anomalie bénigne, confiance 0.82).
- **Pic légitime de transactions** (0.82) : Correspondance de signature 0.86 ; concordant : tx_announce_rate en hausse (z=+4.4), p2p_msg_rate en hausse (z=+4.0), p2p_ingress_kbps en hausse (z=+8.1), rpc_rate en hausse (z=+3.8).
- **Inondation RPC** (0.11) : Correspondance de signature 0.70 ; concordant : rpc_rate en hausse (z=+3.8), rpc_latency_p95_ms en hausse (z=+8080.7), rpc_error_rate en hausse (z=+92.8) ; discordant : tcp_conns en hausse (z=-18.7).
- **Déni de service P2P** (0.06) : Correspondance de signature 0.64 ; concordant : p2p_msg_rate en hausse (z=+4.0), p2p_ingress_kbps en hausse (z=+8.1), peer_count en baisse (z=-3.1) ; discordant : tcp_conns en hausse (z=-18.7).

## Preuves — hypothèse « Attaque Eclipse » à 00:26 : **insuffisante**

2 preuve(s) concordante(s), sources : Audit des pairs (admin.peers) ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.75 | < 0.75 | ✘ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.6 | > 0.333 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.5 | < 0.65 | ✔ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 1.5 | > 3 | ✘ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 1.34 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.269 | > 0.408 | ✘ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.75 | >= 1 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.5 | >= 1 | ✘ |

## Preuves — hypothèse « Attaque Eclipse » à 00:32 : **confirmée**

4 preuve(s) concordante(s), sources : Audit des pairs (admin.peers), Nœuds de référence ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.271 | < 0.75 | ✔ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.875 | > 0.333 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.125 | < 0.65 | ✔ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 3.5 | > 3 | ✔ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 9.45 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.157 | > 0.408 | ✘ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.271 | >= 1 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.125 | >= 1 | ✘ |

## Recommandations (base de connaissances)

- Redémarrer la découverte avec des bootnodes de confiance
- ajouter des pairs statiques et de confiance (--trustedpeers / admin.addTrustedPeer)
- limiter les connexions entrantes par sous-réseau /24
- réduire --maxpendpeers
- vérifier la tête de chaîne auprès d'un nœud de référence avant toute décision.

## Documents consultés (RAG)

- `legit_tx_burst` (similarité 0.18)
- `network_degradation` (similarité 0.17)
- `p2p_dos` (similarité 0.17)
- `rpc_flood` (similarité 0.16)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire P2P : 15 nœuds geth locaux).*