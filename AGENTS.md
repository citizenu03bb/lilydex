# Consignes pour les agents de code

Les cartes de Lily est développé en grande partie avec des agents de code. Ces règles
s'ajoutent à [CONTRIBUTING.md](CONTRIBUTING.md), qui fait foi.

## Données

- La collection de référence est sur le serveur de production
  (`/srv/pokeprice/inventory`). La base `data/inventory/` d'un poste de
  développement est une copie : n'y écrivez jamais une modification de la
  collection. Avant toute écriture, vérifiez quelle base est visée.
- Sur le serveur, toute commande `pokeprice-manage` prend `--data` explicite ;
  sans lui, elle viserait une autre base. La procédure d'exploitation est dans
  [skills/pokeprice-collection/SKILL.md](skills/pokeprice-collection/SKILL.md).
- Les essais se font sur une base temporaire ou une sauvegarde restaurée.

## Deux autonomies

- **Métier** (cartes, cotes, lots, publications) : l'agent agit seul, sans
  jamais vendre sous le plancher anti-bradage
  ([décision 0021](docs/decisions/0021-autonomie-maximale.md)).
- **Serveur** : seulement par du code déterministe, testé et relu. L'agent
  lit l'état, ne lance que les unités prévues par un guide, avec l'accord
  d'une personne, et répare une panne par une PR, jamais à chaud
  ([décision 0059](docs/decisions/0059-deux-autonomies-metier-et-serveur.md)).

## Guides et parcours métier

Les guides versionnés vivent dans `skills/` et sont exposés via les liens
symboliques `.agents/skills` et `.codex/skills` pour la découverte automatique
par les clients agents (Pi, Codex, Antigravity) :

- [`pokeprice-autonome`](skills/pokeprice-autonome/SKILL.md) : guide chapeau,
  à lire en premier ; l'agent agit sans attendre de clic (identifier, coter,
  ranger, composer et publier des lots), sans jamais vendre sous le plancher
  anti-bradage, et demande une nouvelle photo quand il ne tranche pas
  ([décision 0021](docs/decisions/0021-autonomie-maximale.md)) ;
- [`pokeprice-collection`](skills/pokeprice-collection/SKILL.md) : exploitation
  de la collection par l'opérateur (serveur, sauvegardes, imports, délégations,
  approbation de corrections en lot) ;
- [`pokeprice-agent`](skills/pokeprice-agent/SKILL.md) : consultation déléguée
  d'un album via `pokeprice-agent`, préparation d'une séance de vérification
  dans l'ordre du classeur et brouillons de lots de doublons ;
- [`pokeprice-agent-prix`](skills/pokeprice-agent-prix/SKILL.md) : diagnostic
  des cartes sans prix et application des corrections catalogue préautorisées
  (`pokeprice-agent apply-correction`) ;
- [`pokeprice-etat`](skills/pokeprice-etat/SKILL.md) : séance en main où une
  personne vérifie l'authenticité et note l'état, carte par carte, sur quatre
  points par face ; l'agent propose l'état du barème, la personne le retient
  et l'inscrit ;
- [`pokeprice-lots`](skills/pokeprice-lots/SKILL.md) : composition, rotation
  et publication de lots de doublons, par l'API agent (`pokeprice-agent lots-*`) ;
  la production des lots passe par là ; `scripts/pokeprice_lots.py --data`,
  lancé sur le serveur, reste le repli de l'opérateur seul ;
- [`pokeprice-maintenance`](skills/pokeprice-maintenance/SKILL.md) : suivi
  des mises à jour, que le serveur applique seul selon des règles fixes ;
  l'agent lit l'état, lance sur demande l'une des deux unités prévues, et
  répare une panne par le dépôt
  ([décision 0058](docs/decisions/0058-maintenance-du-serveur-par-l-agent.md)).

Pour accélérer le traitement des cartes « À identifier », « À vérifier » et
« À examiner », suivez le parcours décrit dans
[docs/RESOLUTION_CARTES.md](docs/RESOLUTION_CARTES.md).

## Code

- Lancez `uv run --extra web --extra dev pytest` avant chaque commit.
- Un test n'appelle aucun service réel et ne lit aucune clé.
- Commits en français, au format `type(portée): résumé`.
- Ne touchez pas aux fichiers scellés par empreinte :
  `docs/AGENT_EVALUATION_PROTOCOL.md` et `skills/pokeprice-agent/`.

## Documentation

- Au présent, sans date dans les pages qui décrivent le fonctionnement ;
  l'événement va dans `docs/JOURNAL.md`, la décision dans `docs/decisions/`.
- Une page réécrite rejoint `PAGES_VIVANTES` dans `scripts/check_docs.py`.
- Vocabulaire : [docs/GLOSSAIRE.md](docs/GLOSSAIRE.md). Les cartes de Lily désigne
  le produit, `lilydex` le dépôt, `pokeprice` le paquet Python.
- Rien de personnel dans le dépôt : ni nom, ni e-mail, ni adresse IP, ni
  identifiant de dossier Drive.
