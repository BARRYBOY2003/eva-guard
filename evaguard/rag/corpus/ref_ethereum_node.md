# Référence : architecture d'un nœud d'exécution Ethereum (geth)

ID: ref_node
TYPE: reference

## Couches observées par EVA-Guard

- Couche P2P (devp2p, port 30303 TCP/UDP) : découverte des pairs (discv4/discv5),
  sessions RLPx, protocole eth (annonces de transactions, en-têtes et corps de
  blocs). Paramètres clés : --maxpeers (50 par défaut), --maxpendpeers, pairs
  statiques et de confiance. Métriques : peer_count, inbound_ratio, peer_churn,
  dial_failures, p2p_msg_rate, p2p_ingress_kbps, tx_announce_rate, getheaders_rate.
- Couche système : processus geth, CPU, mémoire, connexions TCP (cpu_pct, mem_pct,
  tcp_conns).
- Couche RPC (JSON-RPC HTTP 8545 / WebSocket 8546) : requêtes des applications.
  Métriques : rpc_rate, rpc_latency_p95_ms, rpc_error_rate, rpc_heavy_ratio.
- Couche synchronisation : depuis The Merge, le client de consensus pilote la
  tête de chaîne via l'Engine API ; un slot dure 12 s. Un retard par rapport à
  des nœuds de référence indique un problème de vue du réseau.

## Outils de collecte de preuves

- admin.peers (geth attach) : liste des pairs, adresses IP, sens de connexion.
- Nœuds de référence : eth_blockNumber sur deux nœuds indépendants.
- Capture de paquets (tcpdump/tshark sur 30303) : répartition des IP sources et
  des types de messages.
- Journaux du reverse proxy RPC (nginx) : clients, méthodes, erreurs.
- Sonde synthétique externe (blackbox exporter) : latence et disponibilité RPC.
- Inspection du processus (ps, /proc, pidstat) : CPU et mémoire de geth.
