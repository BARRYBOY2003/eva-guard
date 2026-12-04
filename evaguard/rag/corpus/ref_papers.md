# Référence : travaux de l'état de l'art utilisés par EVA-Guard

ID: ref_papers
TYPE: reference

- Rehman et al., « Eclipse Attack Detection », Journal of Network and Computer
  Applications 246, 104416 (2026), DOI 10.1016/j.jnca.2025.104416 : détection des
  attaques Eclipse par apprentissage automatique à partir de caractéristiques de la
  couche P2P. Inspire le détecteur de base et le choix des métriques P2P
  (churn, part de pairs entrants, diversité des pairs).
- Houssel et al., « eX-NIDS », Computers & Electrical Engineering 129, 110826
  (2026), DOI 10.1016/j.compeleceng.2025.110826 (préprint arXiv 2507.16241) : un
  LLM enrichi par du renseignement sur les menaces (CTI) explique les alertes d'un
  IDS réseau. Inspire l'agent d'interprétation (LLM + RAG) et le format des
  explications.
- Rosa-Bilbao et al., « Ethereum CEP Monitoring », Computer Standards & Interfaces
  91, 103882 (2025), DOI 10.1016/j.csi.2024.103882 : supervision temps réel
  d'Ethereum par traitement d'événements complexes (CEP), règles événementielles,
  chaîne de détection et visualisation. Inspire la chaîne de traitement des
  incidents (fenêtres, déclenchement k-sur-n, tableau de bord).

EVA-Guard combine ces trois idées : un détecteur ML rapide mais bruité, un LLM
avec RAG qui explique et propose des hypothèses, et des agents qui collectent des
preuves indépendantes avant de confirmer une attaque.
