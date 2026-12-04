# Pic légitime de transactions (mint NFT, airdrop, forte volatilité)

ID: legit_tx_burst
TYPE: benign
SIGNATURE: tx_announce_rate:+:1.0 ; p2p_msg_rate:+:0.8 ; p2p_ingress_kbps:+:0.6 ; rpc_rate:+:0.7 ; cpu_pct:+:0.4 ; peer_count:0:0.7 ; getheaders_rate:0:0.4 ; tcp_conns:0:0.2
EVIDENCE: src_ip_spread ; known_peers_normal
COUNTER: src_ip_concentration ; probe_failures
MITIGATION: Aucune action de sécurité. Surveiller la taille du txpool et la marge CPU ; envisager d'augmenter les ressources si les pics deviennent fréquents.

## Description

Lors d'un événement très populaire (mint NFT, airdrop, forte volatilité de marché),
le volume de transactions du réseau entier augmente. Tous les pairs annoncent
davantage de transactions et les applications envoient plus de requêtes RPC.

## Indicateurs passifs (flux de supervision)

- Hausse de tx_announce_rate, p2p_msg_rate et p2p_ingress_kbps.
- Hausse modérée de rpc_rate (les applications suivent l'activité) et du CPU.
- peer_count stable : aucun pair n'est évincé.
- getheaders_rate normal.

## Pourquoi ce n'est pas une attaque

- Le trafic est réparti sur l'ensemble des pairs : aucune IP source ne domine
  (obs_top_src_ip_share normal).
- La sonde externe reste fonctionnelle (pas d'échecs RPC).

## Piège pour un détecteur

Ressemble fortement à un DoS P2P par annonces de transactions de faible intensité.
La différence se voit dans l'origine du trafic (capture de paquets), pas dans son
volume.
