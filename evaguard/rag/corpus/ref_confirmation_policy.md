# Référence : politique de confirmation fondée sur les preuves

ID: ref_policy
TYPE: reference

## Règle de confirmation

Une hypothèse d'attaque n'est confirmée que si :

1. au moins k preuves concordantes sont observées (k = 3 par défaut) ;
2. ces preuves viennent d'au moins deux sources indépendantes (audit des pairs,
   synchronisation, réseau, système, sonde RPC, journaux RPC) ;
3. aucune contre-preuve n'est observée (une observation qui contredit
   directement le mécanisme de l'attaque).

## Déroulement

- L'agent d'interprétation propose des hypothèses classées avec un niveau de
  confiance et un plan de preuves.
- L'agent de corrélation fusionne la confiance du LLM avec la probabilité du
  détecteur ML et vérifie la cohérence entre couches.
- L'agent de confirmation teste l'hypothèse H1 ; si elle est rejetée, il teste H2.
- Si les preuves sont insuffisantes, l'agent recollecte plus tard tant que
  l'incident reste ouvert (jusqu'à 3 nouvelles tentatives, toutes les 30 s).
- Sinon l'incident est classé comme non confirmé (anomalie bénigne probable).

## Pourquoi

Un détecteur ML voit des anomalies statistiques. Beaucoup d'anomalies sont
bénignes (redémarrage, dégradation réseau, pic légitime, indexeur). Demander des
preuves indépendantes du détecteur réduit fortement les fausses alertes, au prix
d'un délai de confirmation.
