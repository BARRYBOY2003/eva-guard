# Déni de service P2P (flooding devp2p / eth wire protocol)

ID: p2p_dos
TYPE: attack
SIGNATURE: p2p_msg_rate:+:1.0 ; p2p_ingress_kbps:+:1.0 ; cpu_pct:+:0.6 ; tcp_conns:+:0.4 ; peer_count:-:0.5 ; mem_pct:+:0.3 ; rpc_rate:0:0.6 ; rpc_heavy_ratio:0:0.3 ; inbound_ratio:0:0.3
EVIDENCE: src_ip_concentration ; msg_type_dominance ; geth_cpu_saturation ; slow_block_import ; probe_latency ; probe_failures
COUNTER: src_ip_spread ; msg_type_normal
MITIGATION: Bannir ou déconnecter les pairs abusifs (admin.removePeer) ; limiter le débit par IP sur le port 30303 (iptables hashlimit / nftables) ; réduire --maxpeers temporairement ; activer la limitation des requêtes GetBlockHeaders ; surveiller le temps d'import des blocs.

## Description

Un déni de service P2P inonde le nœud de messages du protocole eth/devp2p :
annonces de transactions (NewPooledTransactionHashes), requêtes GetBlockHeaders
répétées, ou messages volumineux. Le nœud passe son temps CPU à décoder et
valider ces messages, l'import des blocs ralentit, la file de traitement sature et
les pairs honnêtes peuvent être déconnectés.

## Indicateurs passifs (flux de supervision)

- Hausse très forte de p2p_msg_rate et p2p_ingress_kbps.
- Selon la variante : hausse de tx_announce_rate (inondation d'annonces) ou de
  getheaders_rate (inondation de requêtes d'en-têtes).
- Hausse de cpu_pct, mem_pct et tcp_conns ; baisse de peer_count (pairs honnêtes
  évincés).
- Le trafic RPC (rpc_rate) reste normal : la charge vient de la couche P2P.

## Preuves de confirmation (observables profonds)

- Capture de paquets : une poignée d'IP sources concentre le trafic
  (obs_top_src_ip_share élevé) et un type de message domine
  (obs_dominant_msg_share ou obs_getheaders_share élevé).
- Inspection du processus geth : saturation CPU (obs_geth_cpu_pct).
- Import des blocs lent (obs_block_import_ms) mesuré par les journaux geth.
- Sonde externe : latence et échecs RPC en hausse (effet collatéral).

## Contre-preuves (hypothèse à rejeter)

- Trafic réparti sur de nombreuses IP et mélange de types de messages normal : une
  hausse de trafic légitime (pic de transactions) ressemble à un DoS mais vient de
  tout le réseau, pas de quelques sources.

## Références

Spécification du protocole eth (devp2p, eth/68) ; documentation geth sur --maxpeers
