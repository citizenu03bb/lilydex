---
name: pokeprice-maintenance
description: Suivre la maintenance du serveur de production des Cartes de Lily — lire l'état des mises à jour et du relevé, lancer une mise à jour ou un redémarrage demandé par une personne, diagnostiquer une panne et la réparer par le dépôt. À utiliser quand le brief porte une ligne « Serveur », quand une alerte de maintenance arrive, ou quand on demande de mettre à jour ou de redémarrer le serveur.
---

# Maintenance du serveur de production

Le serveur se met à jour seul, la nuit. `pokeprice-upgrade.timer` passe à
3 h 35 et 3 h 55, heure de Paris, et applique les règles écrites dans
`src/pokeprice/upgrade.py`, couvertes par des tests : tous les paquets, puis
un redémarrage du serveur s'il est demandé, au plus un par nuit, avec une
sauvegarde récente, aucune tâche du site en cours et le site calme ; contrôle
du site au démarrage suivant
([décision 0058](../../docs/decisions/0058-maintenance-du-serveur-par-l-agent.md),
[détail](../../docs/DEPLOYMENT.md#mettre-à-jour-le-système)).

L'agent ne tape aucune commande d'administration : il lit, il lance l'une des
deux unités prévues quand une personne le demande, et il répare par le dépôt.

## Les seules commandes

Le serveur se joint par l'alias SSH `lilydex-prod` du poste.

| But | Commande |
|---|---|
| Lire l'état | `ssh lilydex-prod 'cat /var/lib/pokeprice/upgrade.json /var/lib/pokeprice/maintenance.json'` |
| Lire le journal des passages | `ssh lilydex-prod 'sudo -n journalctl -u "pokeprice-upgrade@*" -n 80 --no-pager'` |
| Diagnostiquer une unité | `ssh lilydex-prod 'systemctl status <unité> --no-pager; sudo -n journalctl -u <unité> -n 100 --no-pager'` |
| Mettre à jour maintenant, sans redémarrer le serveur | `ssh lilydex-prod 'sudo -n systemctl start pokeprice-upgrade@maintenant.service'` |
| Mettre à jour et redémarrer le serveur, si c'est dû | `ssh lilydex-prod 'sudo -n systemctl start pokeprice-upgrade@redemarrage.service'` |

Toute autre commande sous `sudo` sur le serveur est hors de ce guide. Si
l'outil de l'agent refuse une commande, l'agent s'arrête et donne la
commande exacte à la personne ; il ne la reformule pas.

Les deux dernières commandes attendent la fin d'un passage déjà en cours,
puis la fin du leur ; une grosse mise à jour peut durer longtemps, et rien ne
l'interrompt. Une coupure SSH n'arrête pas le passage : relire l'état
ensuite. Le redémarrage coupe la connexion : c'est attendu. Une commande qui
rend une erreur signale un passage en échec : lire l'état.

## Lire l'état

`upgrade.json`, champ `outcome`, avec la raison dans `reason` :

| Valeur | Sens | Que faire |
|---|---|---|
| `rien`, `a_jour`, `redemarre` | Le serveur est à jour, ou vient de l'être. | Rien. |
| `hors_fenetre` | Un passage du timer hors de la nuit. | Rien. |
| `redemarrage` | Le passage a demandé le redémarrage. | Relire l'état quelques minutes plus tard. |
| `reporte` | Le redémarrage attend : sauvegarde, tâche en cours, site occupé ou fenêtre passée. | Rien si la cause passe seule (la nuit suivante) ; une sauvegarde manquante se diagnostique. |
| `redemarrage_du` | Une personne a lancé `maintenant` ; un redémarrage reste dû. | Le dire à la personne (voir plus bas). |
| `bloque` | Sauvegarde, disque, ou échec à examiner. | Diagnostiquer la cause. |
| `echec` | Transaction, redémarrage refusé, sans effet ou site absent après lui, contrôle du site inachevé, second redémarrage la même nuit, état illisible. | Diagnostiquer. |
| `erreur` | Une commande du passage a échoué avant toute modification (aussi dans `last_error`, gardé un jour). | Lire le journal des passages ; le passage suivant réessaie. |

Un champ `failure` présent arrête le timer : il ne retente pas un échec.
L'unité du passage finit en échec dans systemd, que le relevé de maintenance
envoie en alerte. Il survit à un redémarrage : l'instance de démarrage finit aussi en
échec. Seul un passage `maintenant` ou `redemarrage` qui finit bien, site
joignable, l'efface : c'est donc à une personne de le lancer.

## Quand une personne est là

Une séance ouverte par un message d'une personne : l'agent lui dit l'état,
et ce qu'il propose.

- Avis critique ou paquets qu'elle veut appliquer sans attendre la nuit →
  `maintenant`.
- Redémarrage dû (`redemarrage_du`, ou ligne « Serveur » du brief) → lui
  donner la raison (`reason`) et ce que le timer ferait seul (la nuit
  suivante). Sur son accord seulement → `redemarrage`.

Le passage `redemarrage` ne tient pas compte de l'heure ni du calme ; il
exige encore une sauvegarde récente. Si une tâche du site tourne, il se
reporte (`reporte`) et s'arrête : le relancer, avec l'accord de la
personne, une fois la tâche finie.

## Sans personne

Rien à lancer : le timer applique la règle la nuit. L'agent lit l'état,
diagnostique un échec et rend compte ; `maintenant` et `redemarrage`
attendent une personne.

## Réparer une panne

1. **Diagnostic** : lire `systemctl status` et le journal de l'unité, et
   trouver la cause dans le code (`deploy/`, `src/pokeprice/`).
2. **Réparation par le dépôt** : corriger dans une branche, avec un test qui
   reproduit la panne, puis suivre le chemin habituel d'une modification
   jusqu'au déploiement (`CONTRIBUTING.md`, `docs/DEPLOYMENT.md`). Aucune
   modification à chaud sur le serveur : ni fichier édité, ni paquet
   installé, ni configuration changée, ni unité relancée à la main.

Une panne hors du code (disque plein, matériel, réseau d'Oracle Cloud) va à
la personne, avec le diagnostic.

## Quand le serveur ne répond plus

Ni l'alerte ni le brief ne partent d'un serveur arrêté. Le signe est
l'absence du brief du matin, ou un SSH sans réponse. L'agent le dit en tête
de son compte rendu ; seule la console Oracle Cloud permet d'agir.
