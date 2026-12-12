# 0059 — Deux autonomies : maximale sur le métier, par code déterministe sur le serveur

> **Statut :** en vigueur · **Date :** 2026-12-12

**Contexte.** La [décision 0021](0021-autonomie-maximale.md) rend les agents
autonomes par défaut : ils identifient, cotent, rangent, composent et
publient les lots sans attendre de clic. Un agent a lu cette autonomie comme
valant aussi pour le serveur. Alerté de mises à jour en attente, il s'est
écrit un guide de commandes `sudo` à taper par SSH. Ces commandes étaient
fragiles : une citation mal placée, une transaction `dnf` qui meurt avec la
connexion. Une erreur sur la collection s'annule ; une erreur sous `root`
peut couper le site ou laisser le système à moitié mis à jour.

**Options.**
1. **Une seule autonomie, celle de 0021, partout** : simple à énoncer, mais
   l'agent tient des droits `root` sans borne, et chaque passage dépend de
   commandes tapées.
2. **Aucune autonomie sur le serveur** : sûr, mais tout attend l'opérateur,
   y compris les correctifs de sécurité.
3. **Deux autonomies, chacune avec sa borne.**

**Décision.** Option 3.
- **Autonomie métier** (cartes, cotes, lots, publications) : maximale, bornée
  par le plancher anti-bradage et les décisions humaines de la
  [décision 0021](0021-autonomie-maximale.md). L'agent agit, journalise et
  rend annulable.
- **Autonomie serveur** : elle passe par du code déterministe, testé et relu,
  qui tourne seul selon des règles fixes, comme la mise à jour de nuit de la
  [décision 0058](0058-maintenance-du-serveur-par-l-agent.md). L'agent lit
  l'état et ne lance que les unités prévues par un guide, avec l'accord d'une
  personne. Il répare une panne par une PR (branche, test, relecture,
  déploiement), jamais à chaud : ni fichier édité, ni paquet installé, ni
  configuration changée, ni unité relancée à la main.

**Conséquences.**
- Chaque nouveau geste sur le serveur passe d'abord par du code et des
  tests ; c'est plus lent à mettre en place qu'une commande.
- Une panne attend une PR, même quand une commande la réglerait en une
  minute.
- La relecture d'un programme `root` est adversariale : la
  [décision 0058](0058-maintenance-du-serveur-par-l-agent.md) en a demandé
  cinq passes.
- Le déploiement et l'installation des unités restent des gestes de
  l'opérateur ou de l'agent qu'il mandate ; ils suivent `docs/DEPLOYMENT.md`.
