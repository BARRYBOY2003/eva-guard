<!-- épisode réel n°38 du laboratoire P2P (node_restart) -->

# Rapport d'incident EVA-Guard — épisode 38

- **Période** : fenêtres 16–21 (00:32 → 00:44, fenêtres de 2 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Churn honnête des pairs
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:32 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.60 (eclipse) ; score IF=0.73 |
| 00:32 | Interprétation (LLM+RAG) | analyse n°1 | H1=Redémarrage du nœud (0.72) ; docs RAG : node_restart, network_degradation, rpc_flood, honest_churn |
| 00:32 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.26 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 00:32 | Confirmation | test Attaque Eclipse | 1 preuves / 1 sources / 2 contre-preuves → réfutée |
| 00:38 | Interprétation (LLM+RAG) | analyse n°2 | H1=Redémarrage du nœud (0.74) ; docs RAG : node_restart, network_degradation, rpc_flood, honest_churn |
| 00:38 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.22 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 00:38 | Confirmation | test Attaque Eclipse | 2 preuves / 2 sources / 2 contre-preuves → réfutée |
| 00:44 | Interprétation (LLM+RAG) | analyse n°3 | H1=Churn honnête des pairs (0.81) ; docs RAG : eclipse, network_degradation, p2p_dos, honest_churn |
| 00:44 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.23 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 00:44 | Confirmation | test Attaque Eclipse | 2 preuves / 2 sources / 2 contre-preuves → réfutée |
| 00:50 | Interprétation (LLM+RAG) | analyse n°4 | H1=Churn honnête des pairs (0.89) ; docs RAG : network_degradation, honest_churn, p2p_dos, node_restart |
| 00:50 | Corrélation | fusion LLM + ML | Attaque Eclipse score=0.14 ; couches anormales : P2P, System ; 0 hypothèse(s) à tester |
| 00:50 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Churn honnête des pairs |
| 00:50 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Attaque Eclipse | 0.00 | 0.28 | oui | 0.14 |
| Déni de service P2P | 0.02 | 0.01 | oui | 0.02 |
| Inondation RPC | 0.00 | 0.00 | non | 0.00 |
| Alternative bénigne : Churn honnête des pairs | | | | 0.84 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Churn honnête des pairs (rotation naturelle du réseau) » (une anomalie bénigne, confiance 0.89).
- **Churn honnête des pairs** (0.89) : Correspondance de signature 0.65 ; concordant : peer_count en baisse (z=-4.0), dial_failures normal (z=+0.0), p2p_msg_rate normal (z=-2.5), tx_announce_rate normal (z=-2.5) ; discordant : peer_churn en hausse (z=-0.4).
- **Dégradation réseau** (0.08) : Correspondance de signature 0.46 ; concordant : peer_count en baisse (z=-4.0), rpc_rate normal (z=+2.4), cpu_pct normal (z=-1.0) ; discordant : dial_failures en hausse (z=+0.0), peer_churn en hausse (z=-0.4).
- **Déni de service P2P** (0.02) : Correspondance de signature 0.33 ; concordant : peer_count en baisse (z=-4.0), rpc_rate normal (z=+2.4) ; discordant : p2p_msg_rate en hausse (z=-2.5), p2p_ingress_kbps en hausse (z=-2.2), cpu_pct en hausse (z=-1.0).

## Preuves — hypothèse « Attaque Eclipse » à 00:32 : **réfutée**

1 preuve(s) concordante(s), sources : Capture réseau :30303 ; 2 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 1 | < 0.75 | ✘ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 0.167 | > 0.333 | ✘ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 1 | < 0.65 | ✘ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 0 | > 3 | ✘ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 3.05 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.6 | > 0.408 | ✔ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 1 | >= 1 | ✔ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 1 | >= 1 | ✔ |

## Preuves — hypothèse « Attaque Eclipse » à 00:38 : **réfutée**

2 preuve(s) concordante(s), sources : Capture réseau :30303, Audit des pairs (admin.peers) ; 2 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 1 | < 0.75 | ✘ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 1 | > 0.333 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 1 | < 0.65 | ✘ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 0 | > 3 | ✘ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 2.62 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 1 | > 0.408 | ✔ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 1 | >= 1 | ✔ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 1 | >= 1 | ✔ |

## Preuves — hypothèse « Attaque Eclipse » à 00:44 : **réfutée**

2 preuve(s) concordante(s), sources : Capture réseau :30303, Audit des pairs (admin.peers) ; 2 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Faible diversité des sous-réseaux des pairs | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 1 | < 0.75 | ✘ |
| preuve | Un sous-réseau concentre les pairs | Audit des pairs (admin.peers) | `obs_top_subnet_share` | 1 | > 0.333 | ✔ |
| preuve | Majorité de pairs inconnus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 1 | < 0.65 | ✘ |
| preuve | Retard de tête de chaîne vs nœuds de référence | Nœuds de référence | `obs_head_lag_blocks` | 0 | > 3 | ✘ |
| preuve | Dernier bloc trop ancien | Nœuds de référence | `obs_block_age_s` | 2.71 | > 24 | ✘ |
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 1 | > 0.408 | ✔ |
| contre-preuve | Diversité des sous-réseaux normale | Audit des pairs (admin.peers) | `obs_unique_subnet_ratio` | 1 | >= 1 | ✔ |
| contre-preuve | Pairs majoritairement connus | Audit des pairs (admin.peers) | `obs_known_peer_share` | 1 | >= 1 | ✔ |

## Documents consultés (RAG)

- `network_degradation` (similarité 0.20)
- `honest_churn` (similarité 0.16)
- `p2p_dos` (similarité 0.12)
- `node_restart` (similarité 0.07)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire P2P : 15 nœuds geth locaux).*