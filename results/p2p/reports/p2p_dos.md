<!-- épisode réel n°6 du laboratoire P2P (p2p_dos / high) -->

# Rapport d'incident EVA-Guard — épisode 6

- **Période** : fenêtres 14–33 (00:28 → 01:08, fenêtres de 2 s)
- **Verdict** : 🚨 **Attaque confirmée — Déni de service P2P** à 00:28 (fenêtre 14)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 00:28 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.86 (p2p_dos) ; score IF=0.67 |
| 00:28 | Interprétation (LLM+RAG) | analyse n°1 | H1=Pic légitime de transactions (0.63) ; docs RAG : legit_tx_burst, p2p_dos, rpc_flood, indexer_backfill |
| 00:28 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.61 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 00:28 | Confirmation | test Déni de service P2P | 5 preuves / 4 sources / 0 contre-preuves → confirmée |
| 00:28 | Confirmation | ALERTE | attaque confirmée : Déni de service P2P |
| 00:28 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Déni de service P2P | 0.36 | 0.85 | oui | 0.61 |
| Inondation RPC | 0.00 | 0.00 | oui | 0.00 |
| Attaque Eclipse | 0.00 | 0.00 | oui | 0.00 |
| Alternative bénigne : Pic légitime de transactions | | | | 0.39 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Pic légitime de transactions (mint NFT, airdrop, forte volatilité) » (une anomalie bénigne, confiance 0.63).
- **Pic légitime de transactions** (0.63) : Correspondance de signature 0.83 ; concordant : tx_announce_rate en hausse (z=+48.8), p2p_msg_rate en hausse (z=+48.5), p2p_ingress_kbps en hausse (z=+59.4), cpu_pct en hausse (z=+3.1) ; discordant : rpc_rate en hausse (z=-0.6).
- **Déni de service P2P** (0.36) : Correspondance de signature 0.79 ; concordant : p2p_msg_rate en hausse (z=+48.5), p2p_ingress_kbps en hausse (z=+59.4), cpu_pct en hausse (z=+3.1), rpc_rate normal (z=-0.6) ; discordant : tcp_conns en hausse (z=+0.1), peer_count en baisse (z=-0.2).
- **Rattrapage d'indexeur** (0.01) : Correspondance de signature 0.51 ; concordant : rpc_latency_p95_ms en hausse (z=+6.2), rpc_error_rate normal (z=+1.6), tcp_conns normal (z=+0.1) ; discordant : rpc_rate en hausse (z=-0.6), rpc_heavy_ratio en hausse (z=-1.3).

## Preuves — hypothèse « Déni de service P2P » à 00:28 : **confirmée**

5 preuve(s) concordante(s), sources : Pool de transactions du nœud, Capture réseau :30303, Nœuds de référence, Inspection du processus geth ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.767 | > 0.408 | ✔ |
| preuve | Volume P2P entrant anormal sur le port 30303 | Capture réseau :30303 | `obs_capture_bytes_in` | 1.95e+05 | > 2.29e+04 | ✔ |
| preuve | Pool de transactions inondé | Pool de transactions du nœud | `obs_txpool_pending` | 944 | > 44.3 | ✔ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 7.06 | > 2.92 | ✔ |
| preuve | Import des blocs ralenti | Nœuds de référence | `obs_block_import_ms` | 26.6 | > 7.14 | ✔ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 1.09 | > 1.66 | ✘ |
| contre-preuve | Trafic P2P réparti sur de nombreuses IP | Capture réseau :30303 | `obs_top_src_ip_share` | 0.767 | <= 0.283 | ✘ |
| contre-preuve | Volume P2P entrant normal (pas d'excès de trafic) | Capture réseau :30303 | `obs_capture_bytes_in` | 1.95e+05 | <= 1.61e+04 | ✘ |

## Recommandations (base de connaissances)

- Bannir ou déconnecter les pairs abusifs (admin.removePeer)
- limiter le débit par IP sur le port 30303 (iptables hashlimit / nftables)
- réduire --maxpeers temporairement
- activer la limitation des requêtes GetBlockHeaders
- surveiller le temps d'import des blocs.

## Documents consultés (RAG)

- `legit_tx_burst` (similarité 0.26)
- `p2p_dos` (similarité 0.25)
- `rpc_flood` (similarité 0.14)
- `indexer_backfill` (similarité 0.13)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données réelles du laboratoire P2P : 15 nœuds geth locaux).*