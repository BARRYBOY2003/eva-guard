> Scénario réel (vérité terrain) : **Pic légitime de transactions** — intensité — — variante spread

# Rapport d'incident EVA-Guard — épisode 190

- **Période** : fenêtres 34–66 (05:40 → 11:10, fenêtres de 10 s)
- **Verdict** : ✅ Anomalie non confirmée comme attaque ; explication la plus probable : Pic légitime de transactions
- **Méthode** : EVA-Guard (proposition) — LLM : offline

## Chronologie des agents

| Temps | Agent | Action | Résumé |
|---|---|---|---|
| 05:40 | Détection | ouverture d'incident | 2/3 fenêtres anormales ; P(attaque) RF=0.12 (p2p_dos) ; score IF=0.59 |
| 05:40 | Interprétation (LLM+RAG) | analyse n°1 | H1=Pic légitime de transactions (0.93) ; docs RAG : legit_tx_burst, p2p_dos, indexer_backfill, rpc_flood |
| 05:40 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.09 ; couches anormales : P2P, RPC ; 0 hypothèse(s) à tester |
| 06:10 | Interprétation (LLM+RAG) | analyse n°2 | H1=Pic légitime de transactions (0.94) ; docs RAG : legit_tx_burst, p2p_dos, indexer_backfill, rpc_flood |
| 06:10 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.06 ; couches anormales : P2P, System, RPC ; 0 hypothèse(s) à tester |
| 06:40 | Interprétation (LLM+RAG) | analyse n°3 | H1=Pic légitime de transactions (0.94) ; docs RAG : legit_tx_burst, p2p_dos, indexer_backfill, rpc_flood |
| 06:40 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.04 ; couches anormales : P2P, System, RPC ; 0 hypothèse(s) à tester |
| 07:10 | Interprétation (LLM+RAG) | analyse n°4 | H1=Pic légitime de transactions (0.93) ; docs RAG : legit_tx_burst, p2p_dos, indexer_backfill, rpc_flood |
| 07:10 | Corrélation | fusion LLM + ML | Déni de service P2P score=0.03 ; couches anormales : P2P, System, RPC ; 0 hypothèse(s) à tester |
| 07:10 | Orchestrateur | clôture | aucune hypothèse d'attaque confirmée ; bénin probable : Pic légitime de transactions |
| 07:10 | Rapport | rapport | rapport d'incident généré |

## Hypothèses (dernière analyse)

| Hypothèse | Conf. LLM | P(RF) moyenne | Couche principale anormale | Score fusionné |
|---|---|---|---|---|
| Déni de service P2P | 0.03 | 0.04 | oui | 0.03 |
| Inondation RPC | 0.01 | 0.00 | oui | 0.01 |
| Attaque Eclipse | 0.00 | 0.00 | oui | 0.00 |
| Alternative bénigne : Pic légitime de transactions | | | | 0.96 |

## Explication de l'agent d'interprétation

Le profil ressemble le plus à « Pic légitime de transactions (mint NFT, airdrop, forte volatilité) » (une anomalie bénigne, confiance 0.93).
- **Pic légitime de transactions** (0.93) : Correspondance de signature 0.99 ; concordant : tx_announce_rate en hausse (z=+15.8), p2p_msg_rate en hausse (z=+18.6), p2p_ingress_kbps en hausse (z=+22.2), rpc_rate en hausse (z=+5.4).
- **Rattrapage d'indexeur** (0.03) : Correspondance de signature 0.71 ; concordant : rpc_rate en hausse (z=+5.4), rpc_latency_p95_ms en hausse (z=+4.1), rpc_error_rate normal (z=-1.8), tcp_conns normal (z=+2.1) ; discordant : rpc_heavy_ratio en hausse (z=-1.0).
- **Déni de service P2P** (0.03) : Correspondance de signature 0.71 ; concordant : p2p_msg_rate en hausse (z=+18.6), p2p_ingress_kbps en hausse (z=+22.2), cpu_pct en hausse (z=+3.4) ; discordant : peer_count en baisse (z=+0.9), rpc_rate normal (z=+5.4).

## Documents consultés (RAG)

- `legit_tx_burst` (similarité 0.27)
- `p2p_dos` (similarité 0.25)
- `indexer_backfill` (similarité 0.16)
- `rpc_flood` (similarité 0.16)

*Rapport généré automatiquement par l'agent de rapport d'EVA-Guard (données issues du jumeau numérique simulé).*