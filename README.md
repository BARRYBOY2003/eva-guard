# EVA-Guard

**Détection et confirmation agentiques des attaques ciblant les nœuds Ethereum** — mini-projet, matière Blockchain.

Un détecteur ML repère une anomalie sur un nœud geth. Ensuite, cinq agents décident s'il s'agit vraiment d'une attaque : détection (ML) → interprétation (LLM + RAG) → corrélation → confirmation par preuves multi-sources → rapport.

Règle de confirmation : **≥ 3 preuves concordantes, ≥ 2 sources indépendantes, 0 contre-preuve**. Si les preuves sont insuffisantes, l'agent refait une collecte 30 s plus tard, 3 fois au maximum.

Attaques couvertes : **Eclipse**, **DoS par inondation P2P** (obligatoires) et **inondation RPC** (extension).

> **À lire avant tout.** Les données de l'évaluation principale viennent d'un **jumeau numérique simulé** d'un nœud geth, pas d'un vrai réseau. Deux **laboratoires réels** la complètent, entièrement sur 127.0.0.1 et contre nos propres nœuds : un nœud geth seul pour l'inondation RPC, et un réseau privé de 15 nœuds geth pour l'Eclipse et le DoS P2P. Ils sont petits (36 et 40 épisodes), et la moitié consensus de l'Eclipse y est modélisée (notre pilote de consensus cesse d'alimenter la victime). Les chiffres principaux du rapport sont produits par le raisonneur LLM **hors ligne** (déterministe et reproductible). Un vrai LLM local (Ollama, `qwen2.5:7b`) a été testé sur un sous-ensemble de 27 épisodes : EVA-Guard prend exactement les mêmes décisions qu'avec le raisonneur hors ligne (rapport, section 9.7). Claude est branché mais n'a pas été évalué. Voir la section 11 (Limites) du rapport.

## Résultats principaux (protocole ouvert, 5 graines)

Protocole ouvert : 3 événements bénins (redémarrage, dégradation réseau, rattrapage d'indexeur) sont exclus de l'entraînement ML.

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | Délai alerte | Appels LLM / épisode |
|---|---|---|---|---|---|---|---|
| B1 : ML seul | 0,880 | 1,000 | 0,935 | 10,9 % | 21,3 % | 13,4 s | 0 |
| B2 : ML + LLM/RAG | 0,863 | 1,000 | 0,926 | 12,3 % | 25,3 % | 23,7 s | 2,23 |
| **EVA-Guard** | **0,985** | 0,970 | **0,977** | **1,1 %** | **2,7 %** | 22,5 s | 2,36 |

- EVA-Guard produit environ **10 fois moins de faux positifs**.
- Coûts : environ +9 s de délai, environ 2,4 appels LLM par épisode et −3 points de rappel.
- En protocole fermé (tout vu à l'entraînement), le RandomForest seul est difficile à battre : F1 0,989.
- Avec un vrai LLM (`qwen2.5:7b`, 27 épisodes) :
  - EVA-Guard est inchangé : F1 0,941, 0 faux positif.
  - B2 tombe de 0,857 à 0,625 de F1, car le LLM répartit sa confiance et passe sous le seuil d'alerte.
  - Le LLM propose une attaque pour 51 % des appels sur des épisodes bénins ; les preuves rejettent ces hypothèses.
  - Résultats : [results/llm_ollama/check.md](results/llm_ollama/check.md).
- Tableaux complets : [results/summary.md](results/summary.md). Analyse : [report/rapport.md](report/rapport.md).

## Installation

Utiliser **le même interpréteur Python** pour `pip` et pour lancer les scripts. Python 3.10 à 3.12 est conseillé. Sous Windows avec le lanceur `py` :

```powershell
py -3.12 -m pip install -r requirements.txt
```

## Utilisation

Lancer toute l'expérience : 5 graines × 2 protocoles × toutes les méthodes, environ 1 à 2 min. Cette commande écrit `data/`, `models/` et `results/`.

```powershell
py -3.12 -X utf8 scripts/run_all.py
```

Options utiles :

| Commande | Effet |
|---|---|
| `scripts/run_all.py --quick` | test rapide : graine 42, protocole ouvert ; résultats dans `results/quick/` |
| `scripts/run_all.py --figures-only` | redessine les figures depuis `results/episodes.csv` |
| `scripts/run_all.py --llm ollama --limit 2 --methods main` | vrai LLM local (Ollama + `qwen2.5:7b`) sur un sous-ensemble ; résultats dans `results/llm_ollama/` |
| `scripts/run_all.py --llm anthropic --limit 2 --methods main` | Claude (`claude-opus-5-5`, repli côté serveur activé) ; nécessite `ANTHROPIC_API_KEY` ; résultats dans `results/llm_anthropic/` |
| `scripts/llm_check.py --llm ollama --limit 3` | vrai LLM comparé au raisonneur hors ligne sur les mêmes 27 épisodes, avec latence et replis ; environ 25 min sur GPU ; résultats dans `results/llm_ollama/check.md` (rapport, section 9.7) |

Pour Ollama, installer Ollama puis télécharger le modèle (environ 4,7 Go) :

```powershell
ollama pull qwen2.5:7b
```

En cas d'erreur d'un backend distant (pas de serveur, pas de clé, JSON invalide), l'agent se replie sur le raisonneur hors ligne. Le backend réellement utilisé est enregistré pour chaque incident.

Tableau de bord (rejeu d'épisodes, trace des agents, preuves, rapports, résultats) :

```powershell
py -3.12 -m streamlit run dashboard/app.py
```

Reconstruire le rapport Word et la présentation à partir de `report/rapport.md` et des figures :

```powershell
py -3.12 -X utf8 scripts/build_report.py
```

```powershell
py -3.12 -X utf8 scripts/build_slides.py
```

Puis, sous Windows avec Microsoft Office, remplir le sommaire, incorporer les polices et exporter les deux PDF (`report/rapport.pdf`, `report/presentation.pdf`) :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/export_docs.ps1
```

Les titres utilisent la police Poppins (SemiBold), incorporée dans les fichiers exportés. Pour modifier le rapport ou la présentation sur un autre poste, installer Poppins ; sinon Office la remplace.

## Laboratoire réel (nœud geth local)

Un vrai nœud geth 1.17 en mode `--dev` reçoit du trafic normal, des événements bénins réels et une vraie inondation RPC. Tout tourne sur 127.0.0.1 : la seule cible est notre propre nœud, rien ne sort de la machine. Un nœud `--dev` n'a pas de pairs : Eclipse et DoS P2P sont exécutés dans le laboratoire P2P (section suivante).

Prérequis : le binaire officiel geth 1.17 (go-ethereum), placé dans le `PATH`, dans `../tools/geth-dl/*/` ou indiqué par la variable d'environnement `GETH`. Fermer les autres programmes lourds pendant la campagne : la charge CPU fait partie des mesures.

```powershell
py -3.12 -X utf8 scripts/lab_record.py --pilot
```

```powershell
py -3.12 -X utf8 scripts/lab_record.py
```

```powershell
py -3.12 -X utf8 scripts/lab_evaluate.py
```

| Commande | Effet |
|---|---|
| `scripts/lab_record.py --pilot` | essai : 3 épisodes courts (environ 5 min) ; écrit `data/lab/lab_pilot.csv` |
| `scripts/lab_record.py` | campagne complète : 36 épisodes de 80 s (environ 55 min) ; écrit `data/lab/lab_dataset.csv`, `.json` et un extrait du journal d'accès réel |
| `scripts/lab_record.py --resume` | reprend une campagne interrompue : garde les épisodes complets déjà enregistrés |
| `scripts/lab_evaluate.py` | EVA-Guard, B1, B2 et 3 ablations en validation croisée à 4 plis ; écrit `results/lab/` (summary.md, CSV, figures, rapports d'incident) |

### Résultats du laboratoire réel (36 épisodes, validation croisée à 4 plis)

Aucun seuil n'a été ajusté sur ces données : mêmes modèles, mêmes planchers, même règle de confirmation que l'expérience simulée.

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | VP / FN / FP / VN |
|---|---|---|---|---|---|---|
| B1 : ML seul | 0,75 | 1,00 | 0,86 | 17 % | 30 % | 12 / 0 / 4 / 20 |
| B2 : ML + LLM/RAG | 0,35 | 0,58 | 0,44 | 54 % | 100 % | 7 / 5 / 13 / 11 |
| **EVA-Guard** | **1,00** | 0,33 | 0,50 | **0 %** | **0 %** | 4 / 8 / 0 / 24 |

- EVA-Guard ne donne **aucune fausse alerte**, y compris sur le rattrapage d'indexeur et le redémarrage de geth, jamais vus à l'entraînement : la contre-preuve « clients connus » les réfute.
- Il confirme les inondations **lourdes** moyennes et fortes en 2 s (CPU de geth 76 %, latence p95 163 ms).
- Il manque les inondations **légères** (preuves d'une seule source, le proxy) et **distribuées** (la contre-preuve « clients dispersés » se déclenche à tort). Ce défaut est signalé, pas corrigé sur les données de test.
- Sur un vrai nœud, le compromis change : moins de rappel que B1, mais zéro fausse alerte. Détails : [results/lab/summary.md](results/lab/summary.md) et rapport, section 9.8.

## Laboratoire P2P (15 nœuds geth : Eclipse et DoS P2P réels)

Un réseau privé de 15 nœuds geth 1.17 en preuve d'enjeu tourne sur la machine : un producteur de blocs, un nœud de référence, 6 pairs honnêtes, 6 nœuds attaquants et la victime (7 pairs au plus, connexions entrantes seulement, 4 cœurs réservés). Un petit pilote Python joue le client de consensus (un bloc toutes les 2 s). Un relais donne à chaque pair sa propre adresse 127.x.y.z et compte les octets reçus par adresse. Tout écoute sur 127.0.0.1 et les attaques ne visent que nos propres nœuds.

- **Eclipse** : 2, 4 ou 6 nœuds attaquants (tous dans 127.0.66.0/24) prennent les emplacements de pairs de la victime, en continu (*par occupation*) ou juste après son redémarrage. La prise des emplacements devp2p est réelle ; la moitié consensus est modélisée (le pilote cesse d'envoyer les blocs à la victime).
- **DoS P2P** : un pair attaquant diffuse 200, 450 ou 800 transactions valides par seconde.
- **Bénins réels** : pic légitime de transactions, rotation rapide des pairs, redémarrage de la victime, dégradation réseau (latence et coupures).

Prérequis : geth 1.17 comme pour le laboratoire RPC. La campagne a été enregistrée sur une machine à 12 cœurs logiques (la victime est épinglée sur les cœurs 0 à 3). Fermer les autres programmes lourds pendant la campagne.

```powershell
py -3.12 -X utf8 scripts/p2p_record.py --pilot
```

```powershell
py -3.12 -X utf8 scripts/p2p_record.py
```

```powershell
py -3.12 -X utf8 scripts/p2p_evaluate.py
```

| Commande | Effet |
|---|---|
| `scripts/p2p_record.py --pilot` | essai : 6 épisodes de mise au point ; écrit `data/p2p/p2p_pilot.csv` (exclu de l'évaluation) |
| `scripts/p2p_record.py` | campagne complète : 40 épisodes de 90 s (environ 70 min) ; écrit `data/p2p/p2p_dataset.csv` et `.json` |
| `scripts/p2p_record.py --resume` | reprend une campagne interrompue : garde les épisodes complets déjà enregistrés |
| `scripts/p2p_record.py --only eclipse:restart:high` | enregistre un seul scénario (test rapide, écrit dans `p2p_pilot.csv`) |
| `scripts/p2p_evaluate.py` | EVA-Guard, B1, B2 et 3 ablations en validation croisée à 4 plis, plus le contrôle du surapprentissage ; écrit `results/p2p/` (summary.md, CSV, figures, rapports d'incident) |

### Résultats du laboratoire P2P (40 épisodes, validation croisée à 4 plis)

Aucun seuil n'a été ajusté sur ces données. Le profil de preuves « lab_p2p » a été figé sur le pilote, avant la campagne (rapport, section 4.6).

| Méthode | Précision | Rappel | F1 | Taux FP | FP bénins inconnus | VP / FN / FP / VN |
|---|---|---|---|---|---|---|
| B1 : ML seul | 0,65 | 0,94 | 0,77 | 33 % | 50 % | 15 / 1 / 8 / 16 |
| B2 : ML + LLM/RAG | 1,00 | 0,12 | 0,22 | 0 % | 0 % | 2 / 14 / 0 / 24 |
| **EVA-Guard** | 0,82 | 0,88 | **0,85** | 12 % | **0 %** | 14 / 2 / 3 / 21 |

- EVA-Guard obtient le **meilleur F1** et ne donne **aucune fausse alerte** sur le redémarrage et la dégradation réseau, jamais vus à l'entraînement. B1 prend les 4 redémarrages pour des attaques.
- Il détecte **100 %** des DoS P2P et des Eclipses au redémarrage, avec une alerte 5,7 s après le début en moyenne.
- Il manque les Eclipses **partielles** (l'attaquant ne tient qu'environ 2 emplacements sur 7 : une seule source de preuves).
- Il confirme à tort **3 pics légitimes de transactions sur 4** : ils produisent 4 preuves du DoS, et la preuve qui les distingue (une adresse domine le trafic) est absente mais pas traitée comme une contre-preuve. Ce défaut est signalé, pas corrigé sur les données de test.
- **Surapprentissage** : le RandomForest seul mémorise ses données (F1 1,00 à l'entraînement contre 0,85 en test), mais le système complet n'en souffre pas (0,90 contre 0,85). Détails : [results/p2p/summary.md](results/p2p/summary.md) et rapport, section 9.9.

## Structure

```
evaguard/
  config.py        constantes : scénarios, fenêtres, seuils, modèles LLM
  simulator.py     jumeau numérique geth : métriques ML + observables de preuve
  detection.py     agent de détection : RandomForest + IsolationForest, incidents
  rag/             base de connaissances (11 fiches .md) + recherche TF-IDF
  llm.py           agent d'interprétation : backends offline / ollama / anthropic
  tools.py         outils de preuve (admin.peers, tshark, pidstat, sonde RPC, nginx)
  agents.py        corrélation, confirmation, rapport, orchestrateur
  evaluation.py    protocoles, baselines B1/B2, ablations, métriques
  figures.py       figures du rapport
lab/               laboratoire réel : nœud geth --dev, proxy RPC journalisé, trafic, collecteur ;
                   laboratoire P2P : 15 nœuds geth, pilote de consensus, relais, collecteur P2P
scripts/
  run_all.py       expérience complète
  llm_check.py     vérification avec un vrai LLM (comparée au raisonneur hors ligne)
  lab_record.py    campagne du laboratoire réel -> data/lab/
  lab_evaluate.py  évaluation sur les données réelles -> results/lab/
  p2p_record.py    campagne du laboratoire P2P (Eclipse, DoS P2P) -> data/p2p/
  p2p_evaluate.py  évaluation sur les données P2P -> results/p2p/
  build_report.py  report/rapport.md -> report/rapport.docx
  build_slides.py  report/presentation.pptx
  export_docs.ps1  sommaire, polices incorporées, report/rapport.pdf et report/presentation.pdf (Office)
dashboard/app.py   tableau de bord Streamlit
data/              jeu de données simulé (graine 42, parquet + csv) ; data/lab/, data/p2p/ : données réelles
models/            détecteurs entraînés + seuils calibrés (utilisés par le tableau de bord)
results/           summary.md, CSV, figures/, reports/ (un rapport d'incident par scénario) ;
                   results/lab/ : laboratoire RPC ; results/p2p/ : laboratoire P2P
report/            rapport (md, docx) et présentation (pptx)
```

## Répartition du travail

| Personne | Partie | Fichiers | Diapositives |
|---|---|---|---|
| 1 | Plateforme et données : nœud, menaces, jumeau numérique, laboratoire RPC, jeu de données, limites | `simulator.py`, `config.py`, `lab/` (nœud, proxy, collecteur), `scripts/lab_*.py`, `data/` | 1, 2, 5, 15, 16, 19, 21 |
| 2 | État de l'art, détection ML et laboratoire P2P : 3 articles, RandomForest, IsolationForest, délais, Eclipse et DoS P2P réels | `detection.py`, `rag/corpus/ref_papers.md`, `lab/p2p*.py`, `lab/cl_driver.py`, `lab/relay.py`, `scripts/p2p_*.py` | 3, 6, 13, 17, 18 |
| 3 | Agents : LLM + RAG, corrélation, confirmation par preuves, rapports | `llm.py`, `rag/`, `tools.py`, `agents.py` | 4, 7, 8, 9 |
| 4 | Évaluation et démonstration : protocole, baselines, ablation, tableau de bord | `evaluation.py`, `figures.py`, `dashboard/app.py` | 10, 11, 12, 14, 20 |

Les notes de chaque diapositive donnent le discours et le présentateur.

## Références

- Rehman et al. (2026), *Journal of Network and Computer Applications* — https://doi.org/10.1016/j.jnca.2025.104416
- Houssel et al., eX-NIDS (2026), *Computers and Electrical Engineering* — https://doi.org/10.1016/j.compeleceng.2025.110826
- Rosa-Bilbao et al. (2025), *Computer Standards & Interfaces* — https://doi.org/10.1016/j.csi.2024.103882
