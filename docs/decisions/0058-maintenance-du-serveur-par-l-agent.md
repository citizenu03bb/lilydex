# 0058 — Le serveur se met à jour et redémarre seul, selon des règles écrites dans le code

> **Statut :** en vigueur · **Date :** 2026-12-12

**Contexte.** Le relevé de maintenance signale les mises à jour en attente
(ligne « Serveur » du brief, alerte immédiate sur un avis critique), mais
rien ne les applique : l'opérateur lançait `sudo dnf upgrade` à la main. Le
12 décembre, sept paquets attendaient (deux avis `Important`, OpenSSL et
outils du noyau). Un agent a sondé l'état, puis hésité sur la manière de
lancer la mise à jour : un `ssh … 'sudo dnf upgrade'` au premier plan meurt
avec la connexion et peut laisser une transaction à moitié appliquée. Un
premier guide lui confiait une suite de commandes `sudo` par SSH : chacune
pouvait être mal recopiée, et le garde-fou de l'outil de l'agent les
refusait.

**Options.**
1. **L'opérateur garde la maintenance** : rien à écrire, mais les mises à
   jour attendent sa disponibilité.
2. **`dnf-automatic`** pour les correctifs de sécurité : sans agent, mais
   sans les autres paquets, sans contrôle avant ni après, et le redémarrage
   reste à faire à la main.
3. **Un agent suit un guide de commandes SSH** : souple, mais chaque passage
   dépend de la justesse des commandes tapées, et l'agent tient des droits
   `root` sans borne.
4. **Un programme `root` applique des règles fixes, testées ; l'agent lit et
   ne lance que deux unités prévues.**

**Décision.** Option 4, sous sa forme la plus simple.
- `src/pokeprice/upgrade.py`, copié sous `root` comme le relevé, passe deux
  fois par nuit (`pokeprice-upgrade.timer`, 3 h 35 et 3 h 55, heure de
  Paris). Il met à jour tous les paquets, jamais sans sauvegarde réussie de
  moins de 26 heures.
- Il redémarre ensuite le serveur si `needs-restarting` le demande, ou liste
  un service à redémarrer, l'application comprise : au plus une fois par
  nuit de lui-même, et seulement si, relus juste avant, la sauvegarde est récente,
  aucune tâche du site ne tourne, la fenêtre court encore et le site est
  calme (aucun `POST` depuis 15 minutes, au plus deux connexions HTTPS).
  Sinon il attend la nuit suivante. Au démarrage, il vérifie le retour du
  site.
- Il écrit son état avant et après la transaction et ne l'interrompt
  jamais. Un échec (transaction, redémarrage sans effet ou sans retour du
  site, second redémarrage la même nuit, état illisible) est gardé, jamais
  retenté par le timer ; l'unité finit en échec, et le relevé de
  maintenance l'envoie en alerte comme toute unité en échec. Seul un
  passage demandé par une personne, qui finit bien, l'efface.
- Rien ne se fait de jour sans une personne. Un avis `Critical` part en
  alerte et reste dans le brief ; une personne décide de l'appliquer avant
  la nuit par `pokeprice-upgrade@maintenant` (sans redémarrage) ou
  `pokeprice-upgrade@redemarrage`. Le guide
  [`pokeprice-maintenance`](../../skills/pokeprice-maintenance/SKILL.md)
  donne à l'agent ces deux commandes et des lectures, rien d'autre sous
  `sudo`.
- Une panne du site se répare par le dépôt (correction, test, déploiement),
  pas par une modification ni une relance à chaud sur le serveur.

**Conséquences.**
- Le site peut être coupé une à deux minutes la nuit sans que personne
  l'ait décidé.
- Une première version agissait aussi de jour : avis critique appliqué seul
  après une heure, redémarrage du seul service, relance des unités du site
  en échec, alerte propre. Deux relectures adversariales par un second
  modèle (Codex) y ont trouvé dix-neuf, puis une vingtaine de défauts, la
  plupart dans ces cas de jour et leurs croisements. Ils sont retirés :
  un avis critique attend une personne ou la nuit, une unité en échec se
  répare par le dépôt. Trois relectures de la version simplifiée ont trouvé onze,
  sept, puis cinq défauts, surtout des traces perdues
  sur une exception (contrôle au démarrage, transaction interrompue,
  demande de redémarrage) et des conditions lues quelques secondes trop
  tôt ; ils sont corrigés : chaque état est écrit dès qu'il est connu, et
  les tâches et l'heure se relisent après la dernière écriture. `tests/test_upgrade.py` rejoue les règles restantes,
  et un passage de nuit complet sous Python 3.9 quand il est présent.
- Le brief ne réclame plus les avis ordinaires ni le redémarrage quand le
  programme tourne ; il dit ce qui a été fait, et ce qui attend une
  personne.
- Un serveur qui ne revient pas après un redémarrage n'alerte personne :
  aucun brief ni alerte ne part d'un serveur arrêté. Seul un service
  extérieur qui interroge `/health` le remarque, et seule la console
  Oracle Cloud permet d'agir.
- Le calme se lit dans le journal du service, qui porte les adresses des
  visiteurs ; le programme n'en compte que les lignes.
- `oci-deploy.sh` n'installe pas ces unités ; elles s'installent à la main,
  comme le relevé.
