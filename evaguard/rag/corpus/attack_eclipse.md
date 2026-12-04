# Attaque Eclipse sur un nœud Ethereum (couche P2P devp2p)

ID: eclipse
TYPE: attack
SIGNATURE: inbound_ratio:+:1.0 ; peer_churn:+:0.5 ; tx_announce_rate:-:0.7 ; p2p_msg_rate:-:0.6 ; p2p_ingress_kbps:-:0.5 ; dial_failures:+:0.3 ; rpc_rate:0:0.4 ; rpc_latency_p95_ms:0:0.4 ; cpu_pct:0:0.3 ; peer_count:0:0.3
EVIDENCE: subnet_diversity_low ; subnet_concentration_high ; unknown_peers ; head_lag ; stale_head ; src_ip_concentration
COUNTER: subnet_diversity_normal ; known_peers_normal
MITIGATION: Redémarrer la découverte avec des bootnodes de confiance ; ajouter des pairs statiques et de confiance (--trustedpeers / admin.addTrustedPeer) ; limiter les connexions entrantes par sous-réseau /24 ; réduire --maxpendpeers ; vérifier la tête de chaîne auprès d'un nœud de référence avant toute décision.

## Description

Une attaque Eclipse vise à monopoliser toutes les connexions pair-à-pair d'un nœud
victime. L'attaquant contrôle de nombreuses adresses IP, souvent concentrées dans
quelques sous-réseaux, et remplit les emplacements de pairs entrants puis provoque
le remplacement des pairs honnêtes. Une fois isolé, le nœud ne voit plus que la vue
du réseau choisie par l'attaquant : blocs retenus, transactions filtrées, double
dépense facilitée, ou préparation d'une attaque sur le consensus.

## Indicateurs passifs (flux de supervision)

- Hausse brutale de inbound_ratio : la part de pairs entrants augmente fortement.
- Pic de peer_churn pendant la phase de prise de contrôle (remplacement des pairs).
- Baisse de tx_announce_rate, p2p_msg_rate et p2p_ingress_kbps : l'attaquant
  relaie moins de trafic que des pairs honnêtes.
- peer_count reste souvent normal : l'attaque ne vide pas la table des pairs, elle
  la remplace. C'est ce qui la distingue d'un redémarrage ou d'une dégradation réseau.
- Les métriques RPC et CPU restent normales.

## Preuves de confirmation (observables profonds)

- Audit admin.peers : faible diversité des sous-réseaux (obs_unique_subnet_ratio bas),
  forte concentration sur un sous-réseau (obs_top_subnet_share élevé), forte part de
  pairs inconnus (obs_known_peer_share bas).
- Comparaison avec deux nœuds de référence : retard de tête de chaîne
  (obs_head_lag_blocks) et âge du dernier bloc (obs_block_age_s) qui augmentent.
- Capture de paquets sur le port 30303 : concentration des IP sources.

## Contre-preuves (hypothèse à rejeter)

- Diversité des sous-réseaux normale et pairs majoritairement connus : un churn
  élevé avec des pairs habituels correspond plutôt à un churn honnête.

## Références

Heilman et al., « Eclipse Attacks on Bitcoin's Peer-to-Peer Network » (USENIX
Security 2015) ; Marcus, Heilman, Goldberg, « Low-Resource Eclipse Attacks on
Ethereum's Peer-to-Peer Network » (2018).
