# EVA-Guard — Détection et confirmation agentiques des attaques ciblant les nœuds Ethereum

Rapport de mini-projet — Matière Blockchain

Équipe : [Nom 1], [Nom 2], [Nom 3], [Nom 4]

## Résumé

Un détecteur d'anomalies voit qu'un nœud Ethereum se comporte autrement, mais une anomalie n'est pas une attaque : un redémarrage, une panne réseau ou un indexeur qui rattrape son retard produisent des signaux très proches. EVA-Guard sépare donc la **détection** de la **confirmation**. Un détecteur ML (RandomForest + IsolationForest) ouvre un incident. Un agent d'interprétation (LLM + RAG) propose des hypothèses classées. Un agent de corrélation les fusionne avec le score ML. Un agent de confirmation exécute ensuite un plan de preuves et ne déclare l'attaque que si **au moins 3 preuves concordantes, issues d'au moins 2 sources indépendantes, sans aucune contre-preuve** sont réunies. Un agent de restitution rédige le rapport d'incident.

Le prototype couvre les deux attaques obligatoires (Eclipse, DoS par inondation P2P) et l'extension optionnelle (inondation RPC). Il est évalué sur un jumeau numérique simulé d'un nœud geth : 305 épisodes de 15 minutes par graine, 5 graines, 3 attaques et 5 événements bénins trompeurs.

En protocole ouvert, où trois événements bénins sont absents de l'entraînement ML, EVA-Guard obtient un **F1 de 0,977 ± 0,014** et un **taux de faux positifs de 1,1 %**. Les valeurs sont de 0,935 et 10,9 % pour le ML seul (B1), et de 0,926 et 12,3 % pour ML + LLM/RAG (B2). Le prix est un délai d'alerte plus long (22,5 s contre 13,4 s pour B1) et environ 2,4 appels LLM par épisode. En protocole fermé, où le ML a vu tous les scénarios, le RandomForest supervisé reste très difficile à battre (F1 0,989). L'apport principal d'EVA-Guard est donc la **robustesse aux anomalies inconnues**, ainsi que des **décisions explicables et appuyées sur des preuves**.

Une vérification avec un vrai LLM local (`qwen2.5:7b` via Ollama) sur 27 épisodes donne **exactement les mêmes décisions** pour EVA-Guard, alors que ce LLM se trompe plus souvent que le raisonneur hors ligne. Dans les mêmes conditions, B2 perd près de la moitié de son rappel (section 9.7).

Un **laboratoire réel** complète l'évaluation pour l'inondation RPC : un vrai nœud geth local reçoit du trafic normal, de vrais événements bénins et une vraie inondation RPC, sur 36 épisodes (section 9.8). EVA-Guard n'y lève **aucune fausse alerte**, alors que B1 en lève sur 17 % des épisodes négatifs. En revanche, il ne confirme que les inondations qui dégradent réellement le nœud : rappel 0,33 et F1 0,50, contre 0,86 pour B1. Les inondations légères, que geth absorbe, ne laissent pas assez de preuves. Les inondations distribuées déclenchent à tort une contre-preuve conçue sur le simulateur.

Un **laboratoire P2P** exécute enfin les deux attaques obligatoires sur un réseau privé de 15 vrais nœuds geth : une Eclipse (prise réelle des emplacements de pairs de la victime) et un DoS P2P (vraie inondation de transactions par diffusion), sur 40 épisodes (section 9.9). EVA-Guard y obtient le **meilleur F1 (0,85 contre 0,77 pour B1)**, un taux de FP de 12 % contre 33 %, et **aucune fausse alerte sur les événements bénins inconnus**, alors que B1 prend chaque redémarrage du nœud pour une attaque. Il détecte 100 % des DoS P2P et des Eclipses au redémarrage. Il manque les Eclipses partielles (l'attaquant ne tient qu'environ 2 emplacements sur 7) et confirme à tort 3 pics légitimes de transactions sur 4. Un contrôle compare les scores sur l'entraînement et sur le test : le RandomForest seul mémorise ses données (F1 1,00 contre 0,85), mais le système complet n'en souffre pas (0,90 contre 0,85).

> **Important.** Les données de l'évaluation principale sont **simulées** : faute de temps, la plateforme Ethereum instrumentée a été remplacée par un jumeau numérique paramétré (section 4). Deux **laboratoires réels** complètent cette évaluation, entièrement sur 127.0.0.1 et contre nos propres nœuds : un nœud geth seul pour l'inondation RPC (sections 4.5 et 9.8), et un réseau privé de 15 nœuds geth pour l'Eclipse et le DoS P2P (sections 4.6 et 9.9). Ils sont petits (36 et 40 épisodes) et une partie de l'Eclipse (la couche de consensus) y est modélisée. Les résultats chiffrés principaux sont produits avec le raisonneur LLM **hors ligne** (déterministe, section 6.2). Le vrai LLM (Ollama, `qwen2.5:7b`) n'a été évalué que sur un sous-ensemble de 27 épisodes (section 9.7). Voir la section 11, Limites.

## 1. Introduction

### 1.1 Contexte

Un nœud Ethereum (client d'exécution comme geth) expose trois surfaces d'attaque principales :

- **la couche P2P (devp2p, port 30303)** : découverte des pairs, échanges de blocs et de transactions ;
- **la synchronisation** : suivre la tête de chaîne ;
- **l'interface JSON-RPC (port 8545)** : utilisée par les portefeuilles, les applications et les indexeurs.

Une attaque peut isoler le nœud (Eclipse), le saturer (DoS par inondation P2P) ou épuiser son interface RPC (inondation RPC).

Les travaux récents combinent supervision, apprentissage automatique et, depuis peu, LLM. Leur faiblesse commune : **une alerte ML ou une explication LLM reste une hypothèse**. Sans corroboration par des observations indépendantes, elle produit des faux positifs dès qu'un événement bénin ressemble à une attaque.

### 1.2 Problématique

Comment concevoir un système agentique qui surveille un nœud Ethereum, détecte une anomalie, interprète le scénario probable et **confirme ou rejette** l'attaque grâce à des preuves multi-sources ? Ce système doit-il réduire les faux positifs par rapport à une détection ML seule ou ML + LLM ?

### 1.3 Contributions

1. Un **jumeau numérique** d'un nœud geth avec 3 attaques (et leurs variantes d'intensité et de forme), 5 événements bénins trompeurs, 15 métriques de supervision et 16 observables de preuve. Ces observables sont accessibles uniquement par des outils d'investigation.
2. Un **pipeline à 5 agents** (détection, interprétation LLM+RAG, corrélation, confirmation, restitution) avec une **règle de confirmation explicite**.
3. Une **base de connaissances RAG** en français : 11 documents sur les attaques, les événements bénins, le nœud, la politique de confirmation et l'état de l'art.
4. Une **évaluation** de 15 méthodes (2 baselines et leurs variantes, la proposition, 10 ablations) sur 2 protocoles et 5 graines. Elle mesure P, R, F1, taux de FP, délais de détection et de confirmation, et coût en appels LLM.
5. Un **tableau de bord** Streamlit qui rejoue un épisode fenêtre par fenêtre et affiche les décisions des agents, les preuves et le rapport.
6. Un **laboratoire réel** : un nœud geth 1.17 local, un proxy RPC journalisé, du trafic normal, de vrais événements bénins et une vraie inondation RPC en 3 variantes et 3 intensités. Le même pipeline, avec les mêmes paramètres, y est évalué sur 36 épisodes réels (sections 4.5 et 9.8).
7. Un **laboratoire P2P** : 15 nœuds geth 1.17 en réseau privé, un relais qui donne à chaque pair sa propre adresse, une vraie Eclipse (2 variantes, 3 intensités), un vrai DoS P2P (3 intensités) et 4 événements bénins réels. Le pipeline y est évalué sur 40 épisodes, avec un contrôle du surapprentissage (sections 4.6 et 9.9).

## 2. Étude bibliographique

Le cahier des charges impose trois articles. Pour chacun : idée principale, architecture (entrées → blocs → sorties), forces, limites, et ce qu'EVA-Guard réutilise ou améliore.

> Les architectures ci-dessous sont redessinées au niveau des blocs fonctionnels. Les valeurs chiffrées propres à chaque article (jeux de données, scores) sont à compléter depuis le PDF par le membre de l'équipe chargé de l'article.

### 2.1 Rehman et al. (2026) — Détection d'attaques Eclipse

*Journal of Network and Computer Applications*, 246, 104416. DOI : [10.1016/j.jnca.2025.104416](https://doi.org/10.1016/j.jnca.2025.104416)

- **Idée principale** : détecter les attaques Eclipse par apprentissage automatique à partir de caractéristiques de la couche P2P (réseau + ML).
- **Architecture** : collecte des métriques de connexion du nœud (pairs, entrants/sortants, renouvellement des pairs, diversité des adresses) → extraction de caractéristiques par fenêtre → modèle ML supervisé → décision « Eclipse / normal » → validation expérimentale.
- **Forces** : cible une attaque très actuelle, s'appuie sur des caractéristiques P2P interprétables, et fournit une baseline ML récente.
- **Limites** : une seule attaque est traitée. La sortie est une décision ML sans corroboration par d'autres couches (système, synchronisation, RPC). Les événements bénins qui changent la connectivité (redémarrage, churn honnête) peuvent ressembler à une attaque.
- **Réutilisé dans EVA-Guard** : le choix des métriques P2P (`peer_count`, `inbound_ratio`, `peer_churn`, `dial_failures`) et le détecteur supervisé de base (baseline B1).
- **Amélioré** : la détection couvre aussi le système et le RPC. L'alerte ML devient une hypothèse à confirmer par des preuves d'impact observable (diversité des sous-réseaux, retard de tête de chaîne, concentration des IP sources).

### 2.2 Houssel et al. (2026) — eX-NIDS

*Computers & Electrical Engineering*, 129, 110826. DOI : [10.1016/j.compeleceng.2025.110826](https://doi.org/10.1016/j.compeleceng.2025.110826) — préprint arXiv : [2507.16241](https://arxiv.org/abs/2507.16241)

- **Idée principale** : un IDS réseau (NIDS) produit des alertes. Un LLM, enrichi par du renseignement sur les menaces (CTI), en génère une explication lisible par un analyste.
- **Architecture** : flux réseau → NIDS → alerte (signature ou classe) → enrichissement CTI (connaissances sur l'attaque) → prompt du LLM → explication en langage naturel.
- **Forces** : rend les alertes compréhensibles. Montre que l'ajout de connaissances au prompt améliore les explications, ce qui est le principe du RAG.
- **Limites** : ne cible pas Ethereum. Le LLM explique l'alerte mais ne la vérifie pas : une fausse alerte reçoit une explication convaincante.
- **Réutilisé** : l'agent d'interprétation (LLM + base de connaissances récupérée) et le format des explications (hypothèse, confiance, justification).
- **Amélioré** : la connaissance est spécialisée Ethereum. Le LLM propose **plusieurs** hypothèses, dont des causes bénignes. Surtout, sa sortie n'est pas une décision : elle déclenche un plan de preuves vérifié par l'agent de confirmation.

### 2.3 Rosa-Bilbao et al. (2025) — Supervision d'Ethereum par CEP

*Computer Standards & Interfaces*, 91, 103882. DOI : [10.1016/j.csi.2024.103882](https://doi.org/10.1016/j.csi.2024.103882)

- **Idée principale** : superviser Ethereum en temps réel par traitement d'événements complexes (CEP). Des règles événementielles détectent des situations d'intérêt dans le flux, et les résultats sont visualisés.
- **Architecture** : collecte temps réel → flux d'événements → moteur CEP (fenêtres temporelles, règles) → alertes → tableau de bord.
- **Forces** : temps réel, règles explicites et auditables, chaîne complète jusqu'à la visualisation.
- **Limites** : les règles sont écrites à la main. Pas de raisonnement sur la cause, pas d'apprentissage, pas d'agent capable d'aller chercher des preuves.
- **Réutilisé** : le traitement par fenêtres de 10 s, le déclenchement « k fenêtres anormales sur n » et le tableau de bord temps réel.
- **Amélioré** : raisonnement LLM + RAG sur la cause et confirmation par preuves multi-sources selon une règle explicite. La règle de confirmation garde l'auditabilité des règles CEP.

### 2.4 Positionnement

| Travail | Idée principale | Limite utile | Apport d'EVA-Guard |
|---|---|---|---|
| eX-NIDS (2026) | NIDS + LLM + CTI pour expliquer les alertes | Ne cible pas Ethereum ; pas de confirmation indépendante | Adaptation à Ethereum, corrélation multi-sources, confirmation agentique |
| Rehman et al. (2026) | Détection d'Eclipse (réseau + ML) | Une seule attaque | Corrélation P2P + système + RPC, impact observable, LLM |
| Rosa-Bilbao et al. (2025) | Supervision temps réel par CEP | Pas de raisonnement LLM ni d'agents | Raisonnement, RAG, confirmation explicable |

Référence complémentaire citée par le cahier des charges : BLAD-eLLM (2026), qui combine eBPF, un LLM affiné et du RAG. Elle n'a pas été étudiée, car le texte intégral n'est pas librement accessible.

## 3. Architecture proposée

![Architecture d'EVA-Guard](../results/figures/architecture.png)

Chaîne fonctionnelle : nœud Ethereum → collecte multi-sources (P2P, système, RPC) → détection ML → agents + LLM/RAG → hypothèses → confirmation par preuves → **CONFIRMÉE / NON CONFIRMÉE** → rapport et recommandation.

| Agent | Entrées | Sorties | Module |
|---|---|---|---|
| Détection | 15 métriques par fenêtre de 10 s | ouverture / fermeture d'incident, P(attaque), type ML | `evaguard/detection.py` |
| Interprétation (LLM + RAG) | z-scores des métriques depuis l'ouverture, top-4 documents RAG | hypothèses classées (attaques et causes bénignes), confiance, justification | `evaguard/llm.py`, `evaguard/rag/` |
| Corrélation | hypothèses + P(type) du RandomForest + couches anormales | score fusionné par hypothèse, alternative bénigne, hypothèses à tester | `evaguard/agents.py` |
| Confirmation | plan de preuves de l'hypothèse, outils d'investigation | preuves, contre-preuves, statut confirmée / réfutée / insuffisante | `evaguard/tools.py`, `evaguard/agents.py` |
| Restitution | trace complète de l'incident | rapport d'incident en français et recommandations | `evaguard/agents.py` |

Un orchestrateur (`Orchestrator.analyze_episode`) enchaîne les agents. Le pipeline est **causal** : à la fenêtre *t*, il n'utilise que des données antérieures ou égales à *t*. C'est ce qui permet au tableau de bord de rejouer un épisode en « temps réel ».

## 4. Plateforme expérimentale : jumeau numérique et laboratoire réel

### 4.1 Pourquoi un jumeau numérique

Le cahier des charges prévoit 16 semaines, dont 3 pour l'installation et la supervision d'un réseau Ethereum privé. Le projet a été réalisé dans un délai très court. L'évaluation principale utilise donc un **simulateur paramétré** (`evaguard/simulator.py`). Il reproduit les métriques qu'exporterait un nœud geth instrumenté (Prometheus `--metrics`, `admin.peers`, journaux du proxy RPC) dans un fonctionnement normal, sous attaque et pendant des événements bénins. Le simulateur permet de couvrir les trois attaques, dont deux attaques P2P (Eclipse, DoS P2P) qu'un seul nœud local ne permet pas de reproduire, avec 5 graines et des centaines d'épisodes.

En complément, un **petit laboratoire réel** (section 4.5) lance une vraie inondation RPC contre un vrai nœud geth local et rejoue toute la chaîne sur ces mesures réelles. Le reste de la chaîne (agents, RAG, règle de confirmation, évaluation, tableau de bord) ne dépend pas de la source des données : dans le laboratoire, seul le collecteur change.

### 4.2 Modèle de données

Un **épisode** dure 15 minutes : 90 fenêtres de 10 s. Le fond normal suit des processus autorégressifs AR(1) (bruit autocorrélé) ou de Poisson pour les compteurs. Les effets d'un scénario agissent de façon cohérente sur plusieurs couches. Certains observables dérivent des métriques : le CPU du processus geth suit le CPU de l'hôte, et la concentration des IP sources augmente quand le nœud a peu de pairs. Un événement (attaque ou bénin) commence entre les fenêtres 30 et 50, dure 20 à 35 fenêtres (12 pour un redémarrage) et suit une enveloppe avec montée et descente progressives.

**15 métriques de supervision**, visibles par le ML :

| Couche | Métriques |
|---|---|
| P2P | `peer_count`, `inbound_ratio`, `peer_churn`, `dial_failures`, `p2p_msg_rate`, `p2p_ingress_kbps`, `tx_announce_rate`, `getheaders_rate` |
| Système | `cpu_pct`, `mem_pct`, `tcp_conns` |
| RPC | `rpc_rate`, `rpc_latency_p95_ms`, `rpc_error_rate`, `rpc_heavy_ratio` |

**16 observables de preuve** (`obs_*`) sont accessibles **uniquement par les outils de l'agent de confirmation**, jamais par le ML :

| Source | Outil réel correspondant | Observables |
|---|---|---|
| Audit des pairs | `geth attach --exec admin.peers` | diversité des sous-réseaux /24, part du premier sous-réseau, part de pairs connus |
| Nœuds de référence | `eth_blockNumber` sur 2 nœuds de référence | retard de tête (blocs), âge du dernier bloc, temps d'import |
| Capture réseau | `tshark -f 'tcp port 30303'` | part de la première IP source, part du type de message dominant, part de GetBlockHeaders |
| Processus geth | `pidstat -p $(pgrep geth)` | CPU et mémoire du processus |
| Sonde RPC externe | `blackbox_exporter` | latence et taux d'échec de la sonde |
| Journaux du proxy RPC | nginx | part du premier client, part de clients connus, taux d'erreurs |

Pour simuler des pannes de supervision, chaque observable est indisponible dans **4 %** des fenêtres (NaN).

### 4.3 Scénarios

| Scénario | Type | Variantes | Effet principal |
|---|---|---|---|
| Attaque Eclipse | attaque (obligatoire) | concentrée / distribuée sur plusieurs sous-réseaux | pairs entrants inconnus qui remplacent les pairs honnêtes ; diversité des sous-réseaux en baisse ; retard de tête possible |
| DoS par inondation P2P | attaque (obligatoire) | annonces de tx / GetBlockHeaders, une source ou distribuée | débit P2P et CPU élevés ; un type de message domine ; import des blocs ralenti |
| Inondation RPC | attaque (extension) | requêtes légères / lourdes, client fixe / rotation d'IP | débit et latence RPC élevés ; erreurs ; un client inconnu domine |
| Redémarrage du nœud | bénin, **inconnu** du ML en protocole ouvert | — | chute puis remontée des pairs, churn, rattrapage de synchronisation |
| Dégradation réseau | bénin, **inconnu** | — | échecs de connexion, latence, perte de pairs |
| Pic légitime de transactions | bénin | relais intensif / réparti | annonces de tx et CPU en hausse, pairs diversifiés |
| Rattrapage d'indexeur | bénin, **inconnu** | client connu / nouveau client | RPC lourd et soutenu depuis un client autorisé |
| Churn honnête des pairs | bénin | — | renouvellement des pairs sans concentration de sous-réseaux |

Chaque attaque existe en trois intensités (faible / moyenne / forte = 0,4 / 0,7 / 1,0). L'intensité multiplie l'effet. Les événements bénins ont une force aléatoire entre 0,6 et 1,5 : un événement bénin fort peut dépasser une attaque faible, ce qui rend la tâche réaliste.

### 4.4 Jeu de données

Par graine, le jeu contient 305 épisodes (27 450 fenêtres) :

- 135 épisodes d'attaque (3 attaques × 3 intensités × 15) ;
- 120 épisodes bénins (5 × 24) ;
- 50 épisodes normaux.

La séparation entraînement / test se fait **par épisode** (40 % en test, stratifiée par scénario) pour éviter toute fuite entre fenêtres d'un même épisode. Test : 54 attaques, 50 bénins, 20 normaux.

Fichiers : `data/dataset_seed42.parquet` et `.csv`. Colonnes : `episode_id`, `t`, les 15 métriques, les 16 `obs_*`, `scenario`, `kind`, `intensity`, `variant`, `strength`, `event_start`, `event_end`, `label` (nom de l'attaque pendant l'événement, `normal` sinon) et `split`.

### 4.5 Laboratoire réel : nœud geth local et vraie inondation RPC

Pour vérifier que la chaîne fonctionne sur de vraies mesures, nous avons ajouté un petit laboratoire réel : dossier `lab/`, scripts `scripts/lab_record.py` (campagne) et `scripts/lab_evaluate.py` (évaluation). Tout tourne sur un ordinateur de l'équipe, sur l'interface locale 127.0.0.1. Aucune requête ne sort de la machine et la seule cible est notre propre nœud.

![Laboratoire réel : nœud geth local, proxy RPC, trafic et collecteur](../results/lab/figures/lab_setup.png)

- **Nœud** : geth 1.17.10 en mode développeur (`--dev`, un bloc toutes les 2 s). Le JSON-RPC écoute sur 127.0.0.1 et le P2P est désactivé (0 pair). geth est limité à 4 cœurs (`GOMAXPROCS=4`), comme une petite machine virtuelle. Au démarrage, des contrats émettent des événements pour que `eth_getLogs` ait de vraies données à parcourir.
- **Proxy RPC** (`lab/proxy.py`) : point d'entrée public devant geth, avec un journal d'accès de type nginx (heure, IP du client, méthode, latence, statut). Chaque client utilise sa propre adresse source 127.x.y.z : le journal voit donc de vraies adresses distinctes.
- **Trafic normal** (`lab/traffic.py`) : 8 clients connus (portefeuilles, dApps, explorateur, indexeur, relais, analytique). Chacun a son débit (arrivées de Poisson) et son mélange de méthodes, soit environ 15 à 30 requêtes/s au total.
- **Événements bénins** : pic légitime de transactions (`eth_sendTransaction`), rattrapage de l'indexeur connu (`eth_getLogs` par plages et blocs complets, aussi vite que possible), redémarrage de geth (arrêt de 3 à 8 s).
- **Attaque : inondation RPC** depuis des adresses hors liste blanche, en 3 intensités (nombre de fils) et 3 variantes :
  - *lourde* : 85 % d'`eth_call` coûteux en CPU et 15 % d'`eth_getLogs` sur toute la chaîne, depuis une adresse ;
  - *légère* : appels simples enchaînés (`eth_blockNumber`, `eth_chainId`, `eth_getBalance`), depuis une adresse ;
  - *distribuée* : les mêmes appels simples, répartis sur 16 adresses.
- **Collecteur** (`lab/collector.py`) : fenêtres de 2 s, avec les mêmes colonnes que le simulateur. Sources réelles :
  - journaux du proxy : débit, latence p95, erreurs, part de méthodes lourdes, part du premier client, part de clients connus ;
  - sonde externe : `eth_blockNumber` toutes les 0,5 s à travers le proxy (latence, échecs) ;
  - psutil : CPU de l'hôte et du processus geth, mémoire, connexions TCP ;
  - âge du dernier bloc, lu dans geth.

  Les métriques P2P valent 0. Les observables qui demandent des pairs, des nœuds de référence ou une capture réseau sont **indisponibles** (NaN) : les agents signalent ces outils comme indisponibles.
- **Campagne** : 36 épisodes de 80 s (40 fenêtres de 2 s, après 6 s de chauffe), soit environ 55 min :
  - 9 normaux ;
  - 5 pics de transactions, 5 rattrapages d'indexeur, 5 redémarrages ;
  - 12 inondations RPC (3 intensités × lourde, légère, distribuée, lourde).

  Fichiers : `data/lab/lab_dataset.csv`, `data/lab/lab_dataset.json` (plan, horaires, version de geth) et un extrait du journal d'accès réel (`data/lab/lab_dataset_access_sample.csv`).

  La campagne a été interrompue après 12 épisodes, puis reprise avec `--resume` : le plan d'épisodes ne dépend que de la graine, les 12 épisodes enregistrés sont conservés tels quels, et le même nœud (même chaîne) a été redémarré pour les 24 suivants.

Les fenêtres font 2 s au lieu de 10 s pour garder une campagne courte. Tous les paramètres exprimés en fenêtres restent identiques : déclenchement 2 sur 3, nouvelle collecte de preuves toutes les 3 fenêtres (6 s), fermeture après 6 fenêtres calmes.

**Ce qui est réel, ce qui ne l'est pas.** Le nœud, le trafic, l'attaque et toutes les mesures sont réels. Les clients et l'attaquant sont des générateurs de trafic que nous avons écrits. Eclipse et DoS P2P ne peuvent pas être reproduits sur un nœud `--dev` sans pairs : ils sont exécutés dans le laboratoire P2P décrit ci-dessous (§4.6).

### 4.6 Laboratoire P2P : réseau geth multi-nœuds, vraie Eclipse et vrai DoS P2P

Le laboratoire RPC ne couvre qu'une des trois attaques. Pour exécuter réellement les deux attaques obligatoires du sujet, nous avons construit un petit réseau Ethereum privé sur la même machine : modules `lab/p2pnet.py`, `lab/cl_driver.py`, `lab/relay.py`, `lab/p2p_traffic.py`, `lab/p2p_collector.py` ; scripts `scripts/p2p_record.py` (campagne) et `scripts/p2p_evaluate.py` (évaluation). Comme pour le laboratoire RPC, tout écoute sur 127.0.0.1 et les attaques ne visent que nos propres nœuds.

![Laboratoire P2P : 15 nœuds geth, couche de consensus, relais réseau et collecteur](../results/p2p/figures/p2p_setup.png)

- **Chaîne** : 15 nœuds geth 1.17.10 sur une chaîne privée en preuve d'enjeu (chain id 7331, 2 640 comptes financés dans la genèse). Un nœud producteur construit les blocs. geth est un client d'exécution : depuis la fusion (*The Merge*), il ne produit et n'importe des blocs que sur ordre d'un client de consensus, par l'API *engine*. Ce rôle est tenu par un petit pilote Python (`lab/cl_driver.py`). Toutes les 2 s, il demande un bloc au producteur (`engine_forkchoiceUpdatedV3`, `engine_getPayloadV4`) puis le transmet à tous les autres nœuds (`engine_newPayloadV4`). Un nœud en retard (par exemple après un redémarrage) lance la synchronisation *beacon* de geth et télécharge les blocs manquants auprès de ses pairs P2P.
- **Rôles** : le producteur, un nœud de référence, 6 pairs honnêtes, 6 nœuds attaquants et la **victime**. La victime ne compose aucun numéro (*NoDial*) et accepte au plus 7 pairs : toutes ses connexions sont entrantes, ce qui rend la prise de ses emplacements possible. Elle tourne sur 4 cœurs réservés (0 à 3) ; tous les autres processus sont épinglés sur les cœurs 4 à 11.
- **Relais réseau** (`lab/relay.py`) : un « Internet » sur l'interface locale. Chaque pair atteint la victime depuis sa propre adresse publique 127.x.y.z : les 6 pairs honnêtes sont dans 6 sous-réseaux /24 différents, les 6 nœuds attaquants dans 127.0.66.0/24. Le relais compte les octets reçus par la victime pour chaque adresse source (l'équivalent d'une capture de flux). Il peut aussi ajouter de la latence et couper des connexions (scénario de dégradation réseau).
- **Vie normale du réseau** : les pairs honnêtes vont et viennent (connexion de 90 s en moyenne, retour après 10 à 30 s). Environ 15 utilisateurs/s envoient des transferts signés aux nœuds honnêtes ; les transactions arrivent à la victime par diffusion P2P. Les clients RPC connus du laboratoire RPC interrogent la victime à travers le proxy.
- **Scénarios** (événement entre les fenêtres 12 et 16, épisodes de 45 fenêtres de 2 s) :
  - *bénins* : pic légitime de transactions (150 à 250 tx/s) ; rotation rapide des pairs honnêtes (connexions d'environ 15 s) ; redémarrage de la victime (arrêt de 3 à 8 s) ; dégradation réseau (+150 à 300 ms de latence et 2 à 5 % de coupures sur les liens honnêtes) ;
  - *Eclipse* : les nœuds de l'attaquant (clés inconnues, tous dans le même /24) prennent les emplacements de pairs de la victime et cessent de suivre la chaîne : ils ont une vue figée et ne peuvent pas fournir les blocs récents. Deux variantes : *par occupation* (ils saisissent chaque emplacement qui se libère) et *au redémarrage* (ils se connectent dès que la victime redémarre, pendant que les pairs honnêtes attendent le délai de renumérotation de geth, 35 s). Intensités faible, moyenne et forte : 2, 4 et 6 nœuds attaquants. Depuis la fusion, un nœud reçoit les nouveaux blocs par son client de consensus, et non par ses pairs d'exécution. Une Eclipse complète doit donc isoler aussi la couche *beacon*. Notre client de consensus étant un pilote, cette moitié est **modélisée** : pendant l'attaque, le pilote cesse d'envoyer les blocs à la victime, comme si ses pairs *beacon* étaient eux aussi aux mains de l'attaquant. La prise des emplacements devp2p, elle, est réelle. Sans cette moitié, le pilote nous l'a montré : la victime, poussée par sa couche de consensus, demande les blocs manquants à ses pairs attaquants, ne les obtient pas et les déconnecte ;
  - *DoS P2P* : un nœud attaquant connecté à la victime diffuse un flot de transactions valides et bien payées (200, 450 ou 800 tx/s). C'est l'inondation du mempool par diffusion RLPx.
- **Collecteur** (`lab/p2p_collector.py`) : fenêtres de 2 s, mêmes 15 métriques et mêmes 16 observables que le simulateur. Sources :
  - `admin_peers` de la victime toutes les 0,5 s : nombre de pairs, churn, part de pairs connus (clé publique sur la liste blanche), diversité des /24 ;
  - compteurs internes de geth (`/debug/metrics`) : messages eth reçus par type et par seconde, débit P2P, échecs de connexion, taille du mempool. Le trafic RLPx est chiffré : une capture réseau ne voit pas les types de messages, d'où ces compteurs ;
  - compteurs du relais : part des octets reçus venant de la première adresse source ;
  - retard de tête : écart entre la tête de la victime et celle du producteur et de la référence ;
  - durée d'import des blocs : durée de `engine_newPayload` sur la victime, mesurée par le pilote de consensus ;
  - psutil (CPU des 4 cœurs de la victime, CPU et mémoire de son processus geth), sonde RPC et journal du proxy comme dans le laboratoire RPC.
- **Campagne** : 40 épisodes de 90 s, soit environ 70 min avec les remises en état entre épisodes (4 141 s mesurées) :
  - 8 normaux ;
  - 4 de chaque scénario bénin (16 au total) ;
  - 8 Eclipse (2 variantes × 3 intensités, plus 2 répétitions) ;
  - 8 DoS P2P (3 intensités, répétées).

  Avant chaque épisode, le script attend que le réseau soit revenu à l'état normal : au moins 5 pairs honnêtes, aucun pair attaquant, victime synchronisée, mempool vidé. Fichiers : `data/p2p/p2p_dataset.csv` et `data/p2p/p2p_dataset.json` (plan, horaires, version de geth).
- **Pilote (jeu de développement)** : avant la campagne, 6 épisodes de mise au point ont servi à vérifier le laboratoire : normal, DoS P2P fort, Eclipse au redémarrage, Eclipse par occupation, redémarrage, dégradation réseau. Ils sont enregistrés à part (`data/p2p/p2p_pilot.csv`) et **exclus de l'évaluation**. Le pilote a révélé que l'Eclipse au redémarrage échouait sans la moitié *beacon* : la victime déconnectait les attaquants (0,2 pair attaquant en moyenne). Après la correction, 2 épisodes de contrôle (également exclus) montrent que l'Eclipse au redémarrage prend presque tous les emplacements : 5,8 pairs attaquants sur 6 en moyenne, part de pairs connus 0,09, retard de 25 blocs. L'Eclipse par occupation reste partielle (2,1 pairs attaquants, retard de 23 blocs).

**Profil de preuves « lab_p2p ».** Le pilote a révélé deux écarts entre le jumeau numérique et un vrai réseau, qui rendaient la confirmation du DoS P2P impossible. Nous les avons corrigés **sur le pilote seulement**, et le profil a été figé avant d'évaluer la campagne (`evaguard/tools.py`, `PROFILES`) :

1. **Échelle.** Les planchers absolus des vérifications ont été écrits pour un nœud du réseau principal : import de bloc d'environ 150 ms, CPU saturé à 50 %, sonde RPC à 60 ms. Sur la chaîne du laboratoire (blocs de 2 s, peu de transactions), la ligne de base normale est environ 50 fois plus basse : import d'environ 3 ms, CPU de geth d'environ 1 %, sonde d'environ 1,2 ms. Un plancher absolu masque donc tout effet. Le profil retire ces trois planchers : le seuil devient le quantile 99,5 % des épisodes normaux d'entraînement, comme pour les autres vérifications. Les planchers exprimés en proportions (part de pairs, part du trafic) sont conservés.
2. **Types de messages.** Le jumeau suppose que les annonces de transactions forment environ 65 % du trafic P2P normal. Sur un vrai réseau, elles en forment déjà environ 78 %. La vérification « un type de message domine » ne distingue donc plus une inondation du trafic normal, et la contre-preuve « répartition des messages normale » réfutait de vraies inondations. Le profil les remplace par ce qu'une inondation doit produire : un **volume entrant anormal au point de capture** (compteurs du relais sur le port 30303) et un **pool de transactions inondé** (`txpool.status`). Contre-preuves : volume entrant normal, ou trafic réparti sur de nombreuses sources.

Le plan de preuves de l'Eclipse, la règle de confirmation (3 preuves, 2 sources, aucune contre-preuve) et les modèles ne changent pas. La base RAG n'est pas modifiée non plus, pour que les résultats simulés restent reproductibles. Les résultats simulés et ceux du laboratoire RPC n'utilisent aucun profil.

**Ce qui est réel, ce qui ne l'est pas.** Les nœuds geth, les connexions RLPx, la diffusion des blocs et des transactions, la synchronisation, la prise des emplacements de pairs, l'inondation P2P et toutes les mesures sont réels. Quatre éléments sont simplifiés :

- la couche de consensus est notre pilote minimal (un seul producteur, pas d'attestations ni de finalité, racines *beacon* aléatoires) ;
- la moitié *beacon* de l'Eclipse est modélisée : le pilote cesse d'alimenter la victime ;
- les 15 nœuds partagent une machine (cœurs réservés pour la victime) ;
- l'attaquant et les utilisateurs sont des générateurs que nous avons écrits.

## 5. Détection ML

- **RandomForest supervisé** (300 arbres, poids de classes équilibrés). Il travaille sur 31 caractéristiques : les 15 métriques brutes, l'écart de chaque métrique à sa moyenne sur les 6 fenêtres précédentes, et le churn cumulé sur 3 fenêtres. Il prédit la classe de chaque fenêtre (normal, Eclipse, DoS P2P, inondation RPC). `rf_alert` vaut vrai si P(attaque) ≥ 0,5.
- **IsolationForest** (contamination 1 %), entraîné uniquement sur les fenêtres normales. Il détecte les anomalies inconnues du RandomForest.
- **Déclenchement** : une fenêtre est anormale si RF **ou** IF l'indique. Un incident s'ouvre quand 2 des 3 dernières fenêtres sont anormales, et se ferme après 6 fenêtres calmes.

Le RandomForest seul constitue la **baseline B1**. RF + IF sans agent constitue **B1b**.

## 6. Interprétation : LLM + RAG

### 6.1 Base de connaissances et recherche

Le dossier `evaguard/rag/corpus/` contient 11 fiches en français :

- 3 attaques ;
- 5 événements bénins ;
- 3 références : fonctionnement du nœud, politique de confirmation, état de l'art.

Chaque fiche d'attaque ou d'événement bénin contient une description, une **signature** (direction attendue de chaque métrique), un **plan de preuves**, des **contre-preuves** et des recommandations.

La recherche utilise TF-IDF. La requête est construite à partir des z-scores de l'incident, traduits en tokens de direction (« peer_churn hausse », « rpc_rate stable »…). Les 4 meilleurs documents sont injectés dans le prompt du LLM.

### 6.2 Backends du LLM

| Backend | Usage | Remarque |
|---|---|---|
| `offline` | **utilisé pour les chiffres principaux** | Raisonneur déterministe qui imite le LLM : il compare la signature des documents récupérés aux z-scores observés et produit des hypothèses classées et justifiées. Il est reproductible, gratuit et ne demande aucun GPU. |
| `ollama` | LLM local (`qwen2.5:7b`), **vérifié sur 27 épisodes (section 9.7)** | Même prompt, réponse JSON (température 0). En cas d'erreur, retour automatique au raisonneur hors ligne. |
| `anthropic` | API Claude (`claude-opus-5-5`) | Repli côté serveur activé (`fallbacks="default"`), puis retour au raisonneur hors ligne en cas d'échec. Nécessite `ANTHROPIC_API_KEY`. |

Le backend réellement utilisé est enregistré pour chaque incident et affiché dans le rapport et le tableau de bord.

**Principe méthodologique** : le LLM ne confirme jamais seul une attaque. Il propose et explique des hypothèses, y compris des causes bénignes.

## 7. Agents de corrélation et de confirmation

### 7.1 Corrélation

Pour chaque hypothèse d'attaque :

> score = 0,5 × confiance du LLM + 0,5 × P(type) moyenne du RandomForest depuis l'ouverture

Le score est divisé par 2 si la couche principale de l'attaque (P2P pour Eclipse et DoS, RPC pour l'inondation RPC) est calme. Les hypothèses sous 0,15 ne sont pas testées. La meilleure hypothèse bénigne est conservée comme alternative.

### 7.2 Règle de confirmation

Une hypothèse d'attaque est **confirmée** si et seulement si :

1. au moins **k = 3 preuves concordantes** sont observées ;
2. elles viennent d'au moins **2 sources distinctes** ;
3. **aucune contre-preuve** n'est observée (une observation qui contredit directement le mécanisme de l'attaque, par exemple des pairs majoritairement connus pour Eclipse).

Les seuils sont calibrés sur les fenêtres normales d'entraînement uniquement, jamais sur des attaques (`tools.calibrate`) :

- une preuve « valeur haute » exige une valeur au-dessus du quantile 99,5 % du normal, ou d'un plancher fixé s'il est plus haut (symétriquement pour une valeur basse) ;
- une contre-preuve exige une valeur dans la zone normale (sous le 3ᵉ quartile pour un indicateur qui devrait monter) ;
- une vérification sans donnée est « indisponible » : elle ne compte ni pour ni contre.

L'agent teste H1, puis H2 si H1 est réfutée. Si les preuves sont **insuffisantes**, il recollecte 30 s plus tard tant que l'incident est ouvert (3 nouvelles tentatives au maximum). Sinon, l'incident est **rejeté** et la cause bénigne probable est indiquée.

Exemple réel (épisode 15, Eclipse distribuée d'intensité moyenne) :

- à 06:00, 3 preuves venant d'une seule source (audit des pairs) donnent « insuffisante » ;
- à 06:30, une capture réseau montre qu'une IP source domine le trafic. On obtient 4 preuves de 2 sources : l'attaque est **confirmée** ;
- l'analyse LLM n°1 penchait pour un churn honnête. C'est le recoupement des preuves qui a tranché.

Rapport complet : [`results/reports/eclipse_episode15.md`](../results/reports/eclipse_episode15.md).

![Épisode 15 : Eclipse distribuée, intensité moyenne](../results/figures/example_eclipse.png)

À l'inverse, pour un redémarrage du nœud (épisode 136, bénin inconnu du ML), l'incident est ouvert mais l'agent de corrélation ne retient aucune hypothèse d'attaque (scores ≤ 0,12). L'incident est clos sans alerte. L'explication bénigne finale (« dégradation réseau ») n'est pas la bonne : le rejet est correct, mais l'étiquette bénigne reste approximative.

![Épisode 136 : redémarrage du nœud, rejeté](../results/figures/example_node_restart.png)

## 8. Protocole d'évaluation

- **Unité** : l'épisode de test.
  - Pour un épisode d'attaque : TP si au moins une alerte tombe dans [début, fin + 6 fenêtres], FN sinon.
  - Pour un épisode bénin ou normal : FP s'il y a au moins une alerte, TN sinon.
- **Métriques** :
  - précision, rappel, F1 et taux de FP ;
  - taux de FP sur les bénins inconnus et précision des alertes ;
  - exactitude du type d'attaque ;
  - **délai de détection** (ouverture de l'incident − début de l'attaque) et **délai de confirmation / alerte** (alerte − début) ;
  - appels LLM par épisode ;
  - pour le RAG : bon document dans le top-4 et exactitude de H1.
- **Protocoles** :
  - **ouvert** : réaliste. Redémarrage, dégradation réseau et rattrapage d'indexeur sont **exclus de l'entraînement ML** et n'apparaissent qu'en test, comme en production où l'on ne peut pas tout anticiper.
  - **fermé** : borne optimiste. Tous les scénarios sont vus à l'entraînement.
- **Graines** : 42 à 46. Chaque graine génère un nouveau jeu de données et réentraîne les modèles. Les résultats sont des moyennes ± écarts-types.
- **Méthodes** :
  - B1 (RF seul) et B1b (RF + IF) ;
  - B2 : ML + LLM/RAG. Le LLM décide seul, et l'alerte est émise si la confiance de H1 (attaque) ≥ 0,5. B2b est sa variante avec déclenchement RF seul ;
  - la proposition ;
  - 10 ablations.
- **Reproduction** : `python -X utf8 scripts/run_all.py` (environ 70 s).
- **Laboratoire réel** (section 9.8) : 36 épisodes seulement, donc pas de découpage fixe entraînement / test.
  - **Validation croisée à 4 plis** par épisode, stratifiée par scénario et intensité. Chaque épisode est testé une fois, par un détecteur entraîné et calibré sur les 3 autres plis.
  - **Protocole ouvert** : le rattrapage d'indexeur et le redémarrage ne sont jamais utilisés à l'entraînement.
  - **Rien n'est ajusté** sur ces données : mêmes modèles, mêmes planchers de seuils, même règle de confirmation. Seule la durée des fenêtres change (2 s).
  - Mêmes métriques, calculées sur les 36 épisodes de test regroupés. Méthodes : B1, B1b, B2, la proposition et 3 ablations.
  - Reproduction : `python -X utf8 scripts/lab_evaluate.py`.
- **Laboratoire P2P** (section 9.9) : même protocole sur 40 épisodes (validation croisée à 4 plis, protocole ouvert : redémarrage et dégradation réseau jamais vus à l'entraînement). Seul le profil de preuves « lab_p2p », figé sur le pilote, change (section 4.6). Un **contrôle du surapprentissage** évalue aussi chaque modèle sur ses propres épisodes d'entraînement. Reproduction : `python -X utf8 scripts/p2p_evaluate.py`.

## 9. Résultats

### 9.1 Comparaison principale (protocole ouvert)

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai détection | Délai alerte | Appels LLM / ép. |
|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0,880 | 1,000 | 0,935 ± 0,035 | 10,9 % | 21,3 % | 13,4 s | 13,4 s | 0 |
| B1b : ML seul (RF + IF) | 0,509 | 0,996 | 0,674 ± 0,005 | 74,0 % | 100 % | 11,0 s | 11,0 s | 0 |
| B2 : ML + LLM/RAG | 0,863 | 1,000 | 0,926 ± 0,016 | 12,3 % | 25,3 % | 10,8 s | 23,7 s | 2,23 |
| B2b : ML (RF) + LLM/RAG | 0,897 | 1,000 | 0,945 ± 0,031 | 9,1 % | 20,0 % | 13,4 s | 23,9 s | 0,75 |
| **EVA-Guard (proposition)** | **0,985** | 0,970 | **0,977 ± 0,014** | **1,1 %** | **2,7 %** | 10,7 s | 22,5 s | 2,36 |

![Comparaison principale](../results/figures/main_results.png)

En protocole ouvert, EVA-Guard divise le taux de faux positifs par **10 environ** (1,1 % contre 10,9 % pour B1 et 12,3 % pour B2), avec le meilleur F1. Il perd 3 points de rappel : 8 attaques sur 270 sont manquées, principalement des Eclipse faibles et distribuées dont les preuves restent sous les seuils. Le type d'attaque est toujours correct quand l'attaque est détectée.

### 9.2 Taux d'alerte par scénario (protocole ouvert)

| Méthode | Eclipse | DoS P2P | Inond. RPC | Redémarrage* | Dégradation* | Pic de tx | Indexeur* | Churn honnête | Normal |
|---|---|---|---|---|---|---|---|---|---|
| B1 | 100 % | 100 % | 100 % | 0 % | 0 % | 10 % | 64 % | 2 % | 0 % |
| B1b | 100 % | 99 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 9 % |
| B2 | 100 % | 100 % | 100 % | 0 % | 0 % | 10 % | 76 % | 0 % | 0 % |
| **EVA-Guard** | 94 % | 99 % | 98 % | 0 % | 0 % | **0 %** | **8 %** | 0 % | 0 % |

\* bénin inconnu du ML en protocole ouvert. Pour les attaques, la valeur est le taux de détection ; pour les autres scénarios, c'est le taux de fausses alertes.

![Taux par scénario, protocole ouvert](../results/figures/scenario_rates_open.png)

Le cas décisif est le **rattrapage d'indexeur**, un trafic RPC lourd et inédit qui ressemble à une inondation RPC :

- B1 le prend pour une attaque dans 64 % des cas ;
- B2 dans 76 % des cas : le LLM, guidé par la ressemblance des signatures, renforce l'erreur au lieu de la corriger ;
- EVA-Guard descend à 8 %. Les journaux du proxy montrent un client **connu** : la contre-preuve « clients RPC connus et autorisés » bloque la confirmation.

### 9.3 Délais et intensité

| Attaque (EVA-Guard) | Délai de détection | Délai d'alerte confirmée |
|---|---|---|
| Eclipse | 12,9 s | 24,2 s |
| DoS P2P | 9,6 s | 22,7 s |
| Inondation RPC | 9,8 s | 20,7 s |

![Délais](../results/figures/delays.png)

La confirmation ajoute environ **12 s** (une à deux collectes de preuves) par rapport à l'ouverture de l'incident, et environ 9 s par rapport à B1. Le rappel d'EVA-Guard est de 100 % en intensité forte, 98,9 % en moyenne et 92,2 % en faible. B1 et B2 restent à 100 %, mais au prix de faux positifs dix fois plus nombreux.

![Rappel selon l'intensité](../results/figures/intensity_recall.png)

### 9.4 Protocole fermé

Quand le ML a vu tous les scénarios à l'entraînement :

- B1 atteint un F1 de 0,989 (taux de FP 1,7 %) ;
- B2b atteint 0,996 ;
- EVA-Guard reste à 0,977, car ses performances ne dépendent pas de ce que le ML a vu.

Sur des données familières, un classifieur supervisé est donc très difficile à battre. EVA-Guard y paie le coût de la confirmation (quelques attaques faibles manquées, délai plus long). La comparaison honnête est donc : **EVA-Guard est plus robuste quand le monde change**, pas meilleur partout.

### 9.5 Qualité de l'interprétation (RAG)

- Le bon document est dans le top-4 RAG pour **99,4 %** des incidents.
- La première hypothèse (H1) est correcte dans **83,7 %** des cas avec RAG, contre **47,3 %** sans RAG. Sans RAG, l'interprète compare les z-scores à toutes les signatures sans contexte.

### 9.6 Étude d'ablation (protocole ouvert)

| Variante | F1 | Taux FP | Délai alerte | Lecture |
|---|---|---|---|---|
| EVA-Guard complet | 0,977 | 1,1 % | 22,5 s | référence |
| sans confirmation | 0,938 | 10,0 % | 15,0 s | **la confirmation apporte l'essentiel du gain** sur les faux positifs |
| sans contre-preuves | 0,971 | 2,9 % | 21,6 s | les contre-preuves divisent le taux de FP par 2,6 |
| k = 2 preuves | 0,979 | 1,1 % | 19,3 s | ici équivalent et 3 s plus rapide ; marge de sécurité plus faible |
| k = 4 preuves | 0,947 | 0,3 % | 29,0 s | plus strict : moins de FP mais rappel 0,90 et délai plus long |
| sans nouvelle tentative | 0,758 | 0 % | 11,3 s | **indispensable** : les preuves arrivent progressivement (rappel 0,61 sans) |
| 1 source suffit | 0,977 | 1,1 % | 21,7 s | aucun effet ici : les plans de preuves couvrent déjà plusieurs sources |
| sans RAG | 0,977 | 1,1 % | 22,5 s | H1 est souvent fausse sans RAG (47 %), mais l'agent teste aussi H2 et les preuves rattrapent l'erreur |
| sans corrélation | 0,977 | 1,1 % | 22,9 s | effet négligeable sur ces données |
| H1 seulement | 0,977 | 1,1 % | 22,5 s | effet négligeable sur ces données |
| détection RF seule (sans IF) | 0,976 | 1,1 % | 22,1 s | même F1, détection 2,6 s plus lente, 2,7 fois moins d'appels LLM |

![Ablation, protocole ouvert](../results/figures/ablation_open.png)

### 9.7 Vérification avec un vrai LLM (Ollama, `qwen2.5:7b`)

Les chiffres précédents utilisent le raisonneur hors ligne. Pour vérifier que les conclusions n'en dépendent pas, le pipeline a été rejoué avec un vrai LLM local.

- **Modèle** : `qwen2.5:7b`, servi par Ollama. Il est quantifié sur 4 bits et tourne sur un GPU portable RTX 4060 (8 Go), à température 0.
- **Sous-ensemble** : 27 épisodes de test (graine 42, protocole ouvert, 3 épisodes par scénario), soit 9 attaques et 18 négatifs.
- **Comparaison** : les mêmes épisodes sont rejoués avec le raisonneur hors ligne.
- **Script** : `scripts/llm_check.py`. Résultats bruts : `results/llm_ollama/`.

| Backend | Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai alerte |
|---|---|---|---|---|---|---|---|
| — (pas de LLM) | B1 : ML seul | 0,900 | 1,000 | 0,947 | 5,6 % | 11,1 % | 15,6 s |
| hors ligne | B2 : ML + LLM/RAG | 0,750 | 1,000 | 0,857 | 16,7 % | 22,2 % | 36,7 s |
| `qwen2.5:7b` | B2 : ML + LLM/RAG | 0,714 | **0,556** | **0,625** | 11,1 % | 22,2 % | 16,0 s |
| hors ligne | EVA-Guard | 1,000 | 0,889 | 0,941 | 0 % | 0 % | 33,8 s |
| `qwen2.5:7b` | **EVA-Guard** | **1,000** | **0,889** | **0,941** | **0 %** | **0 %** | 33,8 s |

| Appels au LLM (`qwen2.5:7b`) | Valeur |
|---|---|
| Appels | 167 |
| Réponses inutilisables, donc repli sur le raisonneur hors ligne | 16 (9,6 %) : aucun identifiant de document valide dans le JSON |
| Latence par appel (médiane / 90e centile) | 8,3 s / 9,9 s |
| H1 correcte (première analyse de l'incident qui couvre l'événement) | 70,8 % (hors ligne : 83,3 %) |
| H1 = une attaque, alors que l'épisode est bénin | 51 % des appels (hors ligne : 6 %) |

Les délais d'alerte sont en temps simulé : ils n'incluent pas la latence du LLM.

**Lecture.**

1. **Les décisions d'EVA-Guard ne changent pas.** Les alertes et les délais sont identiques, avec 0 faux positif. Pourtant, `qwen2.5:7b` interprète moins bien que le raisonneur hors ligne. Sur les épisodes bénins, il propose une attaque comme première hypothèse dans la moitié des appels. Par exemple, il classe le rattrapage d'indexeur en inondation RPC dans 100 % des cas, et le redémarrage en Eclipse une fois sur deux. Les preuves et les contre-preuves rejettent ces hypothèses. C'est le comportement attendu de l'architecture : le LLM propose, les preuves décident.
2. **B2 dépend fortement du LLM.** Avec `qwen2.5:7b`, B2 manque 4 attaques sur 9, dont les 3 attaques Eclipse. Sa première hypothèse est pourtant juste (Eclipse), mais sa confiance reste sous le seuil de 0,5, car le modèle répartit sa confiance entre plusieurs hypothèses. Par exemple, sur l'épisode Eclipse n° 15, il donne 0,45 à Eclipse, 0,35 à la dégradation réseau et 0,20 au redémarrage. Le F1 de B2 passe de 0,857 à 0,625. Un système qui décide sur la confiance du LLM hérite de son calibrage.
3. **Coût.** Un appel prend environ 8 s sur un GPU portable, et il y a environ 3 appels par épisode dans ce sous-ensemble. C'est compatible avec le rythme de collecte (une nouvelle tentative toutes les 30 s), mais une file d'attente serait nécessaire pour surveiller plusieurs nœuds.
4. **Portée.** Avec 27 épisodes, une graine et un seul modèle de 7 milliards de paramètres, c'est un contrôle de cohérence, pas une évaluation complète. Les décisions identiques montrent aussi que, sur ces données, le LLM sert surtout à **expliquer**, ce qui est cohérent avec l'ablation « sans RAG » (section 9.6).

### 9.8 Résultats sur le laboratoire réel

**Protocole.** Les 36 épisodes réels de la section 4.5 sont évalués en validation croisée à 4 plis par épisode : chaque épisode est testé une fois, par des modèles entraînés sur les 3 autres plis. Le protocole est ouvert : le redémarrage de geth et le rattrapage d'indexeur n'apparaissent jamais à l'entraînement. Le code, les hyperparamètres, les planchers de seuils et la règle de confirmation sont ceux de l'expérience simulée. Les détecteurs sont réentraînés et les seuils recalibrés sur les fenêtres réelles du pli d'entraînement. **Aucun paramètre n'a été ajusté après avoir vu ces résultats.** Script : `scripts/lab_evaluate.py`. Résultats bruts : `results/lab/`.

| Mesures réelles (fenêtres de l'événement) | Épisodes | Requêtes/s | Latence p95 | Part du 1er client | Part de clients connus | Latence de la sonde | CPU geth |
|---|---|---|---|---|---|---|---|
| Normal | 9 | 24 | 1,5 ms | 0,25 | 1,00 | 1,2 ms | 0,5 % |
| Pic de transactions | 5 | 62 | 1,9 ms | 0,35 | 1,00 | 1,2 ms | 1,2 % |
| Rattrapage d'indexeur | 5 | 1 209 | 5,0 ms | 0,98 | 1,00 | 0,8 ms | 29 % |
| Redémarrage de geth | 5 | 15 | 1 130 ms | 0,28 | 1,00 | 573 ms | 4,6 % |
| Inondation lourde | 6 | 69 | 163 ms | 0,65 | 0,35 | 5,4 ms | **76 %** |
| Inondation légère | 3 | 2 417 | 1,2 ms | 0,99 | 0,01 | 1,1 ms | 12 % |
| Inondation distribuée | 3 | 3 540 | 2,8 ms | 0,06 | 0,01 | 2,2 ms | 16 % |

Pendant un redémarrage, 24 % des requêtes échouent en moyenne. Les inondations légère et distribuée envoient 35 à 50 fois plus de requêtes que la lourde, mais des requêtes bon marché : geth les absorbe (latence p95 inférieure à 3 ms). Seule l'inondation lourde dégrade vraiment le nœud.

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai alerte | Appels LLM / épisode | VP / FN / FP / VN |
|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0,75 | **1,00** | **0,86** | 17 % | 30 % | 2,0 s | 0 | 12 / 0 / 4 / 20 |
| B1b : ML seul (RF + IF) | 0,48 | 1,00 | 0,65 | 54 % | 100 % | 1,8 s | 0 | 12 / 0 / 13 / 11 |
| B2 : ML + LLM/RAG | 0,35 | 0,58 | 0,44 | 54 % | 100 % | 1,7 s | 1,11 | 7 / 5 / 13 / 11 |
| **EVA-Guard** | **1,00** | 0,33 | 0,50 | **0 %** | **0 %** | 2,0 s | 2,17 | 4 / 8 / 0 / 24 |
| sans contre-preuves | 0,44 | 0,33 | 0,38 | 21 % | 50 % | 2,0 s | 1,83 | 4 / 8 / 5 / 19 |
| 1 source suffit | 1,00 | 0,33 | 0,50 | 0 % | 0 % | 2,0 s | 2,17 | 4 / 8 / 0 / 24 |
| sans confirmation | 0,52 | 1,00 | 0,69 | 46 % | 90 % | 2,3 s | 0,78 | 12 / 0 / 11 / 13 |

Les délais sont mesurés depuis le début réel de l'événement, avec des fenêtres de 2 s : un délai de 2,0 s correspond à une seule fenêtre.

| Taux d'alerte par scénario | Inondation RPC | Pic de tx | Rattrapage d'indexeur* | Redémarrage* | Normal |
|---|---|---|---|---|---|
| B1 : ML seul | 100 % | 20 % | 60 % | 0 % | 0 % |
| B2 : ML + LLM/RAG | 58 % | 40 % | 100 % | 100 % | 11 % |
| **EVA-Guard** | 33 % | **0 %** | **0 %** | **0 %** | **0 %** |
| sans contre-preuves | 33 % | 0 % | 0 % | 100 % | 0 % |
| sans confirmation | 100 % | 40 % | 80 % | 100 % | 0 % |

\* jamais vu à l'entraînement. Inondation : taux de détection. Autres colonnes : taux de fausses alertes.

| Inondation RPC détectée | lourde faible | lourde moyenne | lourde forte | légère (3 intensités) | distribuée (3 intensités) |
|---|---|---|---|---|---|
| B1 : ML seul | 100 % | 100 % | 100 % | 100 % | 100 % |
| B2 : ML + LLM/RAG | 0 % | 50 % | 0 % | 100 % | 100 % |
| **EVA-Guard** | 0 % | **100 %** | **100 %** | 0 % | 0 % |

![Laboratoire réel : détection par type d'inondation](../results/lab/figures/lab_detection_by_variant.png)

**Ce que montrent les preuves.** Le tableau suivant donne, pour chaque type d'inondation, la part des épisodes où chaque vérification de l'agent de confirmation est positive (dernière vérification pendant l'événement).

| Vérification (source) | Lourde (6) | Légère (3) | Distribuée (3) |
|---|---|---|---|
| Un client domine les requêtes (journaux du proxy) | 100 % | 100 % | 0 % |
| Requêtes de clients inconnus (journaux du proxy) | 100 % | 100 % | 100 % |
| Saturation CPU de geth, > 50 % (processus geth) | 67 % | 0 % | 0 % |
| Latence de la sonde, > 60 ms (sonde externe) | 0 % | 0 % | 0 % |
| Erreurs RPC ou échecs de la sonde | 0 % | 0 % | 0 % |
| *Contre-preuve* : requêtes réparties entre clients | 0 % | 0 % | **100 %** |
| *Contre-preuve* : clients connus et autorisés | 0 % | 0 % | 0 % |

![Inondation lourde réelle (forte) : confirmée à 28 s, une fenêtre après le début](../results/lab/figures/lab_flood_heavy.png)

![Inondation distribuée réelle (forte) : détectée mais réfutée par la contre-preuve « requêtes réparties »](../results/lab/figures/lab_flood_distributed.png)

**Lecture.**

1. **Zéro fausse alerte réelle pour EVA-Guard.** Sur les 24 épisodes négatifs, EVA-Guard ne lève aucune alerte. B1 se trompe sur 3 rattrapages d'indexeur sur 5 et sur 1 pic de transactions. Le rattrapage d'indexeur est un événement réel, jamais vu à l'entraînement, qui ressemble à une inondation : plus de 1 000 requêtes/s, venant d'un seul client, avec 29 % de CPU geth. La contre-preuve « clients connus et autorisés » le rejette à chaque fois. Le redémarrage montre le rôle des contre-preuves : sans elles, 3 preuves (erreurs RPC, latence et échecs de la sonde) venant de 2 sources suffisent à « confirmer » une inondation, et les 5 redémarrages deviennent de fausses alertes.
2. **Seules les inondations qui dégradent le nœud sont confirmées.** EVA-Guard confirme les 4 inondations lourdes moyennes et fortes : CPU geth de 73 à 86 % et latence p95 de 110 à 240 ms. Chaque fois, l'alerte tombe en une fenêtre, avec 3 preuves de 2 sources (journaux du proxy et processus geth). Les inondations lourdes faibles laissent geth autour de 45 % de CPU : le seuil de 50 % n'est pas atteint, il reste 2 preuves d'une seule source, et EVA-Guard ne confirme pas.
3. **Les inondations légères ne laissent pas assez de preuves.** Un seul client inconnu envoie 2 000 à 3 000 requêtes/s, mais geth les absorbe sans perte de service. Seuls les journaux du proxy voient l'attaque : 2 preuves, une source. La règle « 2 sources indépendantes » refuse de confirmer. L'ablation « 1 source suffit » ne change rien ici, car il manque aussi une troisième preuve.
4. **Les inondations distribuées sont réfutées à tort.** Réparties sur 16 adresses, elles déclenchent la contre-preuve « requêtes réparties entre clients ». Cette contre-preuve venait du jumeau numérique, où l'inondation RPC part toujours d'un petit nombre de clients. Sur des données réelles, elle ne distingue pas 16 attaquants inconnus d'un trafic organique réparti. Le rapport d'incident propose alors à tort le rattrapage d'indexeur comme explication bénigne (`results/lab/reports/lab_flood_distributed.md`). C'est un **défaut du plan de preuves**, pas de l'architecture : la part de clients connus (moins de 1 %) suffirait à lever l'ambiguïté. Nous ne l'avons pas corrigé, pour ne pas ajuster la méthode sur les données de test.
5. **B2 fait pire que B1.** Le raisonneur hors ligne propose une inondation RPC pour presque tout trafic RPC inhabituel : il alerte sur les 5 redémarrages et les 5 rattrapages d'indexeur. Il ne retient en revanche pas l'inondation comme première hypothèse pour 5 des 6 inondations lourdes. On retrouve, sur des données réelles, le constat de la section 9.7 : sans vérification, le LLM n'est pas un filtre.

**Bilan.** Sur un vrai nœud, EVA-Guard garde sa propriété principale : **aucune fausse alerte, y compris sur des événements bénins réels jamais vus**. Les alertes qu'il lève sont expliquées par des mesures réelles (exemples : `results/lab/reports/`). En revanche, son rappel tombe à 0,33 et son F1 (0,50) est inférieur à celui de B1 (0,86). La règle de confirmation ne confirme que les inondations qui dégradent le nœud ou laissent des traces dans au moins 2 sources. Sur un nœud seul, sans pairs ni capture réseau, la moitié des observables de preuve manque (section 11). Ce laboratoire est petit (36 épisodes, 12 attaques) : il montre une tendance, pas une mesure précise.

### 9.9 Résultats sur le laboratoire P2P (Eclipse et DoS P2P réels)

**Protocole.** Les 40 épisodes réels de la section 4.6 sont évalués comme ceux du laboratoire RPC : validation croisée à 4 plis par épisode, protocole ouvert (le redémarrage et la dégradation réseau ne sont jamais vus à l'entraînement). Les modèles sont réentraînés et les seuils recalibrés sur les seules fenêtres réelles du pli d'entraînement, sans mélange avec les données simulées. L'agent de confirmation utilise le profil « lab_p2p », figé sur le pilote avant la campagne. **Aucun paramètre n'a été ajusté après avoir vu ces résultats.** Script : `scripts/p2p_evaluate.py` (7 s). Résultats bruts : `results/p2p/`.

| Mesures réelles (fenêtres de l'événement) | Épisodes | Pairs | Part de pairs connus | Diversité des /24 | Retard max (blocs) | Messages P2P/s | Entrée (ko/s) | Part de la 1re adresse | CPU geth | Import de bloc | Sonde RPC |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Normal | 8 | 5,0 | 1,00 | 1,00 | 0 | 42 | 53 | 0,25 | 0,8 % | 3,5 ms | 1,1 ms |
| Pic de transactions | 4 | 4,4 | 1,00 | 1,00 | 0 | 487 | 639 | 0,25 | 4,9 % | 18,3 ms | 1,1 ms |
| Rotation des pairs | 4 | 3,6 | 1,00 | 1,00 | 0 | 36 | 47 | 0,38 | 0,8 % | 3,4 ms | 1,0 ms |
| Redémarrage | 4 | 1,3 | 1,00 | 1,00 | 5 | 8 | 94 | 0,82 | 9,6 % | 3,9 ms | 715 ms |
| Dégradation réseau | 4 | 4,1 | 1,00 | 1,00 | 0 | 42 | 54 | 0,29 | 0,6 % | 3,2 ms | 1,1 ms |
| Eclipse au redémarrage | 4 | 5,7 | **0,33** | **0,51** | **28** | 61 | 108 | 0,20 | 1,7 % | 2,9 ms | 91 ms |
| Eclipse par occupation | 4 | 6,5 | 0,67 | 0,82 | **25** | 56 | 74 | 0,23 | 0,8 % | 3,0 ms | 1,1 ms |
| DoS P2P | 8 | 6,0 | 0,83 | 1,00 | 0 | **609** | **924** | **0,60** | **9,4 %** | **40 ms** | 1,3 ms |

Les attaques laissent des traces réelles et différentes. Pendant l'Eclipse au redémarrage, les nœuds attaquants occupent en moyenne 3,8 emplacements sur 7 (jusqu'à 5,6 à l'intensité forte), la part de pairs connus tombe à 0,33 et la victime prend jusqu'à 28 blocs de retard. L'Eclipse par occupation reste partielle : les attaquants ne prennent que 1,6 à 3 emplacements, car les pairs honnêtes se reconnectent aussi. Le DoS P2P multiplie le trafic entrant par 17 et l'import de bloc par 12. Le pic légitime de transactions ressemble beaucoup au DoS P2P (trafic ×12, import ×5), mais ses transactions arrivent de tous les pairs honnêtes : la part de la première adresse reste à 0,25.

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai détection | Délai alerte | Appels LLM / épisode | VP / FN / FP / VN |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0,65 | 0,94 | 0,77 | 33 % | 50 % | 5,2 s | 5,2 s | 0 | 15 / 1 / 8 / 16 |
| B1b : ML seul (RF + IF) | 0,55 | **1,00** | 0,71 | 54 % | 75 % | 4,6 s | 4,6 s | 0 | 16 / 0 / 13 / 11 |
| B2 : ML + LLM/RAG | **1,00** | 0,12 | 0,22 | **0 %** | **0 %** | 2,0 s | 11,0 s | 2,90 | 2 / 14 / 0 / 24 |
| **EVA-Guard** | 0,82 | 0,88 | **0,85** | 12 % | **0 %** | 3,1 s | 5,7 s | 1,77 | 14 / 2 / 3 / 21 |
| sans contre-preuves | 0,78 | 0,88 | 0,82 | 17 % | 0 % | 3,1 s | 5,7 s | 1,70 | 14 / 2 / 4 / 20 |
| 1 source suffit | 0,82 | 0,88 | 0,85 | 12 % | 0 % | 3,1 s | 5,7 s | 1,77 | 14 / 2 / 3 / 21 |
| sans confirmation | 1,00 | 0,31 | 0,48 | 0 % | 0 % | 2,0 s | 8,0 s | 2,73 | 5 / 11 / 0 / 24 |

| Taux d'alerte par scénario | Eclipse | DoS P2P | Pic de tx | Rotation des pairs | Redémarrage* | Dégradation réseau* | Normal |
|---|---|---|---|---|---|---|---|
| B1 : ML seul | 100 % | 88 % | 75 % | 0 % | 100 % | 0 % | 12 % |
| B1b : ML seul (RF + IF) | 100 % | 100 % | 100 % | 25 % | 100 % | 50 % | 25 % |
| B2 : ML + LLM/RAG | 12 % | 12 % | 0 % | 0 % | 0 % | 0 % | 0 % |
| **EVA-Guard** | 75 % | **100 %** | 75 % | **0 %** | **0 %** | **0 %** | **0 %** |
| sans contre-preuves | 75 % | 100 % | 100 % | 0 % | 0 % | 0 % | 0 % |
| sans confirmation | 0 % | 62 % | 0 % | 0 % | 0 % | 0 % | 0 % |

\* jamais vu à l'entraînement. Attaques : taux de détection. Autres colonnes : taux de fausses alertes.

| Attaque détectée | Occupation faible | Occupation moyenne | Occupation forte | Redémarrage faible | Redémarrage moyenne | Redémarrage forte | DoS 200 tx/s | DoS 450 tx/s | DoS 800 tx/s |
|---|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 50 % | 100 % | 100 % |
| B2 : ML + LLM/RAG | 0 % | 0 % | 0 % | 100 % | 0 % | 0 % | 0 % | 0 % | 33 % |
| **EVA-Guard** | 0 % | 0 % | **100 %** | **100 %** | **100 %** | **100 %** | **100 %** | **100 %** | **100 %** |

Eclipse : 2, 4 ou 6 nœuds attaquants (faible, moyenne, forte). Épisodes par case : 1 ou 2 pour l'Eclipse, 2 ou 3 pour le DoS P2P.

![Laboratoire P2P : détection par type d'attaque](../results/p2p/figures/p2p_detection_by_type.png)

**Ce que montrent les preuves.** Part des épisodes d'attaque où chaque vérification de l'agent de confirmation est positive, sur l'hypothèse qui correspond à l'attaque (dernière vérification pendant l'attaque).

| Vérification (source) | Eclipse par occupation (4) | Eclipse au redémarrage (4) |
|---|---|---|
| Retard de tête (Sync) | 100 % | 75 % |
| Tête figée (Sync) | 50 % | 25 % |
| Un /24 concentre les pairs (audit P2P) | 50 % | 100 % |
| Faible diversité des /24 (audit P2P) | 25 % | 75 % |
| Pairs inconnus (audit P2P) | 50 % | 100 % |
| Une adresse domine le trafic (réseau) | 0 % | 25 % |
| *Contre-preuves* : pairs connus, diversité normale | 0 % | 0 % |

| Vérification (source) | DoS P2P (8) |
|---|---|
| Une adresse domine le trafic entrant (réseau) | 100 % |
| Volume entrant anormal (réseau) | 100 % |
| Pool de transactions inondé (mempool) | 100 % |
| Import de bloc lent (Sync) | 100 % |
| Saturation CPU de geth (système) | 88 % |
| Latence de la sonde RPC (sonde) | 0 % |
| *Contre-preuves* : trafic réparti, volume normal | 0 % |

![Eclipse au redémarrage réelle : les nœuds attaquants prennent les emplacements, la victime prend du retard](../results/p2p/figures/p2p_eclipse_restart.png)

![DoS P2P réel : inondation de transactions par un pair](../results/p2p/figures/p2p_dos.png)

![Redémarrage réel du nœud : B1 alerte, EVA-Guard rejette](../results/p2p/figures/p2p_restart.png)

**Contrôle du surapprentissage.** Avec environ 30 épisodes d'entraînement par pli, un modèle peut apprendre les épisodes par cœur au lieu des attaques. Pour le vérifier, chaque modèle est aussi évalué sur ses **propres** épisodes d'entraînement. La colonne « test, scénarios vus » retire les deux bénins jamais vus, dont l'effet relève du monde ouvert et non du surapprentissage. Diagnostic seulement : rien n'est réajusté.

| Méthode | F1 entraînement | F1 test, scénarios vus | F1 test | F1 test par pli | Taux FP entraînement | Taux FP test | Rappel entraînement | Rappel test |
|---|---|---|---|---|---|---|---|---|
| B1 : ML seul | 1,00 | 0,86 | 0,77 | 0,73 – 0,80 | 0 % | 33 % | 1,00 | 0,94 |
| **EVA-Guard** | 0,90 | 0,85 | 0,85 | 0,50 – 1,00 | 6 % | 12 % | 0,88 | 0,88 |

Le RandomForest seul, fenêtre par fenêtre (F1 macro sur normal / Eclipse / DoS P2P), passe de 1,00 à l'entraînement à 0,85 en test (plis : 0,81 à 0,92).

**Lecture.**

1. **Le meilleur compromis sur de vraies attaques P2P.** EVA-Guard obtient le meilleur F1 (0,85). Il détecte les 8 DoS P2P et les 4 Eclipses au redémarrage, en 5,7 s en moyenne. B1 a un meilleur rappel (0,94), mais au prix de 8 fausses alertes sur 24 épisodes négatifs contre 3.
2. **Aucune fausse alerte sur les bénins inconnus.** B1 prend les 4 redémarrages réels pour des attaques : la victime perd ses pairs, sa sonde RPC passe à 715 ms et le trafic restant vient d'une seule adresse. EVA-Guard les rejette tous : les pairs qui reviennent sont connus et répartis sur plusieurs /24, et ces deux contre-preuves réfutent l'Eclipse. Même sans elles, il ne resterait que 2 preuves.
3. **Les Eclipses partielles sont manquées.** Par occupation faible et moyenne (2 et 4 nœuds attaquants), l'attaquant ne tient en moyenne que 1,6 à 1,8 emplacement sur 7. La victime garde des pairs honnêtes : la part de pairs connus reste à 0,70 et la diversité des /24 à 0,85. Seule la source « Sync » voit l'attaque (retard de 14 à 18 blocs, tête figée) : 2 preuves, une source, donc pas de confirmation. B1 les détecte, car le retard de tête suffit au RandomForest. C'est le même compromis que dans le laboratoire RPC : EVA-Guard ne confirme que ce que 2 sources indépendantes confirment.
4. **3 pics légitimes sur 4 sont confirmés à tort comme DoS P2P.** C'est la principale faiblesse mesurée. Un pic légitime produit 4 des 6 preuves du DoS : volume entrant anormal, mempool inondé, import lent, CPU. Ces preuves viennent de 4 sources. La seule vérification qui les distingue, « une adresse domine le trafic », est bien négative (part de 0,19 à 0,35 contre 0,48 à 0,87 pour un vrai DoS). Mais la règle de confirmation traite une preuve absente comme neutre : seule une **contre-preuve** peut réfuter. Or la contre-preuve « trafic réparti » ne se déclenche que si le trafic est *plus* réparti que la normale (part inférieure au quantile 25 %), ce qui n'est arrivé que pour un pic sur 4. Ce n'est pas un défaut de l'architecture mais du plan de preuves : il faudrait rendre la concentration des sources **obligatoire** pour le DoS P2P, ou déclencher la contre-preuve dès que la part reste dans la plage normale. Nous ne l'avons pas corrigé, pour ne pas ajuster la méthode sur les données de test.
5. **Les contre-preuves restent utiles.** Sans elles, le 4e pic légitime est aussi confirmé (taux FP de 17 %). L'ablation « 1 source suffit » ne change rien ici : les Eclipses partielles manquent aussi d'une troisième preuve.
6. **B2 n'alerte presque jamais.** Sur ces données réelles, le raisonneur hors ligne propose presque toujours une explication bénigne en première hypothèse (pic légitime, rotation des pairs, dégradation réseau) : au premier incident, H1 n'est la bonne attaque pour aucune des 16 attaques. B2, qui suit H1, n'a donc aucune fausse alerte mais ne détecte que 2 attaques sur 16. EVA-Guard teste quand même l'attaque que l'agent de corrélation retient en fusionnant le LLM et le score ML, et ce sont les preuves qui tranchent. L'ablation « sans confirmation » détecte 5 attaques sur 16. Ici, le LLM sert à **expliquer** ; la vérification par preuves décide.
7. **Pas de surapprentissage marqué du système.** Le RandomForest mémorise ses épisodes d'entraînement (F1 1,00), ce qui est attendu avec 30 épisodes. Mais le score du système complet ne baisse que de 0,90 à 0,85 entre entraînement et test : la confirmation par preuves, dont les seuils viennent des seuls épisodes normaux, absorbe cette mémorisation. L'écart de B1 (1,00 contre 0,86 sur les scénarios vus) est bien plus grand. Les scores par pli varient beaucoup (0,50 à 1,00) parce que chaque pli ne compte qu'une dizaine d'épisodes : un seul épisode y change le F1 de plus de 0,1.

**Bilan.** Sur de vraies attaques P2P contre de vrais nœuds geth, EVA-Guard garde sa propriété principale, **aucune fausse alerte sur les événements bénins jamais vus**, et obtient cette fois aussi le meilleur F1. Ses deux faiblesses mesurées, les Eclipses partielles et les pics légitimes de transactions, s'expliquent par le plan de preuves et non par l'architecture. La campagne est petite (40 épisodes, 16 attaques) et une partie de l'Eclipse est modélisée (section 4.6) : ces chiffres montrent une tendance, pas une mesure précise.

## 10. Discussion

**Réponse à la question scientifique.** Oui, dans notre cadre simulé, la confirmation multi-sources distingue mieux une attaque d'une simple anomalie quand le détecteur est confronté à des événements qu'il n'a jamais vus. Le taux de faux positifs passe de 10,9 % (ML seul) ou 12,3 % (ML + LLM/RAG) à 1,1 %. Le F1 passe de 0,935 à 0,977.

**Sur un vrai nœud, le compromis change.** Le laboratoire réel (section 9.8) confirme la force d'EVA-Guard : aucune fausse alerte, y compris sur un rattrapage d'indexeur réel jamais vu, que B1 prend pour une attaque 3 fois sur 5. Mais il révèle aussi son prix : sur un nœud seul, sans pairs ni capture réseau, la moitié des observables manque, et seules les inondations qui dégradent le nœud laissent des preuves dans 2 sources. Le rappel tombe à 0,33 et le F1 (0,50) passe sous celui de B1 (0,86). EVA-Guard privilégie donc la **précision** : il convient à une alerte qui déclenche une action (bannir une adresse, limiter le débit), moins à une surveillance qui doit tout voir. Les deux peuvent coexister : B1 pour signaler, EVA-Guard pour confirmer et agir. Le laboratoire montre aussi qu'un plan de preuves conçu sur un simulateur doit être revu sur données réelles : la contre-preuve « requêtes réparties » réfute à tort une inondation distribuée.

**Sur un vrai réseau P2P, la proposition l'emporte.** Avec de vrais pairs (section 9.9), les preuves viennent de 5 sources (audit P2P, réseau, mempool, Sync, système) au lieu de 3. EVA-Guard y obtient le meilleur F1 (0,85 contre 0,77 pour B1) et aucune fausse alerte sur les bénins inconnus, alors que B1 prend chaque redémarrage pour une attaque. L'architecture tient donc mieux sur un nœud réel connecté que sur un nœud seul. Le laboratoire montre aussi deux limites du plan de preuves. Une Eclipse partielle ne laisse de traces que dans une source. Et l'absence d'une preuve discriminante, comme la concentration des sources pour le DoS, ne suffit pas à réfuter une hypothèse : seule une contre-preuve le peut. Enfin, le contrôle du surapprentissage montre que la confirmation par preuves est plus robuste que le RandomForest seul quand les données d'entraînement sont rares.

**Le LLM seul n'est pas un filtre.** B2 fait légèrement *pire* que B1 en protocole ouvert. Face à une anomalie qui ressemble à une attaque, le LLM produit une explication cohérente… de la mauvaise hypothèse. C'est la limite déjà identifiée pour eX-NIDS : expliquer n'est pas vérifier. La vérification avec `qwen2.5:7b` (section 9.7) va dans le même sens. Le vrai LLM propose souvent une attaque pour un événement bénin, et B2 dépend de son calibrage. Les décisions d'EVA-Guard, elles, restent identiques.

**Ce qui compte dans la proposition** (d'après l'ablation) :

1. la confirmation par preuves ;
2. les nouvelles tentatives, car les preuves d'une attaque naissante arrivent progressivement ;
3. les contre-preuves.

Le RAG améliore beaucoup la qualité de l'explication (H1 correcte 84 % contre 47 %), mais pas la décision finale. La décision repose sur les preuves, et l'agent teste deux hypothèses.

**Coûts** :

- délai d'alerte environ 9 s plus long que B1 ;
- environ 2,4 appels LLM par épisode avec le déclenchement RF + IF. Le déclenchement RF seul réduit ce nombre à 0,86, pour une détection 2,6 s plus lente ;
- 3 points de rappel perdus, surtout sur les attaques Eclipse faibles.

**Explicabilité.** Chaque décision s'accompagne :

- de la trace des agents ;
- des hypothèses avec leur justification ;
- des valeurs mesurées par chaque outil, avec seuil et résultat ;
- d'un rapport en français avec des recommandations.

Exemples : `results/reports/`.

## 11. Limites

1. **Données simulées.** Le jumeau numérique est réaliste dans sa structure : bruit autocorrélé, effets multi-couches, intensités, variantes, événements bénins trompeurs, observables manquants. Mais ses distributions sont choisies par nous. Les chiffres principaux ne valent que pour ce simulateur. Les laboratoires réels (sections 9.8 et 9.9) le confirment : sur de vrais nœuds, les seuils sont recalibrés sur les fenêtres normales réelles, une inondation qui ne dégrade pas le nœud n'y laisse pas assez de preuves pour être confirmée, et deux vérifications conçues sur le simulateur ont dû être remplacées pour le réseau P2P (profil « lab_p2p », section 4.6).
2. **Raisonneur hors ligne.** Les chiffres principaux utilisent un raisonneur déterministe, pas un vrai LLM. Le vrai LLM local (`qwen2.5:7b`) n'a été testé que sur 27 épisodes et une graine (section 9.7). Claude est branché mais n'a pas été évalué. Un vrai LLM se trompe autrement et ne respecte pas toujours le format JSON : c'était le cas pour 9,6 % des appels de `qwen2.5:7b`, et le repli sur le raisonneur hors ligne a alors pris le relais.
3. **Observables de preuve idéalisés.** Dans le simulateur, les outils mesurent directement l'observable, à 4 % de pannes près. Le laboratoire RPC montre la situation réelle d'un nœud seul : 8 des 16 observables sont indisponibles (pas de pairs, pas de nœud de référence, pas de capture réseau). Les preuves d'une inondation RPC y reposent sur trois sources : journaux du proxy, sonde externe et processus geth. Le laboratoire P2P rend les observables P2P disponibles, mais le volume par adresse vient des compteurs de notre relais, pas d'une vraie capture `tshark`.
4. **Laboratoires réels petits et partiellement modélisés.** Les trois attaques ont été exécutées pour de vrai contre nos propres nœuds (sections 4.5 et 4.6), mais :
   - les campagnes sont courtes (36 et 40 épisodes, 12 et 16 attaques) : un épisode change le F1 d'un pli de plus de 0,1 ;
   - la couche de consensus est notre pilote minimal, et la moitié *beacon* de l'Eclipse est modélisée ;
   - les 15 nœuds partagent une machine, sur l'interface locale ;
   - l'attaquant, les utilisateurs et les clients sont nos propres générateurs de trafic ;
   - le DoS P2P se limite à l'inondation de transactions : pas d'inondation de poignées de main RLPx ni de blocs invalides ;
   - le profil « lab_p2p » a été fixé sur un pilote de 6 épisodes, sans ensemble de test indépendant supplémentaire.
5. **Base de connaissances réduite** (11 fiches), plans de preuves et planchers de seuils choisis à la main.

## 12. Perspectives

1. **Plateforme réelle complète** (les laboratoires des sections 4.5 et 4.6 en sont les premières étapes) :
   - remplacer notre pilote de consensus par de vrais clients de consensus (Kurtosis / ethereum-package : Lighthouse, Prysm…), pour exécuter aussi l'Eclipse de la couche *beacon* au lieu de la modéliser ;
   - répartir les nœuds sur plusieurs machines ou conteneurs, avec de vraies adresses et une vraie latence ;
   - ajouter une inondation de poignées de main RLPx et une inondation par blocs ou en-têtes invalides (client modifié) ;
   - capture `tshark` réelle au lieu des compteurs du relais ;
   - campagnes plus longues, avec du trafic réel rejoué depuis les journaux d'un nœud public.
2. **Évaluation complète avec un vrai LLM** :
   - 5 graines et plusieurs modèles (`qwen2.5:14b`, Claude), avec `scripts/llm_check.py --llm ... --limit N` ;
   - calibrage des confiances du LLM, qui pénalise B2 avec `qwen2.5:7b`.
3. **Réponse automatique** après confirmation, avec validation humaine : bannissement du sous-réseau, pairs de confiance, limitation de débit RPC.
4. **Seuils de preuves appris** sur des données réelles et base RAG enrichie (CVE geth, rapports d'incidents).

## Annexe A — Reproduire

```powershell
pip install -r requirements.txt
python -X utf8 scripts/run_all.py              # données, modèles, évaluation, figures, rapports (~70 s)
streamlit run dashboard/app.py                 # tableau de bord
python -X utf8 scripts/build_report.py         # ce rapport en .docx
python -X utf8 scripts/llm_check.py --llm ollama --limit 3   # section 9.7 (Ollama + qwen2.5:7b, ~25 min sur GPU)
```

Laboratoire réel (sections 4.5 et 9.8). Il faut geth 1.17 (binaire officiel go-ethereum), placé dans le `PATH`, dans `../tools/geth-dl/*/` ou indiqué par la variable d'environnement `GETH`. Tout tourne sur 127.0.0.1.

```powershell
pip install psutil
python -X utf8 scripts/lab_record.py --pilot   # essai : 3 épisodes courts (~5 min)
python -X utf8 scripts/lab_record.py           # campagne complète : 36 épisodes (~55 min)
python -X utf8 scripts/lab_record.py --resume  # reprend une campagne interrompue
python -X utf8 scripts/lab_evaluate.py         # évaluation, figures et rapports -> results/lab/
```

Laboratoire P2P (sections 4.6 et 9.9). Même geth 1.17. Le script lance les 15 nœuds, le pilote de consensus, le relais et le proxy, puis arrête tout à la fin. Notre machine : 12 cœurs logiques (cœurs 0 à 3 réservés à la victime, les autres processus sur les cœurs 4 à 11) et 16 Go de mémoire. Avec moins de cœurs, réduire le nombre de nœuds ou l'épinglage dans `lab/p2pnet.py`.

```powershell
python -X utf8 scripts/p2p_record.py --pilot   # essai : 6 épisodes (~10 min), hors jeu de données
python -X utf8 scripts/p2p_record.py --only eclipse:restart:high,node_restart   # quelques épisodes choisis, hors jeu de données
python -X utf8 scripts/p2p_record.py           # campagne complète : 40 épisodes (~80 min)
python -X utf8 scripts/p2p_record.py --resume  # reprend une campagne interrompue
python -X utf8 scripts/p2p_evaluate.py         # évaluation, figures et rapports -> results/p2p/
```

## Annexe B — Structure du code

| Chemin | Rôle |
|---|---|
| `evaguard/config.py` | paramètres : métriques, scénarios, règle de confirmation, LLM |
| `evaguard/simulator.py` | jumeau numérique et génération du jeu de données |
| `evaguard/detection.py` | RandomForest + IsolationForest, segmentation des incidents |
| `evaguard/rag/` | base de connaissances (11 fiches) et recherche TF-IDF |
| `evaguard/llm.py` | backends LLM (hors ligne, Ollama, Claude), prompt, analyse JSON |
| `evaguard/tools.py` | outils d'investigation, preuves, contre-preuves, calibration, profils de preuves (`PROFILES`, dont « lab_p2p ») |
| `evaguard/agents.py` | les 5 agents et l'orchestrateur, rapport d'incident |
| `evaguard/evaluation.py` | baselines, ablations, métriques, protocoles |
| `evaguard/figures.py` | figures du rapport |
| `scripts/run_all.py` | expérience complète |
| `scripts/llm_check.py` | vérification avec un vrai LLM, comparée au raisonneur hors ligne sur les mêmes épisodes |
| `dashboard/app.py` | tableau de bord Streamlit |
| `lab/` | laboratoire réel : nœud geth `--dev`, proxy RPC journalisé, générateurs de trafic (clients, événements bénins, inondation), collecteur |
| `scripts/lab_record.py` | campagne du laboratoire réel -> `data/lab/` |
| `scripts/lab_evaluate.py` | EVA-Guard et baselines sur les données réelles (validation croisée à 4 plis) -> `results/lab/` |
| `lab/p2pnet.py`, `lab/cl_driver.py`, `lab/relay.py` | laboratoire P2P : réseau de 15 nœuds geth, pilote de consensus (API *engine*), relais réseau par adresse source |
| `lab/p2p_traffic.py`, `lab/p2p_collector.py` | laboratoire P2P : transactions signées (utilisateurs, pic, inondation de l'attaquant) et collecteur de la victime |
| `scripts/p2p_record.py` | campagne du laboratoire P2P (Eclipse, DoS P2P, 4 scénarios bénins) -> `data/p2p/` |
| `scripts/p2p_evaluate.py` | EVA-Guard et baselines sur les données P2P (validation croisée à 4 plis) -> `results/p2p/` |
| `results/` | tableaux, figures, exemples de rapports d'incident (`results/lab/` : laboratoire RPC ; `results/p2p/` : laboratoire P2P) |

## Annexe C — Captures d'écran

Les captures ci-dessous viennent des outils du projet, sans montage. Le tableau de bord Streamlit tourne sur 127.0.0.1 et a été capturé avec un navigateur sans interface. Les captures de console sont des rendus du texte stdout réel des scripts : aucune ligne n'est modifiée, et les seuls passages omis sont marqués « […] ». Ils figurent en entier dans les fichiers `summary.md` correspondants.

### C.1 Tableau de bord

![Rejeu d'un épisode Eclipse de test : métriques du nœud et alerte confirmée](captures/dash_eclipse_overview.png)

![Même épisode : trace des cinq agents et preuves mesurées qui mènent à la confirmation](captures/dash_eclipse_agents.png)

![Rattrapage d'indexeur, événement bénin absent de l'entraînement ML : l'incident s'ouvre, mais aucune alerte n'est levée](captures/dash_backfill_overview.png)

![Même épisode : la contre-preuve « clients RPC connus » bloque la confirmation](captures/dash_backfill_agents.png)

![Onglet Résultats : les figures du rapport, calculées à partir de results/](captures/dash_results.png)

![Base de connaissances : les 11 fiches utilisées par le RAG](captures/dash_kb.png)

### C.2 Exécutions

![Évaluation du laboratoire P2P (scripts/p2p_evaluate.py, 40 épisodes) : tableau des méthodes identique à results/p2p/summary.md](captures/console_p2p_evaluate.png)

![Évaluation du laboratoire RPC (scripts/lab_evaluate.py, 36 épisodes) : les avertissements numpy identiques sont regroupés, sans effet sur les chiffres](captures/console_lab_evaluate.png)

![Exécution rapide de toute la chaîne simulée sur une graine (scripts/run_all.py --quick)](captures/console_run_all_quick.png)

![Re-exécution des évaluations comparée aux résultats publiés : seules les durées changent, les CSV sont identiques octet pour octet](captures/console_determinism.png)

## Références

1. Rehman et al. (2026). Eclipse Attack Detection. *Journal of Network and Computer Applications*, 246, 104416. https://doi.org/10.1016/j.jnca.2025.104416
2. Houssel et al. (2026). eX-NIDS. *Computers & Electrical Engineering*, 129, 110826. https://doi.org/10.1016/j.compeleceng.2025.110826 — arXiv:2507.16241
3. Rosa-Bilbao et al. (2025). Ethereum CEP Monitoring. *Computer Standards & Interfaces*, 91, 103882. https://doi.org/10.1016/j.csi.2024.103882
4. Ethereum Foundation. Documentation go-ethereum (geth) : réseau devp2p, API `admin`, métriques. https://geth.ethereum.org/docs
