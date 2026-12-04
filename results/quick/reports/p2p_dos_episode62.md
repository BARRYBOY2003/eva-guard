> Scénario réel (vérité terrain) : **Déni de service P2P** — intensité medium — variante getheaders

# Rapport d'incident EVA-Guard — épisode 62

- **Période** : fenêtres 44–77 (07:20 → 13:00, fenêtres de 10 s)
- **Verdict** : 🚨 **Attaque confirmée — Déni de service P2P** à 07:20 (fenêtre 44)
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 07:20 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.93 (p2p_dos) ; score IF=0.61 |
| 07:20 | Interprétation (LLM+RAG) | analyse n°1 | H1=Déni de service P2P (0.89) ; docs RAG : legit_tx_burst, p2p_dos, rpc_flood, indexer_backfill |
| 07:20 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.91 ; couches anormales : P2P, System, RPC ; 1 hypothèse(s) à tester |
| 07:20 | Confirmation | test Déni de service P2P | 4 preuves / 3 sources / 0 contre-preuves → confirmée |
| 07:20 | Confirmation | ALERTE | attaque confirmée : Déni de service P2P |
| 07:20 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Déni de service P2P | 0.89 | 0.93 | oui | 0.91 |
| Inondation RPC | 0.03 | 0.00 | oui | 0.02 |
| Attaque Eclipse | 0.00 | 0.00 | oui | 0.00 |
| Alternative bénigne : Pic légitime de transactions | | | | 0.07 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Déni de service P2P (flooding devp2p / eth wire protocol) » (une attaque, confiance 0.89).
- **Déni de service P2P** (0.89) : Correspondance de signature 0.84 ; concordant : p2p_msg_rate en hausse (z=+36.4), p2p_ingress_kbps en hausse (z=+33.5), cpu_pct en hausse (z=+4.5), rpc_rate normal (z=+1.3) ; discordant : peer_count en baisse (z=-0.9).
- **Pic légitime de transactions** (0.05) : Correspondance de signature 0.61 ; concordant : p2p_msg_rate en hausse (z=+36.4), p2p_ingress_kbps en hausse (z=+33.5), cpu_pct en hausse (z=+4.5), peer_count normal (z=-0.9) ; discordant : tx_announce_rate en hausse (z=-1.3), getheaders_rate normal (z=+28.7).
- **Inondation RPC** (0.03) : Correspondance de signature 0.57 ; concordant : rpc_latency_p95_ms en hausse (z=+3.2), rpc_error_rate en hausse (z=+2.4), cpu_pct en hausse (z=+4.5) ; discordant : p2p_msg_rate normal (z=+36.4).

## Preuves — hypothèse « Déni de service P2P » à 07:20 : **confirmée**

4 preuve(s) concordante(s), sources : Capture réseau :30303, Sonde RPC externe, Nœuds de référence ; 0 contre-preuve(s).

| Type | Vérification | Source | Observable | Valeur | Seuil | Résultat |
|---|---|---|---|---|---|---|
| preuve | Quelques IP sources dominent le trafic P2P | Capture réseau :30303 | `obs_top_src_ip_share` | 0.243 | > 0.15 | ✔ |
| preuve | Un type de message eth domine le trafic | Capture réseau :30303 | `obs_getheaders_share` | 0.137 | > 0.028 | ✔ |
| preuve | Saturation CPU du processus geth | Inspection du processus geth | `obs_geth_cpu_pct` | 33.5 | > 50 | ✘ |
| preuve | Import des blocs ralenti | Nœuds de référence | `obs_block_import_ms` | 339 | > 300 | ✔ |
| preuve | Latence élevée vue par la sonde externe | Sonde RPC externe | `obs_probe_latency_ms` | 79.9 | > 60 | ✔ |
| preuve | Échecs de la sonde externe | Sonde RPC externe | `obs_probe_fail_rate` | 0 | > 0.1 | ✘ |
| contre-preuve | Trafic P2P réparti sur de nombreuses IP | Capture réseau :30303 | `obs_top_src_ip_share` | 0.243 | <= 0.0603 | ✘ |
| contre-preuve | Mélange de types de messages normal | Capture réseau :30303 | `obs_dominant_msg_share` | 0.604 | <= 0.678 | ✘ |

## Recommandations (base de connaissances)

- Bannir ou déconnecter les pairs abusifs (admin.removePeer)
- limiter le débit par IP sur le port 30303 (iptables hashlimit / nftables)
- réduire --maxpeers temporairement
- activer la limitation des requêtes GetBlockHeaders
- surveiller le temps d'import des blocs.

## Documents consultés (RAG)

- `legit_tx_burst` (similarité 0.21)
- `p2p_dos` (similarité 0.20)
- `rpc_flood` (similarité 0.15)
- `indexer_backfill` (similarité 0.14)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*