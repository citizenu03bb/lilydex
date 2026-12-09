# 0057 — Des demandes closes s'effacent une à une, le compte du client gardé

> **Statut :** en vigueur · **Date :** 2026-12-09

**Contexte.** Sur le serveur, la vitrine garde huit demandes d'essai,
toutes closes : refusées, expirées, ou acceptées puis au lot annulé. Elles
viennent du compte client qui sert aux essais. Deux outils existaient :
`forget`, qui efface un client entier avec toutes ses demandes, et la purge
nocturne, qui efface une demande close au bout de six mois. Aucun n'efface
une demande en gardant le compte. Une personne peut aussi demander qu'on
efface une demande sans fermer son compte.

Le journal d'effacement (`erasures.jsonl`) ne connaît que des comptes :
chaque entrée porte un `user_id`, et une restauration efface le compte entier
derrière chaque entrée. Inscrire une demande seule dans ce format ferait
effacer le compte au premier rejeu.

**Options.**
1. **Effacer le compte d'essai avec `forget`** : outil existant, mais le
   compte d'essai disparaît, et une vraie cliente perdrait son compte pour
   une seule demande.
2. **Supprimer les lignes en SQL, hors journal** : rien à écrire, mais une
   restauration d'une archive antérieure ferait revenir les demandes, et le
   nom du client resterait dans le lot annulé.
3. **Une commande dédiée et un type d'entrée de journal** qui porte des
   identifiants de demandes et aucun identifiant de compte.

**Décision.** Option 3.
- `forget-requests <demande>…` efface des demandes closes par la même
  fonction que `forget` : demandes, cartes demandées, notifications en
  attente, et nom, e-mail et message du client remplacés dans le lot et son
  historique. Le compte reste.
- Closes : refusées, expirées, annulées, en attente au-delà de leur
  échéance, ou acceptées dont le lot est annulé. Une seule demande ouverte ou
  un lot en cours, et rien n'est effacé.
- L'entrée du journal (`"kind": "requests"`) a une intention, puis une fin,
  comme les autres. Elle n'a pas de `user_id` : une version antérieure du code
  refuse alors le journal, et la restauration avec, au lieu d'effacer le
  compte.
- `forget` et la purge suppriment désormais aussi les notifications des
  demandes qu'ils effacent.

**Conséquences.**
- Un retour à une version antérieure du code, une fois une telle entrée
  écrite, bloque sauvegardes, effacements et restaurations jusqu'au retour à
  la version courante. C'est voulu : le blocage est visible, l'effacement d'un
  compte ne l'est qu'après coup.
- Le lot annulé reste dans les ventes, avec ses montants, sans le client.
