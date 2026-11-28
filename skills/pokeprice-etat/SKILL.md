---
name: pokeprice-etat
description: Conduire une séance en main où une personne vérifie l'authenticité et note l'état des cartes des Cartes de Lily, carte par carte dans l'ordre du classeur, sur quatre points par face (surface, bords, coins, centrage), puis propose l'état du barème Cardmarket que la personne retient. Utiliser pour une séance d'état, une revue avant vente ou le choix de cartes à faire grader ; l'agent ne confirme jamais un état lui-même.
---

# Séance d'état et d'authenticité

L'état d'une carte se décide carte en main, par une personne
([décision 0055](../../docs/decisions/0055-etat-note-par-une-personne.md)).
Ce guide fait de l'agent l'assistant de cette séance : il prépare l'ordre,
pose les questions, applique le barème aux réponses et récapitule. Il
n'inscrit aucun état et ne valide aucune carte. La méthode complète est dans
[l'aide à l'état](../../docs/CONDITION-ASSESSMENT.md#noter-létat-en-main).

## Préparer la séance

Avec les outils agent, listez les cartes de l'album par page et pochette,
puis relisez chaque fiche retenue par son UUID. Commencez par les cartes de
valeur et celles dont l'état n'a jamais été vu en main ; n'interrogez pas une
carte déjà notée en main sans raison.

```bash
pokeprice-agent copies --limit 100 --offset 0
pokeprice-agent copy UUID_EXEMPLAIRE
```

Si `photos:read` est accordé, regardez la photo avant de questionner : elle
oriente les questions, elle ne remplace pas l'examen. Une lecture de modèle
reste une proposition.

## Pour chaque carte

Annoncez la carte (nom, numéro, classeur, page, pochette) et son état
enregistré, puis posez les questions dans cet ordre. « Je ne sais pas » est
une réponse ; ne la transformez pas en « non ».

1. **Hors pochette ?** La pochette cache l'usure : sans sortie de pochette,
   l'examen s'arrête là pour cette carte.
2. **Authenticité.** « Sous la loupe, voyez-vous les couches du carton sur la
   tranche ? » Si non, ou en cas de doute, la carte sort de la vente et passe
   en examen ; ne notez pas son état.
3. **Recto, puis verso**, sous lampe rasante et à la loupe :
   - **surface** : rayures, marques, traces de pression, pli ou cassure ;
   - **bords** : points blancs, effilochage, bords écrasés ;
   - **coins** : points blancs, coins arrondis ou effilochés ;
   - **centrage** (recto) : marges plus larges d'un côté, gauche-droite et
     haut-bas ; demandez une estimation comme 55/45 ou 70/30.

## Proposer l'état

Appliquez le barème écrit de Cardmarket aux réponses : NM, très peu de points
blancs minuscules et aucune rayure ; EX, quelques points blancs et des
rayures fines, aucun pli visible au premier coup d'œil ; GD, usure forte et
rayures, aucune pliure ; LP, pliure admise. Le défaut le plus pénalisant
décide, sur l'une ou l'autre face, et le doute donne la note inférieure. Le
centrage n'entre pas dans ce barème : rapportez-le à part.

Dites l'état proposé avec le défaut qui le fixe, puis demandez à la personne
l'état qu'elle retient. Son choix l'emporte toujours. Elle l'inscrit sur la
fiche, avec la confirmation d'examen en main et un motif.

## Repérer une carte à faire grader

Une gradation professionnelle note quatre sous-notes de même poids (surface,
centrage, bords, coins), le recto pour 75 % et le verso pour 25 %, par
demi-points. Signalez comme candidate une carte de valeur, notée NM ou mieux,
authentique, au centrage de 60/40 ou mieux : au-delà, elle ne reçoit plus 9.
La décision et son coût reviennent à la personne.

## Rendre compte

En fin de séance, listez par carte : l'état enregistré, l'état retenu, le
défaut qui le fixe, le centrage, l'authenticité (couches vues, non vues ou
doute) et les cartes à faire grader. Séparez les cartes non examinées et les
réponses « je ne sais pas ». Cette séance ne publie, ne réserve et ne vend
aucune carte.
