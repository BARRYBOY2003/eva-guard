# Churn honnête des pairs (rotation naturelle du réseau)

ID: honest_churn
TYPE: benign
SIGNATURE: peer_churn:+:1.0 ; peer_count:-:0.6 ; dial_failures:0:0.4 ; inbound_ratio:+:0.2 ; p2p_msg_rate:0:0.5 ; tx_announce_rate:0:0.5 ; cpu_pct:0:0.3 ; rpc_rate:0:0.3
EVIDENCE: subnet_diversity_normal ; src_ip_spread
COUNTER: subnet_concentration_high ; head_lag
MITIGATION: Aucune action de sécurité. Vérifier que le nombre de pairs revient à sa valeur habituelle.

## Description

Le réseau Ethereum est dynamique : des nœuds se mettent à jour, d'autres
disparaissent, de nouveaux nœuds rejoignent le réseau. Il arrive qu'un nœud voie
une vague de remplacements de pairs sans aucune intention malveillante.

## Indicateurs passifs (flux de supervision)

- Hausse de peer_churn, légère baisse de peer_count.
- Légère hausse de inbound_ratio, sans commune mesure avec une Eclipse.
- Trafic P2P (p2p_msg_rate, tx_announce_rate) normal : les nouveaux pairs sont
  aussi actifs que les anciens.

## Pourquoi ce n'est pas une attaque

- Les nouveaux pairs viennent de sous-réseaux variés (obs_unique_subnet_ratio
  normal) ; la part de pairs connus baisse un peu mais reste élevée.
- La tête de chaîne reste synchronisée avec les nœuds de référence.

## Piège pour un détecteur

Le churn est le premier symptôme d'une Eclipse. Sans audit des sous-réseaux, un
détecteur peut lever une fausse alerte.
