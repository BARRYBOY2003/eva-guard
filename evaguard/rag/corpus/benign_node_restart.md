# Redémarrage du nœud (maintenance, mise à jour, crash)

ID: node_restart
TYPE: benign
SIGNATURE: peer_count:-:1.0 ; peer_churn:+:0.8 ; inbound_ratio:-:0.7 ; rpc_error_rate:+:0.6 ; getheaders_rate:+:0.6 ; dial_failures:+:0.4 ; p2p_msg_rate:-:0.4 ; rpc_rate:-:0.3
EVIDENCE: head_lag ; probe_failures ; known_peers_normal
COUNTER: subnet_concentration_high ; unknown_peers
MITIGATION: Aucune action de sécurité. Vérifier que le redémarrage était planifié (journal de maintenance) et que le nœud rattrape la tête de chaîne en quelques minutes.

## Description

Lorsqu'un nœud geth redémarre (mise à jour, changement de configuration, crash
suivi d'un redémarrage automatique par systemd), il perd tous ses pairs, l'API RPC
répond en erreur pendant l'arrêt, puis le nœud se reconnecte et rattrape les blocs
manqués.

## Indicateurs passifs (flux de supervision)

- peer_count tombe à zéro puis remonte progressivement.
- Pic de peer_churn (reconnexion de tous les pairs) et de dial_failures.
- inbound_ratio très bas au début de la reconnexion (le nœud compose lui-même).
- rpc_error_rate à 100 % pendant l'arrêt, rpc_rate nul.
- Pic de getheaders_rate et de CPU après le redémarrage (rattrapage).

## Pourquoi ce n'est pas une attaque

- Les pairs reconnectés sont les pairs habituels (obs_known_peer_share normal ou
  élevé) et la diversité des sous-réseaux est normale.
- Le retard de tête de chaîne est court et se résorbe rapidement.
- Aucune source unique ne domine le trafic P2P ou RPC.

## Piège pour un détecteur

Pour un détecteur ML seul, un redémarrage ressemble à une attaque multi-couches
(P2P + système + RPC). Seules des preuves profondes (audit des pairs, origine du
trafic) permettent de l'écarter.
