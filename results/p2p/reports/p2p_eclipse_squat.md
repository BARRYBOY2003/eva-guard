<!-- épisode réel n°3 du laboratoire P2P (eclipse / squat / high) -->

# Rapport d'incident EVA-Guard — épisode 3

- **Période** : fenêtres 17–38 (00:34 → 01:18, fenêtres de 2 s)
- **Verdict** : 🚨 **Attaque confirmée — Attaque Eclipse** à 00:46 (fenêtre 23)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:34 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.86 (eclipse) ; score IF=0.42 |
| 00:34 | Interprétation (LLM+RAG) | analyse n°1 | H1=Dégradation réseau (0.61) ; docs RAG : network_degradation, node_restart, eclipse, honest_churn |
| 00:34 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.46 ; couches anormales : P2P ; 1 hypothèse(s) à tester |
| 00:34 | Confirmation | test Attaque Eclipse | 1 preuves / 1 sources / 0 contre-preuves → insuffisante |
| 00:40 | Interprétation (LLM+RAG) | analyse n°2 | H1=Pic légitime de transactions (0.37) ; docs RAG : legit_tx_burst, p2p_dos, network_degradation, eclipse |
| 00:40 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.35 ; couches anormales : P2P ; 2 hypothèse(s) à tester |
| 00:40 | Confirmation | test Attaque Eclipse | 1 preuves / 1 sources / 0 contre-preuves → insuffisante |
| 00:40 | Confirmation | test Déni de service P2P | 1 preuves / 1 sources / 1 contre-preuves → réfutée |
| 00:46 | Interprétation (LLM+RAG) | analyse n°3 | H1=Pic légitime de transactions (0.42) ; docs RAG : legit_tx_burst, p2p_dos, network_degradation, eclipse |
| 00:46 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.31 ; couches anormales : P2P ; 1 hypothèse(s) à tester |
| 00:46 | Confirmation | test Attaque Eclipse | 4 preuves / 2 sources / 0 contre-preuves → confirmée |
| 00:46 | Confirmation | ALERTE | attaque confirmée : Attaque Eclipse |
| 00:46 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.02 | 0.60 | oui | 0.31 |
| Déni de service P2P | 0.26 | 0.01 | oui | 0.13 |
| Inondation RPC | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Pic légitime de transactions | | | | 0.56 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Pic légitime de transactions (mint NFT, airdrop, forte volatilité) » (une anomalie bénigne, confiance 0.42).
- **Pic légitime de transactions** (0.42) : Correspondance de signature 0.64 ; concordant : p2p_msg_rate en hausse (z=+2.5), p2p_ingress_kbps en hausse (z=+3.0), peer_count normal (z=+2.1), getheaders_rate normal (z=+0.0) ; discordant : rpc_rate en hausse (z=+0.7).
- **Dégradation réseau** (0.30) : Correspondance de signature 0.61 ; concordant : dial_failures en hausse (z=+1000000.0), rpc_rate normal (z=+0.7), cpu_pct normal (z=+1.5) ; discordant : peer_count en baisse (z=+2.1).
- **Déni de service P2P** (0.26) : Correspondance de signature 0.60 ; concordant : p2p_msg_rate en hausse (z=+2.5), p2p_ingress_kbps en hausse (z=+3.0), rpc_rate normal (z=+0.7) ; discordant : peer_count en baisse (z=+2.1).

## Preuves — hypothèse « Attaque Eclipse » à 00:34 : **insuffisante**

1 preuve(s) concordante(s), sources : Nœuds de référence ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.857 | < 0.75 | ✘ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.286 | > 0.333 | ✘ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.714 | < 0.65 | ✘ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 4.5 | > 3 | ✔ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 9.18 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.261 | > 0.408 | ✘ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.857 | >= 1 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.714 | >= 1 | ✘ |

## Preuves — hypothèse « Attaque Eclipse » à 00:40 : **insuffisante**

1 preuve(s) concordante(s), sources : Nœuds de référence ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.842 | < 0.75 | ✘ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.315 | > 0.333 | ✘ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.685 | < 0.65 | ✘ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 7.5 | > 3 | ✔ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 15.3 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.219 | > 0.408 | ✘ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.842 | >= 1 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.685 | >= 1 | ✘ |

## Preuves — hypothèse « Déni de service P2P » à 00:40 : **réfutée**

1 preuve(s) concordante(s), sources : Pool de transactions du nœud ; 1 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.219 | > 0.408 | ✘ |
| preuve | Volume P2P entrant anormal sur le port 30303 | Capture réseau :30303 | `obs_capture_bytes_in` | 1.71e+04 | > 2.29e+04 | ✘ |
| preuve | Pool de transactions inondé | Pool de transactions du nœud | `obs_txpool_pending` | 220 | > 44.3 | ✔ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 0.975 | > 2.92 | ✘ |
| preuve | Import des blocs ralenti | Nœuds de référence | `obs_block_import_ms` | — | > 7.14 | indisponible |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 1.17 | > 1.66 | ✘ |
| contre-preuve | Trafic P2P réparti sur de nombreuses IP | Capture réseau :30303 | `obs_top_src_ip_share` | 0.219 | <= 0.283 | ✔ |
| contre-preuve | Volume P2P entrant normal (pas d'excès de trafic) | Capture réseau :30303 | `obs_capture_bytes_in` | 1.71e+04 | <= 1.61e+04 | ✘ |

## Preuves — hypothèse « Attaque Eclipse » à 00:46 : **confirmée**

4 preuve(s) concordante(s), sources : Audit des pairs (admin.peers), Nœuds de référence ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.667 | < 0.75 | ✔ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.5 | > 0.333 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.5 | < 0.65 | ✔ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 10.5 | > 3 | ✔ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 21.4 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.255 | > 0.408 | ✘ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 0.667 | >= 1 | ✘ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 0.5 | >= 1 | ✘ |

## Recommandations (base de connaissances)

- Redémarrer la découverte avec des bootnodes de confiance
- ajouter des pairs statiques et de confiance (--trustedpeers / admin.addTrustedPeer)
- limiter les connexions entrantes par sous-réseau /24
- réduire --maxpendpeers
- vérifier la tête de chaîne auprès d'un nœud de référence avant toute décision.

## Documents consultés (RAG)

- `legit_tx_burst` (similarité 0.16)
- `p2p_dos` (similarité 0.16)
- `network_degradation` (similarité 0.15)
- `eclipse` (similarité 0.09)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire P2P : 15 nœuds geth locaux).*