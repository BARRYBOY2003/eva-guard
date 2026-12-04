# Rattrapage d'un indexeur interne (backfill eth_getLogs)

ID: indexer_backfill
TYPE: benign
SIGNATURE: rpc_rate:+:1.0 ; rpc_heavy_ratio:+:1.0 ; rpc_latency_p95_ms:+:0.7 ; rpc_error_rate:0:0.8 ; tcp_conns:0:0.7 ; cpu_pct:+:0.3 ; p2p_msg_rate:0:0.3
EVIDENCE: rpc_client_concentration ; rpc_clients_known
COUNTER: rpc_unknown_clients ; rpc_errors
MITIGATION: Aucune action de sécurité. Planifier les backfills hors des heures de pointe, ou les diriger vers un nœud d'archive dédié.

## Description

Un indexeur interne (The Graph, explorateur de blocs, service d'analyse) relance
une indexation et appelle massivement eth_getLogs et eth_getBlockByNumber sur de
grandes plages de blocs. La charge RPC devient très lourde, mais elle provient d'un
client connu et autorisé.

## Indicateurs passifs (flux de supervision)

- Hausse forte de rpc_rate et de rpc_heavy_ratio (requêtes coûteuses).
- Hausse de rpc_latency_p95_ms et du CPU.
- Peu d'erreurs RPC et peu de nouvelles connexions TCP (un client avec des
  connexions persistantes).
- Couche P2P normale.

## Pourquoi ce n'est pas une attaque

- Les journaux du proxy montrent un client dominant mais connu
  (obs_rpc_known_client_share élevé).
- Taux d'erreurs faible : le nœud est chargé mais pas saturé.

## Piège pour un détecteur

Ressemble à une inondation RPC par requêtes lourdes. Seule l'identité du client
(journaux du proxy) permet de trancher.
