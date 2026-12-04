# Inondation de l'interface JSON-RPC (RPC flooding)

ID: rpc_flood
TYPE: attack
SIGNATURE: rpc_rate:+:1.0 ; rpc_latency_p95_ms:+:1.0 ; rpc_error_rate:+:1.0 ; tcp_conns:+:0.7 ; cpu_pct:+:0.4 ; p2p_msg_rate:0:0.4 ; peer_count:0:0.3 ; peer_churn:0:0.2
EVIDENCE: rpc_client_concentration ; rpc_unknown_clients ; rpc_errors ; probe_latency ; probe_failures ; geth_cpu_saturation
COUNTER: rpc_clients_spread ; rpc_clients_known
MITIGATION: Placer le RPC derrière un reverse proxy avec limitation de débit par client (nginx limit_req) ; bloquer les clients inconnus ; désactiver les méthodes coûteuses exposées publiquement (debug_*, eth_getLogs sans bornes) ; fixer --rpc.gascap et --rpc.evmtimeout ; ne jamais exposer 8545 sans authentification.

## Description

L'attaquant envoie un volume massif de requêtes JSON-RPC au port 8545 : soit des
appels légers en très grand nombre (eth_blockNumber, eth_call), soit des appels
lourds (eth_getLogs sur de grandes plages, debug_traceTransaction). Le nœud sature,
la latence explose et les clients légitimes reçoivent des erreurs.

## Indicateurs passifs (flux de supervision)

- Hausse forte de rpc_rate et de rpc_latency_p95_ms.
- Hausse marquée de rpc_error_rate (timeouts, rejets).
- Hausse forte de tcp_conns (nombreuses connexions HTTP).
- Hausse de cpu_pct. La couche P2P (p2p_msg_rate, peer_count) reste normale.

## Preuves de confirmation (observables profonds)

- Journaux du proxy RPC : un client domine (obs_rpc_top_client_share élevé) et les
  clients sont majoritairement inconnus (obs_rpc_known_client_share bas) ; taux
  d'erreurs élevé (obs_rpc_error_rate).
- Sonde synthétique externe : latence et taux d'échec élevés.
- Saturation CPU du processus geth.

## Contre-preuves (hypothèse à rejeter)

- La charge vient de clients connus et autorisés (indexeur interne, explorateur) :
  c'est une opération légitime, même si elle est lourde.
- Les clients sont répartis normalement : pas de source unique d'abus.

## Références

Documentation geth (JSON-RPC, --rpc.gascap) ; rapports d'incidents d'Infura et
de fournisseurs RPC publics sur les abus d'eth_getLogs.
