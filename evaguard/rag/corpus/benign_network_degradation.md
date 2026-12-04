# Dégradation réseau (perte de paquets, latence, panne du fournisseur)

ID: network_degradation
TYPE: benign
SIGNATURE: dial_failures:+:1.0 ; peer_count:-:0.6 ; peer_churn:+:0.4 ; inbound_ratio:-:0.3 ; p2p_msg_rate:-:0.3 ; rpc_rate:0:0.4 ; cpu_pct:0:0.4 ; tcp_conns:0:0.2
EVIDENCE: probe_latency ; known_peers_normal ; subnet_diversity_normal
COUNTER: src_ip_concentration ; subnet_concentration_high
MITIGATION: Aucune action de sécurité. Vérifier l'état du lien réseau et du fournisseur (perte de paquets, latence), ouvrir un ticket opérateur si la dégradation persiste.

## Description

Une dégradation du lien réseau (congestion, perte de paquets, incident chez
l'hébergeur) rend les connexions sortantes difficiles : les tentatives de connexion
échouent, quelques pairs sont perdus, le débit P2P diminue légèrement.

## Indicateurs passifs (flux de supervision)

- Hausse forte de dial_failures (échecs de connexion sortante).
- Baisse modérée de peer_count et hausse modérée de peer_churn.
- Légère baisse de p2p_msg_rate et de inbound_ratio.
- CPU et RPC normaux.

## Pourquoi ce n'est pas une attaque

- Pas de concentration d'IP ni de sous-réseau : les pairs restants sont les pairs
  habituels.
- La sonde externe voit une latence élevée sur tout le chemin réseau, pas une
  saturation du nœud lui-même.

## Piège pour un détecteur

La perte de pairs et le churn ressemblent au début d'une Eclipse ; la différence
est que inbound_ratio baisse au lieu d'augmenter et que les pairs restent connus.
