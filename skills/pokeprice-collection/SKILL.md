---
name: pokeprice-collection
description: Gérer le projet pokeprice du propriétaire, ses imports d’albums Pokémon, corrections, exemplaires, prix, sauvegardes et lots de vente, avec conservation des sources et de la provenance.
---

# Collection Pokémon du propriétaire

Projet : la racine de ce dépôt. Lire `docs/APP.md` pour les commandes et
`docs/ROADMAP.md` pour le jalon courant. La gestion repose sur FastAPI/SQLite ;
les décisions et procédures sont dans le projet, pas dans ce skill.

## Quelle base fait foi

- La collection de référence est sur le serveur de production :
  `/srv/pokeprice/inventory/collection.sqlite3`, service `pokeprice`. Toute
  écriture (import, correction, relevé de prix) passe par l'application en ligne
  ou par une commande lancée sur le serveur, sous l'utilisateur `pokeprice` et
  avec `--data` explicite :
  `sudo -u pokeprice env HOME=/srv/pokeprice /opt/pokeprice/.venv/bin/python -m pokeprice.manage --data /srv/pokeprice/inventory <commande>`.
  Sans `--data`, la commande ouvrirait ou créerait une autre base.
- `data/inventory/` sur le portable est une ancienne copie. N'y écrire aucune
  modification de la collection : elle serait perdue. Le portable rapatrie les
  sauvegardes du serveur (`docs/DAILY-BACKUPS.md`) et sert aux essais.
- Avant toute écriture, vérifier quelle base est visée.

## Sources et corrections

- La base de référence est la source de vérité des modifications faites dans
  l'application. Les CSV/checkpoints/corrections et pages originales sont les
  sources archivées. Ne pas les réécrire pour une correction de gestion ;
  utiliser l'API avec version attendue, auteur et motif.
- L'identifiant durable d'un exemplaire ne dépend plus de son emplacement.
  Une carte déplacée conserve son UUID et sa clé d'origine.
- `pokeprice-manage import <manifeste>` ajoute les nouvelles clés uniquement.
  Il ne fusionne pas `source_changed` et n'écrase pas les corrections. Pour un
  album rephotographié ou des fichiers renommés, établir la correspondance avec
  les exemplaires actuels avant import ; ne pas créer du stock en double.
- Sur un nouvel album, conserver les fichiers originaux, les paramètres OCR,
  les réponses et les corrections. Utiliser le backend/modèle choisi par le propriétaire :
  Gemini `gemini-3.8-flash` pour les scans autorisés. Ne pas relancer un OCR ou
  une recherche de prix pour une simple régénération de données déjà disponibles.
- Les versos et couvertures explicitement exclus ne sont pas du stock, mais
  leur photo originale reste dans l'archive. Une identité non résolue reste
  distincte ; son candidat catalogue et son prix ne sont pas des valeurs confirmées.

## Photos et identités lues

Procédure et outils : `docs/AUDIT-PHOTOS.md` (`scripts/audit_photo_crops.py`,
`scripts/audit_photo_identity.py`).

- Une identité lue sur une photo dépend de son découpage. Après un redécoupage
  ou une nouvelle photo, revérifier nom, numéro et PV avant de la tenir pour acquise.
- La correspondance `exact` de l'import ne prouve rien : l'OCR peut lire un
  numéro qui existe au catalogue sans être celui de la carte (Ouisticram
  57/100 enregistré, 97/147 sur la photo).
- Vérification locale sans Gemini : listes d'extensions TCGdex en cache
  (`catalog_lookups`, le numéro lu doit donner le nom lu), DINOv2 contre l'image
  de la référence, revue visuelle sur planches.
- Proposer une référence ne la confirme pas : le statut reste « À vérifier »
  (`review`) jusqu'à la validation du propriétaire. Pas d'`evidence` dont le
  libellé affirmerait une confirmation humaine.
- « À identifier » signifie souvent un dos visible. Signaler à part les cartes
  face cachée ou tête en bas, sans patch : on les corrige dans le classeur.
  Sur une page transparente, un dos peut aussi être un fantôme : la pochette
  est vide de ce côté et laisse voir la carte d'en face. Faire vérifier une
  pochette par le propriétaire avant de mettre ces fiches à la corbeille.
- Une approbation de rattachement exige une identité conforme à TCGdex : nom
  exact (suffixe δ compris, « Unown W » et non « Unown [W] »), langue connue
  (une langue « unknown » fait chercher en anglais). Aligner nom et langue,
  avec motif, avant d'approuver ; approuver carte par carte pour qu'un refus
  ne bloque pas le lot. Une délégation couvre un album et 20 cartes par
  approbation ; la révoquer dès le lot appliqué.
- La langue s'observe carte par carte : beaucoup d'énergies anglaises étaient
  enregistrées sous un nom français.

## Prix et photos

- Conserver référence, langue, PV, variante, état et validation humaine séparés.
  Un état estimé par IA doit être confirmé. Le prix de référence et celui de la
  vente sont distincts ; le prix de référence n'est jamais décoté. Seule
  l'estimation de vente, faute d'offre au même état, part de l'état le plus
  proche avec une décote affichée (× 0,75 par cran d'état, confiance faible).
- L'état se note carte en main, hors pochette, sur quatre points par face
  (surface, bords, coins, centrage), après un contrôle d'authenticité sur la
  tranche : méthode dans [l'aide à l'état](../../docs/CONDITION-ASSESSMENT.md#noter-létat-en-main),
  séance guidée par [`pokeprice-etat`](../pokeprice-etat/SKILL.md).
- Un prix absent reste `NULL`, jamais zéro inventé. Une correction d'identité
  ou de variante invalide le prix courant ; un nouveau relevé demande une source.
- La photo appartient à l'exemplaire, pas seulement à l'édition. Vérifier les
  doublons et langues sans les fusionner. Les photos de gestion exigent la même
  authentification que les fiches.
- Après un relevé de prix, `pokeprice-manage --data <base> floor-audit` liste
  en lecture seule les annonces en ligne que la cote a fait passer sous le
  plancher anti-bradage ; `--record` en fait des demandes à trancher en gestion
  (garder le prix ou le relever), sans rien republier
  ([décision 0030](../../docs/decisions/0030-derogations-plancher.md)).
- **Produit Cardmarket incorrect.** Deux numéros voisins sous un même
  `idProduct`, ou une commune cotée comme une rare, signalent un produit
  douteux (`src/pokeprice/market_product.py`). Le niveau et les attaques lus
  sur la photo de l'exemplaire tranchent : comparez-les au nom du produit dans
  `cardmarket/products_singles_6.json`, par exemple
  `Duskull Lv.12 [Silhouette | Will-o'-the-wisp]`. L'illustration ne prouve
  rien : Cardmarket la réutilise pour des cartes de niveaux différents.
  1. Sur la fiche, cliquez **Produit incorrect** (`wrong`) avec un motif qui
     cite le niveau et les attaques lus. **Produit vérifié** (`verified`)
     exige la même preuve.
  2. Cliquez aussitôt **Relever le prix (TCGdex)**. Le relevé cherche dans le guide le
     produit de même extension, même nom et mêmes attaques ; une
     correspondance unique remplace le produit. Le verdict n'efface que les
     cotes d'origine TCGdex, et le relevé quotidien peut retenir l'ancienne
     cote d'un marché instable ([décision 0023](../../docs/decisions/0023-cote-retenue-marche-instable.md)) :
     n'attendez pas.
  3. Si deux produits du guide portent le même nom et les mêmes attaques, rien
     n'est choisi. Saisissez à la main la tendance du produit retenu comme prix
     de référence, avec en source le guide, sa date et le numéro du produit, et
     le motif du choix en commentaire. Un prix saisi à la main n'est plus
     relevé automatiquement.
  4. Une annonce en ligne garde son prix : un relevé ne change jamais un prix
     de vitrine. Signalez les annonces concernées ; leur nouveau prix se décide
     en gestion.
- Exporter l'état géré avec `pokeprice-manage export html|csv|json <nouveau fichier>`.
  La commande historique `library` relit les rapports d'origine et ne reprend pas
  les nouvelles corrections de la base.

## Sauvegarde et stock

- Sur le serveur, lancer les commandes depuis `/tmp` avec des chemins absolus :
  `sudo -u pokeprice` depuis un dossier qu'il ne peut pas lire échoue, parfois
  sans message (`docs/DEPLOYMENT.md`).
- Vérifier l'espace disque (`df -h /`) avant une sauvegarde ou un lot : une
  archive pèse environ 800 Mo. Les archives ponctuelles sont gardées 14 jours
  (les 3 dernières toujours) et ne quittent pas le serveur : rapatrier celles
  qui doivent durer (`docs/DAILY-BACKUPS.md`).
- `prices --unpriced` relève les cartes sans prix de référence ;
  `--only-missing`, seulement celles jamais relevées.

- Avant migration ou opération de masse sur le serveur, lancer `backup` avec
  `--data /srv/pokeprice/inventory` (forme ci-dessus) : ZIP SQLite cohérent + photos. Ne pas copier/synchroniser le fichier SQLite
  actif seul. Restaurer dans un dossier inexistant et rapprocher les comptes.
  La procédure initiale est dans `docs/RECOVERY.md`.
- Tester les changements sur des bases temporaires. L'audit
  `scripts/verify_inventory_import.py` vise l'import initial, avant modifications.
  Pour le développement web : `uv run --extra web --extra dev pytest`.
- Un brouillon ne réserve pas et ne vend pas. Réserver les exemplaires ensemble
  par une transaction. Une vente, annulation ou retour doit garder le stock et
  l'historique cohérents ; renseigner séparément les paiements, frais et remboursements.
- Les lots de doublons tournent seuls sur le serveur : rotation quotidienne
  sous le compte restreint `lilydex-lots` (`pokeprice-lots-rotate.timer`),
  clé lots renouvelée sous `pokeprice` (`pokeprice-lots-key.timer`). Lire
  `journalctl -u pokeprice-lots-rotate.service` ; une sortie en échec sur un
  429 de quota attend le lendemain, un 401 demande de relancer le
  renouvellement (`systemctl start pokeprice-lots-key.service`). Le
  renouvellement depuis le poste n'est qu'un repli, jamais en même temps
  (`docs/AGENT_CONTROL.md#agent-des-lots-sur-le-serveur`).
- Préparer les annonces et les lots localement. L'autorisation de gestion ne
  vaut pas publication d'annonce, message à un acheteur, transaction ou achat
  de service. Respecter les autorisations explicites de la session pour ces actions.

Le site est en production sur Oracle Cloud (`docs/DEPLOYMENT.md`). Le serveur
fait une sauvegarde vérifiée chaque nuit ; le portable la rapatrie et en envoie
une copie chiffrée sur Google Drive (`docs/DAILY-BACKUPS.md`). Google Drive sert
seulement aux copies de sauvegarde, pas à l'hébergement.

## Banc d'essai : séance de vérification

- `pokeprice-manage --data <base> bench-harvest` compte les variantes déjà
  confirmées par une personne, par langue, finition et provenance ;
  `bench-sample` propose les cartes à vérifier ensuite sur la carte physique,
  dans l'ordre du classeur (`--format sheet` pour la feuille à remplir). Les
  deux ouvrent la base en lecture seule et exigent `--data`.
- La vérité du banc est humaine : ne confirmez jamais une variante à la place
  de la personne, et ne lui montrez aucune lecture avant qu'elle ait noté ce
  qu'elle voit. Sa saisie porte un motif qui commence par « Vérification à
  l'aveugle (banc) ». Détail : [banc d'essai](../../docs/BANC-RECONNAISSANCE.md).
