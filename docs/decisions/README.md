# Fiches de décision

> **Pour qui :** toute personne qui veut comprendre pourquoi le projet est construit ainsi.
> **Vous y trouverez :** une fiche par choix important : contexte, options, mesure, décision, conséquences.

Une décision remplacée n'est pas réécrite : la fiche suivante la cite et
l'ancienne passe au statut « remplacée ».

| N° | Décision | Date |
|---|---|---|
| [0001](0001-application-maison.md) | Une application maison plutôt qu'un logiciel existant | 2026-10-04 |
| [0002](0002-oracle-cloud-serveur-fait-foi.md) | Oracle Cloud gratuit, et le serveur fait foi | 2026-10-16 |
| [0003](0003-drive-depuis-le-portable-chiffre.md) | Seul le portable accède à Drive, et les copies sont chiffrées | 2026-10-18 |
| [0004](0004-gemini-seul-lecteur.md) | Gemini seul lecteur de texte | 2026-10-13 |
| [0005](0005-langue-sans-tesseract.md) | Un contrôle de cohérence de la langue plutôt que Tesseract | 2026-10-14 |
| [0006](0006-dinov2-marge.md) | DINOv2 plutôt que CLIP, avec une marge de 0,05 | 2026-10-13 |
| [0007](0007-seuils-confort-securite.md) | Seuils de confort et seuils de sécurité, jugés sur le pire de deux passages | 2026-10-13 |
| [0008](0008-reverses-examen-physique.md) | Les reverses de valeur sont vérifiées à la main | 2026-10-13 |
| [0009](0009-torch-cpu-arm.md) | torch pour processeur seul sur le serveur ARM | 2026-10-18 |
| [0010](0010-porte-energie.md) | La porte énergie, avec une marge de 0,10 | 2026-10-16 |
| [0011](0011-referentiel-mode-audit.md) | Le référentiel des impressions en mode audit | 2026-10-13 |
| [0012](0012-agent-brouillons.md) | Le pilote agent n'écrit que des brouillons | 2026-10-19 |
| [0013](0013-pas-de-synchronisation.md) | Pas de synchronisation entre le portable et le serveur | 2026-10-20 |
| [0014](0014-corrections-agent-autorisees.md) | L’agent applique seulement les corrections déjà autorisées | 2026-10-20 |
| [0015](0015-energies-de-base-en-vrac.md) | Les énergies de base confirmées partent en vrac | 2026-10-23 |
| [0016](0016-guide-des-prix-cardmarket.md) | Le guide des prix officiel de Cardmarket complète TCGdex | 2026-10-23 |
| [0017](0017-python-3-11-minimum.md) | Python 3.11 au minimum | 2026-10-27 |
| [0018](0018-reservation-sans-compte.md) | Une réservation se demande sans compte | 2026-10-27 |
| [0019](0019-les-cartes-de-lily.md) | Le produit s'appelle Les cartes de Lily | 2026-10-27 |
| [0020](0020-textes-dans-des-dictionnaires.md) | Les textes de la vitrine vivent dans des dictionnaires JSON | 2026-10-27 |
| [0021](0021-autonomie-maximale.md) | Les agents agissent seuls, sauf l'argent, l'irréversible et le bradage | 2026-11-03 |
| [0022](0022-agent-confirme-ou-demande-photo.md) | L'agent confirme sur preuves concordantes, sinon il demande une photo | 2026-11-03 |
| [0023](0023-cote-retenue-marche-instable.md) | La cotation en lot retient une cote qu'un marché instable ferait bondir | 2026-11-03 |
| [0024](0024-deplacements-en-lot.md) | Un déplacement en lot refuse les cartes engagées dans un lot ou une vente et s'applique tout ou rien | 2026-11-04 |
| [0025](0025-photo-page-classeur-gestion.md) | Une photo de page de classeur 3×3 se dépose dans la gestion comme un lot de photos annulable | 2026-11-03 |
| [0026](0026-plancher-anti-bradage-gestion.md) | Le plancher anti-bradage s'applique aussi aux prix fixés depuis la gestion | 2026-11-04 |
| [0027](0027-frais-de-port-et-conditions-de-vente.md) | Les frais de port s'affichent avant la réservation avec recommandé obligatoire dès 50 € et remise en main propre gratuite | 2026-11-04 |
| [0028](0028-reserve-de-photos-par-empreinte.md) | Le serveur garde ses photos une seule fois, dans une réserve par empreinte, et le portable reconstitue l'archive autonome | 2026-11-04 |
| [0029](0029-assistant-de-gestion.md) | Un assistant de gestion : un brief du jour, une file « À toi », puis un chat qui ne passe que par des outils fermés (proposée) | 2026-11-04 |
| [0030](0030-derogations-plancher.md) | Un prix sous le plancher devient une demande de dérogation qu'une personne tranche | 2026-11-04 |
| [0031](0031-modele-du-chat.md) | Le chat de gestion passe par Gemini Flash, avec une clé à lui, tant qu'aucun modèle local ne tient sur le serveur | 2026-11-04 |
| [0032](0032-outils-assistant-lecture.md) | Le chat de gestion lit par huit outils fermés, sous une portée de délégation en lecture seule (proposée) | 2026-11-04 |
| [0033](0033-notifications-web-push.md) | La gestion installée reçoit ses alertes par Web Push ; ntfy, d'abord gardé en secours, est retiré | 2026-11-04 |
| [0034](0034-conversations-du-chat.md) | Les conversations du chat restent 30 jours au plus, dans un fichier à part, hors des sauvegardes | 2026-11-04 |
| [0035](0035-connaissances-de-l-assistant.md) | Le chat connaît la gestion par une carte courte dans sa consigne et lit le guide à la demande (proposée) | 2026-11-05 |
| [0036](0036-contexte-de-la-question.md) | Chaque question du chat part avec ce que l'écran affiche, par liste blanche, comme une donnée (proposée) | 2026-11-05 |
| [0037](0037-comptage-et-nombres.md) | Le chat compte par un outil serveur, et chaque nombre de sa réponse vient d'un outil (proposée) | 2026-11-05 |
| [0038](0038-capture-des-echecs.md) | Le chat garde les réponses signalées, par un 👎 ou par un signal du serveur, pour en tirer des cas du banc sans donnée réelle (proposée) | 2026-11-05 |
| [0039](0039-alerte-de-cout-du-chat.md) | Le chat prévient une fois par mois quand son coût estimé atteint 30 €, sans plafond dur (proposée) | 2026-11-05 |
| [0040](0040-preuve-adresse-client.md) | Le lien transmis par le vendeur prouve l'adresse avant changement d'identifiant ou rattachement des demandes invitées | 2026-11-06 |
| [0041](0041-energies-offertes-dans-les-lots.md) | Les énergies en vrac sont offertes dans les lots, sans changer de tranche postale | 2026-11-09 |
| [0042](0042-marge-du-plancher-reglage-administrateur.md) | La marge du plancher anti-bradage est un réglage de la base, réservé à l'administrateur | 2026-11-10 |
| [0043](0043-banc-provenance-et-intervalles.md) | Le banc d'essai publie ses intervalles et la provenance de sa vérité | 2026-11-10 |
| [0044](0044-outil-des-lots-par-l-api-agent.md) | L'outil des lots passe par l'API agent, sous trois permissions réservées à l'administrateur | 2026-11-10 |
| [0045](0045-cartes-sorties-d-un-lot-en-annonce-unitaire.md) | Une carte qui quitte un lot revient seule en vitrine à partir de 1 € | 2026-11-11 |
| [0046](0046-decouper-webapp-par-groupe-de-routes.md) | `webapp.py` est découpé par groupe de routes, par déplacements à l'identique prouvés par des instantanés | 2026-11-19 |
| [0047](0047-import-de-classeur-sur-le-serveur.md) | Un classeur s'importe page par page sur le serveur, en tâche de fond moins prioritaire que le site, et s'arrête au budget Gemini | 2026-11-20 |
| [0048](0048-serie-de-prises-de-pres.md) | Les prises de près se font en série, dans l'ordre du classeur, sur la liste que l'agent tient même en simulation | 2026-11-21 |
| [0049](0049-etat-sans-manipulation.md) | Aucune carte ne sort du classeur pour juger son état : le recto suffit sous 10 €, le verso attend la vente | 2026-11-21 |
| [0050](0050-confirmer-par-facette.md) | L'agent de revue enregistre chaque facette établie, sauf si une photo demandée l'effacerait | 2026-11-25 |
| [0051](0051-porte-sur-les-erreurs-graves.md) | La porte de l'agent de revue compte les erreurs d'état graves, et le réglage gouverne toute écriture automatique | 2026-11-25 |
| [0052](0052-pli-en-main-et-bareme-cardmarket.md) | L'état se note sur le barème écrit de Cardmarket, et un pli signalé en main plafonne la note à LP | 2026-11-25 |
| [0053](0053-holo-de-face-seulement-sans-version-mate.md) | Une illustration holo vue de face ne se confirme que si le catalogue exclut la version mate | 2026-11-25 |
| [0054](0054-modele-gemini-unique.md) | La lecture des cartes reste sur Gemini 3.8 Flash, sous un nom de modèle unique et réglable | 2026-11-25 |
| [0055](0055-etat-note-par-une-personne.md) | Une personne note l'état, et l'agent de revue n'écrit une facette que si son propre réglage l'y autorise | 2026-11-28 |
| [0057](0057-effacer-des-demandes-closes.md) | Des demandes closes s'effacent une à une, le compte du client gardé | 2026-12-09 |
| [0058](0058-maintenance-du-serveur-par-l-agent.md) | Le serveur se met à jour et redémarre seul, selon des règles écrites dans le code | 2026-12-12 |
| [0059](0059-deux-autonomies-metier-et-serveur.md) | Deux autonomies : maximale sur le métier, par code déterministe sur le serveur | 2026-12-12 |
| [0060](0060-avis-prives-sans-identite.md) | Les avis des visiteurs sont privés et sans identité | 2026-12-22 |

## Écrire une fiche


Copiez une fiche existante. Le titre dit la décision, pas le sujet. Donnez les
options réellement envisagées, avec leurs chiffres quand ils existent, et les
conséquences acceptées, y compris les mauvaises.
