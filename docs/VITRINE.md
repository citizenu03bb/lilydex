# La vitrine publique

> **Pour qui :** toute personne qui veut comprendre ou faire évoluer la partie publique du site.
> **Vous y trouverez :** ce que fait la vitrine, ce qui est public et ce qui ne l'est jamais, le prix affiché, le modèle de données, les routes, les garde-fous et les prochaines étapes.
> **Statut :** en vigueur. Le mode d'emploi pour l'équipe est dans le [guide de l'application](APP.md#publier-en-vitrine).

La vitrine est la page d'accueil du site, ouverte sans compte. Elle montre une
sélection explicite de cartes à vendre. Un visiteur **demande une réservation**
avec son nom et son e-mail, sans compte ni mot de passe ; le vendeur accepte la
demande en tout ou en partie : l'acceptation crée un **lot réservé** dans le
circuit de vente habituel (paiement déclaré, expédition, clôture) et valide le
client. Il n'y a ni paiement en ligne, ni service d'e-mail : le vendeur
contacte le client depuis sa propre messagerie, et c'est sa réponse qui
vérifie l'adresse.

Les pages et l'API publiques vivent dans `src/pokeprice/routes/storefront.py`
(pages, adresse propre d'une carte, `robots.txt`, plan du site) et
`src/pokeprice/routes/public.py` (recherche, inscription, devis, demandes des
invités, annonces et photos) ; les comptes des clients sont dans
`routes/accounts.py`. La [carte des modules](ARCHITECTURE-WEB.md) situe le reste.

La vitrine s'affiche sous le nom **Les cartes de Lily**. Ce nom vient de
`SITE_NAME` (`src/pokeprice/brand.py`), que le serveur insère dans chaque page à
la place de `{{site_name}}` ; le logotype (`{{site_wordmark}}`) le coupe avant
son dernier « de ». Son en-tête compact présente la collection, sans bouton
d'exploration : la recherche est directement visible. **Comment réserver** reste accessible, y compris sur téléphone, à côté
de **Ma sélection**. Le menu **Compte** réunit connexion, inscription, suivi
des demandes et choix du thème. La palette crème, sauge et terracotta suit les
thèmes Clair, Sombre et Dense ; les polices restent locales et la politique de
sécurité des contenus reste inchangée.

Les vignettes montrent toute la photo, sans en recadrer les bords. Une seule
phrase explique leur provenance. L'état estimé ne devient pas une affirmation :
une vignette sans état confirmé indique « État à confirmer ». La phrase
au-dessus de la grille et la fiche expliquent ces mots : personne n'a encore
vérifié l'état carte en main, il faut se fier à la photo. Un lot porte une pastille
colorée, « Lot · N cartes », et précise que son prix concerne l'ensemble ; ses
énergies offertes sont annoncées à part. Dans **Ma
sélection**, chaque ligne montre aussi le recto de la première carte.

Le panier conserve une sélection sur l’appareil. Au rechargement, à son ouverture
et avant tout envoi, il redemande au serveur le prix et la disponibilité de
chaque publication. Un article indisponible est retiré et nommé. Un prix modifié
s’affiche avec son ancien prix ; le visiteur vérifie la sélection puis clique
de nouveau sur **Envoyer la demande** pour accepter les montants affichés.
Si la vérification échoue, le panier est conservé et la demande attend un nouvel
essai. L’envoi transmet les prix acceptés pour chaque article. Le serveur les
compare aux prix courants dans la transaction qui crée la demande : une
modification entre le devis et l’envoi produit un conflit explicite et ne crée
aucune demande. Cette règle s’applique avec ou sans compte.

## Les règles

| Sujet | Règle |
|---|---|
| Visibilité | Vitrine ouverte, sans compte ; un compte sert seulement à suivre ses demandes |
| Prix affiché | Voir [le prix affiché](#le-prix-affiché) ; plancher absolu 0,50 € et plancher anti-bradage (référence moins la marge réglée par l'administrateur, 15 % par défaut) ; sous le plancher, lots ou cadeaux |
| Comptes clients | Identité invitée isolée pour une demande sans adresse prouvée, ou compte par inscription ; l'approbation du vendeur ne prouve pas l'adresse |
| Mot de passe | Choisi par un lien à usage unique que le vendeur colle dans son e-mail ; le même lien sert en cas d'oubli |
| Réservation | Une demande ne bloque rien ; les cartes sont réservées à l'**acceptation** |
| Paiement | Wero, virement ou PayPal, réglés par l'administrateur ; le client voit les coordonnées, le montant et la référence du lot seulement tant que le lot est réservé et non payé ; `/a-propos` nomme les moyens, sans coordonnées |
| Expédition | Calculée au panier selon les tarifs postaux (lettre suivie ou recommandé obligatoire dès 50 € de cartes) ; remise en main propre gratuite |
| Conditions de vente | Accessibles sur `/conditions` et `/en/conditions` : délais, retours, moyens de paiement et expédition |
| E-mail | Aucun service d'envoi ; Brevo ou Mailjet, avec un domaine deSEC pour SPF et DKIM, quand le volume ou les mots de passe oubliés le justifieront |
| Indexation | Vitrine ouverte aux moteurs de recherche ; `POKEPRICE_INDEXING=off` remet `noindex` ; voir [Partage et indexation](#partage-et-indexation) |

## Ce qui est public, et ce qui ne l'est jamais

**Public**, pour une carte publiée dont tous les exemplaires sont disponibles :
photo du recto (et du verso s'il est photographié, sinon la fiche le dit), nom,
extension, numéro, langue, variante, état **s'il est confirmé** (sinon « État
à confirmer : voir la photo »), tampon et distribution, prix affiché et sa
date, identifiant de la publication.

Le tri « Les plus récentes » range les publications par jour, puis par nom : une
publication en masse se lit dans l'ordre alphabétique. Les tris par prix
départagent les égalités de la même façon.

La recherche lit le nom de la carte, son extension, son numéro et ses noms du
catalogue TCGdex dans les autres langues (`catalog_names`) : « eevee » trouve
Évoli. Sans résultat exact, elle pardonne une faute de frappe (lettre en trop,
en moins, changée ou inversée) dans les mots de cinq lettres ou plus, et la
page annonce des résultats approchés.

Les filtres **Extension**, **Langue**, **Budget max**, **Finition**, **État**, **Type** et le tri
sont visibles sur ordinateur. Sur téléphone, la recherche et le tri restent
accessibles ; **Filtres** ouvre une vue dédiée avec les mêmes champs, le nombre
de critères actifs, la remise à zéro et **Voir les N annonces**. Fermer cette
vue ou appuyer sur Échap conserve les critères et ramène le focus au bouton.
Les critères actifs s'affichent aussi sous forme de boutons à retirer.

Sur téléphone, quand le formulaire quitte l'écran, une barre compacte reste en
haut avec la recherche, **Filtres** et le tri. Fermer **Filtres** sans rien
changer ramène aux mêmes cartes ; un critère modifié ramène aux premiers
résultats. Après deux hauteurs d'écran, **↑ Haut** remonte en haut de page, et
le focus avec lui ; le défilement est immédiat si le système demande moins
d'animations.

La vue Filtres conserve la recherche, le compteur et les critères actifs à
l'écran. Les changements s'appliquent immédiatement ; la fermeture conserve les
choix. Le titre principal reste accessible et le lien d'évitement mène toujours
au champ de recherche. Les contrôles de saisie ont une bordure distincte des
séparateurs pour rester repérables dans chaque thème.

Pendant une recherche, un statut visible et annoncé accompagne le chargement.
Si le réseau ou la réponse du serveur échoue, la vitrine affiche un message dans
la langue de la page et **Réessayer**, aussi accessible hors de la vue Filtres.
Les résultats précédents restent identifiés comme tels ; la recherche et les
critères sont conservés. Après l'échec d'**Afficher plus**, la reprise recharge
la page manquante sans retirer les cartes déjà affichées. Une recherche sans
résultat propose **Voir toutes les annonces** pour remettre les critères à zéro.

Le serveur applique tous les critères avant la pagination de 48 publications.
Le compteur indique le total des annonces correspondantes, cartes seules et
lots compris. Pour un lot, Langue, Extension, Finition et État doivent correspondre
à un **même exemplaire** ; la recherche textuelle examine l'ensemble du lot.
**Type** garde les cartes seules ou les lots ; un lot est une publication de
plusieurs exemplaires, énergies offertes comprises.
Le budget porte sur le prix du lot entier, dont la fiche conserve toutes les
cartes. Une carte réservée ou retirée fait disparaître toute sa publication.

Les choix de langue, extension, finition et état viennent de toutes les publications
disponibles, indépendamment du filtre et de la page courants (`languages`,
`extensions`, `finishes`, `conditions` dans la réponse). Une finition non renseignée n'est
pas assimilée à « Normale ». La finition affichée et filtrée reste celle de
l'exemplaire, selon la même liste de libellés publics que la fiche.

Le filtre d'état utilise uniquement le grade confirmé. **À confirmer** réunit
les grades absents ou non confirmés, même si la gestion possède une estimation.
NM/EX est distinct de NM et EX ; MT reste reconnu pour les grades historiques.
Un lot peut correspondre à plusieurs états sans que tous ses membres les
partagent. La légende des grades rappelle qu'ils ne constituent pas une
certification externe. Un critère partagé reste retirable même si sa dernière
publication disparaît.

Chaque carte a son adresse, `/carte/<identifiant de la publication>`, que la
fiche permet de copier. Une carte retirée renvoie 404 avec la vitrine et un
message. Les filtres s'écrivent après le `#`
(`/#q=eevee&langue=en&extension=Jungle&finition=reverse&condition=EX&type=single&tri=price`) :
le serveur ne les voit pas, et `/` garde sa redirection des anciens liens de
gestion. Le bouton Retour ferme la fiche ouverte. Les vignettes sont des liens
vers cette adresse : un clic ouvre la fiche sur place, un clic milieu ou
Ctrl+clic l'ouvre dans un nouvel onglet. Le filtre de langue ne propose que les langues
d'au moins une carte en vente (`languages` dans la réponse de recherche).

La vitrine existe en français, à `/`, et en anglais, à `/en/` : mêmes cartes,
mêmes adresses sous le préfixe (`/en/carte/<identifiant>`, `/en/a-propos`). Un
lien dans l’en-tête mène à l'autre langue sur la même carte, avec les mêmes
filtres. La langue suit l'adresse, sans cookie ni redirection. Les textes sont
dans `web/messages/` ([fiche 0020](decisions/0020-textes-dans-des-dictionnaires.md)) ;
l'API publique envoie des codes (finition, statut), que la page nomme. Une
erreur que le visiteur peut rencontrer (carte retirée, mot de passe erroné,
trop de requêtes…) arrive avec son `detail` en français et un `code`, que la
page affiche dans sa langue ; un `detail` sans code connu s'affiche tel quel.

La fiche est une visionneuse : une photo à la fois, en grand, et les
informations dessous. **Verso** (ou **R**) retourne la carte ; pour un lot, le
même bouton passe d'une photo à la suivante. ‹ et › (ou ← et →, ou un
glissement horizontal sur la photo au téléphone) passent à la carte voisine
dans l'ordre de la liste filtrée, en chargeant la suite au besoin ; l'adresse
suit la carte affichée sans ajouter d'étape à l'historique, si bien que Retour
ramène toujours à la liste. Sur téléphone la fiche occupe tout l'écran ; sur
ordinateur, **Agrandir la fiche** (ou **F**) met la photo à gauche et les
informations à droite, un choix mémorisé sur l'appareil.

**Zoomer la photo** ouvre le mode photo dans la même fiche. Le curseur et les
boutons +/− règlent le grossissement, **Ajuster** montre tous les bords.
La souris déplace la photo agrandie ; sur téléphone, le défilement reste natif.
Au clavier, les flèches déplacent l'image lorsque sa zone a le focus. Elles ne
changent alors pas de carte. Le premier Échap revient à la fiche et le suivant
la ferme. Changer de face ou de publication réinitialise le zoom. Le contrôleur
de zoom est partagé avec la visionneuse de gestion ; les routes photo et les
dialogues restent propres à chaque interface.

Pendant le premier chargement, la grille montre huit vignettes d'attente : la
marque de Lily, estompée, qui respire doucement (immobile si le système demande
moins d'animations), au-dessus de barres grises à la place du texte. Elles ont
la taille des vraies vignettes, qui les remplacent sans décaler la page ; sans
JavaScript, elles restent masquées. En cas d'erreur, elles laissent la place au
message et au bouton pour réessayer.

La grille choisit une définition selon la place réellement occupée et la
densité d'écran, en WebP dès la plus petite (`grid1`), avec repli JPEG. Les
premières vignettes et la photo de la fiche se chargent aussitôt, avec la
priorité haute pour la première ; les suivantes attendent d'approcher de
l'écran. La fiche utilise une variante de consultation WebP, si disponible,
avec repli JPEG. Une petite source n'est jamais agrandie pour fabriquer une
variante ; un JPEG déjà adapté et sans métadonnée privée évite une recompression
inutile. La photo complète de consultation se charge à la demande du zoom,
sans précharger les voisines. L'original privé de prise de vue n'est pas exposé.

Les dimensions réelles et les variantes par face sont publiques dans `media`,
à côté du tableau `photos`. Les dérivés sont un cache reconstructible, lié au
contenu et aux paramètres d'encodage. Remplacer une photo change le dérivé ;
chaque accès vérifie à nouveau la disponibilité de la publication avant de
servir le cache.

L'entretien du cache public s'exécute séparément des sauvegardes. Il conserve
les dérivés des rectos et versos encore référencés par les exemplaires, y compris
hors vitrine, réservés ou supprimés. Il retire uniquement des dérivés reconnus
et non référencés, âgés d'au moins 30 jours, dans une limite de 200 fichiers et
64 Mio par passage. La base et les photos sources restent intactes. La commande
manuelle présente une simulation avant `--apply` ; la procédure figure dans
[Héberger le site](DEPLOYMENT.md#entretenir-le-cache-public).

Le serveur produit le titre, la description et les métadonnées Open Graph et de
carte sociale dans le HTML initial, sans JavaScript, en français et en anglais.
Un lot conserve son prix global et sa première photo publique. L'origine
`POKEPRICE_PUBLIC_ORIGIN` fournit les URL absolues ; sans cette configuration,
les titres et descriptions restent présents, les URL et images sociales sont
omises. Une publication indisponible répond 404 avec des métadonnées génériques
et garde `noindex` dans tous les cas. Le site refuse la photo au prochain accès
après retrait ; un service tiers peut conserver un aperçu déjà copié.

**Donner mon avis**, dans le pied de page et le menu **Compte**, ouvre un court
formulaire : un sujet et un message. Il ne demande ni nom ni e-mail, prévient
que l'équipe ne peut pas répondre et que le message s'efface après 6 mois. En
cas d'échec, le texte reste dans le formulaire. Les avis ne sont pas publiés.

### Partage et indexation

Un lien partagé garde ses paramètres de suivi : `/?fbclid=…`, `/?utm_source=…`,
`gclid`, `igshid` ou tout paramètre inconnu servent la vitrine et comptent la
visite. Seuls les paramètres des anciens liens de gestion (`view`, `display`,
`q`, `album`, `stock`, `status`, `variant`, `sort`, `review`, `threshold`,
`limit`, `offset`, lus par `app.js`) redirigent en 301 vers `/gestion` avec la
même requête. La vitrine filtre dans le fragment (`#q=…`), jamais dans la
requête.

L'en-tête de la vitrine, des pages À propos et des fiches `/carte/{id}` porte,
quand `POKEPRICE_PUBLIC_ORIGIN` est configurée, `rel="canonical"` (l'adresse
sans paramètres) et `rel="alternate"` en `hreflang` `fr`, `en` et `x-default`
(la version française). Une fiche est `og:type` `product` et contient un bloc
JSON-LD schema.org `Product` avec son `Offer` : prix en euros, disponibilité
`InStock`, état `UsedCondition`, adresse et image publique si l'origine est
connue. Ce bloc est une donnée (`application/ld+json`), que la CSP
`script-src 'self'` n'exécute pas ; `<` y est échappé. Une carte sociale avec
image est `summary_large_image`, sans image `summary`.

Le corps d'une fiche `/carte/{id}` contient aussi sa version HTML, écrite par le
serveur à la place de `{{card_summary}}` : photo du recto avec son texte
alternatif, nom, extension, numéro, état et prix ; pour un lot, son titre, sa
description et la liste des cartes qu'il contient. Les robots et les lecteurs
sans JavaScript lisent ainsi la fiche. Dès que les scripts se chargent, le bloc
est masqué avant le premier affichage : la grille ne bouge pas sous la fenêtre
de la fiche. Sa photo est la variante de grille, plus légère que l'image de
partage.
`storefront.js` retire ensuite le bloc quand la fiche s'ouvre. Une fiche absente (404) n'en a pas.

La vitrine est ouverte aux moteurs de recherche par défaut. Le réglage
`POKEPRICE_INDEXING` de l'environnement du serveur la ferme avec `off`, `0`,
`false`, `no` ou `non` ; toute autre valeur, ou son absence, la laisse ouverte.
Allumé :

- la vitrine, `/en/`, les pages À propos et les fiches en vente perdent leur
  `noindex`, injecté par le serveur à la place de `{{robots}}` ; une fiche
  absente (404) le garde ;
- les photos publiques `/api/public/listings/{id}/photo` ne portent plus
  `X-Robots-Tag` ; le reste de `/api/` et `/gestion` le gardent ;
- `/robots.txt` interdit `/gestion` et `/api/` sauf les photos publiques, et
  donne la ligne `Sitemap` si l'origine est configurée ;
- `/sitemap.xml` liste l'accueil, l'À propos et chaque publication en vente, en
  français et en anglais, avec leurs `xhtml:link` `hreflang` et la date du prix
  en `lastmod`. Sans origine publique, il répond 404 : les URL absolues ne se
  déduisent jamais de l'en-tête `Host`.

Éteint, toutes les pages publiques portent `noindex`, les photos publiques
`X-Robots-Tag`, et `/robots.txt` et `/sitemap.xml` répondent 404.

Les actions de la fiche suivent les informations dans le défilement : elles ne
recouvrent ni le prix ni l'état. Sur téléphone, la hauteur de la photo laisse
de la place au nom et au prix, tandis que les faits et les actions restent
accessibles en faisant défiler la fiche.

**Jamais exposé hors de la gestion** : notes, provenance, événements, relevés
et historique de prix, prix de référence brut, alertes, état estimé non
confirmé, album, page et pochette, autres exemplaires, lots, ventes, acheteurs,
comptes. L'identifiant public est celui de la publication, jamais celui de
l'exemplaire. Les réponses publiques sont construites champ par champ, à partir
d'une liste blanche (`Storefront` dans `listings.py`).

## Le prix affiché

La fonction pure `display_price` de `pricing.py` propose le prix d'un
exemplaire, ou les raisons pour lesquelles il ne peut pas être publié seul. Le
prix proposé est le premier disponible dans cet ordre :

1. le prix saisi au moment de publier ;
2. si l'état est confirmé, l'estimation sur les offres Cardmarket au même état,
   arrondie au dixième supérieur ;
3. si l'état est confirmé, le prix saisi à la main sur la fiche, arrondi de
   même ;
4. la tendance du dernier relevé, arrondie au dixième supérieur, si la variante
   est confirmée, l'état MT, NM ou EX et la tendance inférieure à 10 €.

Aucune décote selon l'état n'est appliquée. Le plancher absolu de 0,50 € se compare
au montant avant l'arrondi : une carte à 0,41 € va dans un lot ou se donne.
Un prix fixé à la main depuis la gestion (`Listings.publish`, `src/pokeprice/listings.py`)
ne descend jamais sous le **plancher anti-bradage** (`lot_floor_cents` dans
`src/pokeprice/pricing.py`) : la valeur de référence diminuée de la marge
(15 % par défaut, entier borné de 0 à 50, arrondi au centime supérieur), ni sous
0,50 € ([décision 0026](decisions/0026-plancher-anti-bradage-gestion.md)).
La marge est un réglage de la base, que seul un administrateur connecté modifie
dans **Réglages → Plancher anti-bradage** ; chaque changement est journalisé avec
son auteur, sa date, l'ancienne et la nouvelle valeur. Ni une clé d'agent, ni
l'outil de lots, ni une variable d'environnement ne la desserre
([décision 0042](decisions/0042-marge-du-plancher-reglage-administrateur.md)).
Le même panneau règle l'**âge de rotation des lots en ligne** : un lot en
ligne composé par l'outil des lots et toujours invendu après ce nombre de jours
(14 par défaut, entier de 3 à 90) est remplacé à la rotation suivante, sans
baisse de prix. Ce réglage vit aussi dans la base (`lot_rotation_days` dans
`src/pokeprice/lots/settings.py`), seul un administrateur connecté le change,
chaque changement est journalisé, et aucune clé d'agent n'y a accès.
Pour un lot, ce plancher s'applique à la somme des valeurs de référence de ses
exemplaires. Une carte dont la variante est à vérifier compte pour la plus basse des cotes
de ses variantes possibles. Une carte sans référence (ou à 0) garde le seul plancher de 0,50 €,
et le message de refus le précise. Le prix figé dans une publication ne change
que si le vendeur le change ; un relevé plus récent est seulement signalé.

## Le modèle de données

Chaque évolution de la base suit la règle du projet : copie de la base avant la
migration, transaction, `PRAGMA user_version` incrémenté.

- `users` accueille le rôle `client`, avec `email` (unique, insensible à la
  casse, vide pour les comptes de l'équipe), `display_name`, `status`
  (`pending`, `active`, `refused`) et `consent_at`. Un client né d'une demande
  sans compte a pour mot de passe le hachage d'une valeur aléatoire oubliée
  aussitôt : aucune connexion n'est possible avant un lien.
- `pending_email` conserve l'adresse de changement demandée sans modifier
  l'identifiant ; `email_verified_at` enregistre la preuve par lien. Une
  identité `guest_account` garde `email` à `NULL` et ne partage jamais le mot
  de passe d'un compte inscrit avec la même adresse.
- `password_links` : `token_hash`, `user_id`, `created_by`, `created_at`,
  `expires_at`, `email` (la destination du lien, figée).
- `listings` : une publication. `id` (public), `state` (`online`, `offline`),
  `price_cents`, `price_mode` (`trend`, `manual`, `offers`), `price_source`,
  `price_date`, `published_at`, `published_by`, `version`. Ses exemplaires
  sont dans `listing_items(listing_id, copy_id)` : une seule ligne pour une
  carte, plusieurs pour un lot. L'index `single_listing` garantit qu'un
  exemplaire n'est que dans une publication en ligne.
- `requests` : `id`, `client_id`, `status` (`sent`, `accepted`,
  `partially_accepted`, `refused`, `expired`, `cancelled`), `message`,
  `sale_id` (le lot créé à l'acceptation), `created_at`, `expires_at`,
  `version`, `client_email`, `client_name` (coordonnées figées de la demande),
  `guest` (provenance sans connexion), `contact_known` (origine connue ou
  retrouvée par le vendeur). `identity_json` garde en privé les identités
  historiques utiles à l'effacement ; il n'est pas rendu au client.
  L'acceptation copie les coordonnées connues dans le lot ; l'effacement les
  retrouve même après un changement du profil.
- `request_items` : `request_id`, `listing_id`, `price_cents` figé à la
  demande, `outcome` (`pending`, `accepted`, `unavailable`, `refused`).
- `settings` : `key`, `value_json`, `updated_by`, `updated_at`. La clé
  `payment` garde l'identifiant Wero (téléphone ou e-mail), l'IBAN, vérifié par
  sa clé, son titulaire et le PayPal (e-mail ou lien paypal.me) ; une valeur
  vide signifie que le moyen n'est pas proposé.
- `feedback` : un avis sur le site. `id`, `topic`, `message`, `language`,
  `created_at`, `read_at` (vide tant qu'il n'est pas lu) ; rien sur son auteur.

Après l'acceptation, le client voit le statut du lot : `reserved`, `sold`,
`shipped`, `completed`, `cancelled` ou `returned`, et la référence de paiement
du lot (`LILY-` suivi de huit caractères de son identifiant). Tant que le lot
est réservé et non payé, la demande porte aussi `payment` : total (prix du lot
et port facturé), port, référence et moyens de paiement.

## Les routes

**Publiques**, sans cookie, en lecture seule, limitées à 300 lectures par
minute et par adresse :

- `GET /` : la vitrine (`web/storefront.html`, `.js`, `.css`), séparée de la
  gestion : elle ne charge aucun code de gestion. `/vitrine` y redirige.
  `GET /robots.txt` et `GET /sitemap.xml` existent sauf avec `POKEPRICE_INDEXING=off`.
- `GET /en/` et `GET /en/carte/{id}` : la même vitrine en anglais ; `/en` y
  redirige.
- `GET /a-propos` : qui vend, comment se passe un achat, données conservées,
  contact, code source. `GET /en/a-propos` en est la traduction anglaise
  (`web/about.en.html`) ; elle annonce que la version française fait foi.
- `GET /api/public/listings` : recherche `q` (nom, extension, numéro), `language`,
  `extension` (nom exact), `finish` (`non_holo`, `holo`, `holo_border`, `reverse`
  ou `special`), `condition` (grade exact ou `unknown`), `kind` (`single` ou `lot`), `max_eur`, `sort`, `limit`,
  `offset` ; seulement les publications
  en ligne dont tous les exemplaires sont disponibles. Un critère vide ne filtre
  pas ; les finitions inconnues sont refusées.
- `GET /api/public/listings/{id}` et `GET /api/public/listings/{id}/photo` :
  détail et photo par identifiant de publication, 404 si la carte n'est plus
  publiée. Le détail reçoit `view=1` à chaque ouverture de fiche pour mesurer
  cette ouverture ; les tailles de photos et le zoom ne la comptent pas à nouveau.
  La photo accepte `item`, `side`, `size` (`thumb`, `full`, `grid1`, `grid2`, `grid3`,
  `view`, `view2`) et `format` (`jpeg`, `webp` selon les variantes proposées). `thumb` et
  `full` conservent leur format JPEG ; `grid1`, de même taille que `thumb`, n'est
  proposé qu'en WebP ; les dimensions annoncées sont celles
  réellement produites.
- `POST /api/public/quote` : devis sans réservation, limité à 50 publications
  distinctes ; renvoie les articles disponibles (identifiant, libellé public,
  prix en centimes, nombre de cartes), les identifiants indisponibles, le
  sous-total et les frais d’envoi selon le mode de livraison. Les montants
  acceptés sont obligatoires dans `expected_prices` (identifiant → centimes
  entiers) sur les deux routes de création de demandes. Un conflit 409 porte
  le code `basket_changed`, les articles dont le prix change et le devis
  courant ; une publication retirée ne révèle aucun de ses champs privés.
- `POST /api/public/feedback` : un avis sur le site, `topic` (`navigation`,
  `search`, `photos`, `reservation` ou `other`), `message` de 3 à 2 000
  caractères, `language` (`fr` ou `en`).
- `POST /api/public/signup` : e-mail, nom, mot de passe de 10 caractères au
  moins, lecture de l'information sur les données ; crée un compte `pending`.
  La réponse et son délai sont les mêmes, que l'adresse soit connue ou non ;
  5 inscriptions par heure et par adresse au plus.
- `POST /api/public/requests` : la demande sans compte (cartes, message, nom,
  e-mail, lecture de l'information sur les données). Sans preuve préalable de
  l'adresse, la demande reçoit une identité invitée isolée, même si un compte
  inscrit utilise cette adresse. Un compte à l'adresse prouvée reçoit la
  demande, sauf un compte refusé, désactivé ou de l'équipe,
  qui ne reçoit rien. La réponse et son délai sont les mêmes dans tous les
  cas ; 5 demandes par heure et par adresse IP, 3 demandes en attente par
  e-mail au plus.
- `POST /api/public/password` : jeton d'un lien et nouveau mot de passe ; active
  le compte et prouve l'adresse de destination figée dans le lien. Il confirme
  le changement en attente, rattache les demandes invitées de cette adresse,
  efface les autres liens et sessions, puis ouvre une session. Le
  lien a la forme `/#mot-de-passe=<jeton>` : le jeton reste après le `#`, que
  le navigateur n'envoie jamais au serveur ni dans le `Referer`, et la vitrine
  le retire de l'adresse dès l'ouverture.
- `PATCH /api/requests/{id}/contact` (administrateur) : reprend l'origine
  d'une ancienne demande depuis la correspondance du vendeur, avec version
  attendue, e-mail, nom et confirmation explicite de cette vérification. Il
  ne suffit pas de prouver l'adresse courante d'un profil pour retrouver une
  demande dont le contact d'origine est inconnu.

**Client** (session, rôle `client` actif) :

- `GET`, `PATCH /api/me`, `GET /api/me/export`, `POST /api/me/delete` : voir,
  corriger, exporter ou supprimer son compte. `PATCH` change le nom et place
  la nouvelle adresse en attente : l'adresse de connexion reste la même
  jusqu'à la preuve transmise par le vendeur.
- `GET`, `POST /api/me/requests` et `POST /api/me/requests/{id}/cancel` : les
  demandes.
- `POST /api/login` (commun) : un compte `pending` reçoit « compte en attente
  de validation », seulement après un mot de passe juste et sans session ; un
  compte `refused` est traité comme inconnu ; une session cesse dès que le
  compte n'est plus actif.

**Équipe** :

- `GET /api/clients`, `PATCH /api/clients/{id}` : valider, refuser, désactiver.
- `POST /api/clients/{id}/password-link` (administrateur) : un lien à usage
  unique, valable 7 jours, qui remplace les précédents ; seule l'empreinte
  SHA-256 du jeton est gardée (`password_links`). Refusé pour un compte refusé
  ou désactivé.
- `GET`, `PUT`, `DELETE /api/copies/{id}/listing`, `GET`, `POST /api/listings`,
  `POST /api/listings/{id}/unpublish` : publier, changer le prix, retirer. Le
  rôle gestion publie ; la consultation voit seulement.
- `GET`, `PUT /api/settings/payment` (administrateur) : les moyens de
  paiement ; un IBAN sans titulaire ou à la clé fausse est refusé.
- `GET`, `PUT /api/settings/floor-margin` (administrateur) : la marge du
  plancher anti-bradage et ses derniers changements ; une clé d'agent est
  refusée.
- `GET /api/feedback`, `POST /api/feedback/{id}/read`,
  `DELETE /api/feedback/{id}` : lire les avis des visiteurs (toute l'équipe),
  les marquer comme lus ou les supprimer (rôle gestion).
- `GET /api/requests`, `POST /api/requests/{id}/accept` (les cartes retenues),
  `POST /api/requests/{id}/refuse` (avec un motif). L'acceptation est une
  transaction unique : elle crée le lot, le réserve, valide un client en
  attente et marque `unavailable` les cartes déjà prises ; si un exemplaire est réservé entre-temps, le brouillon
  est annulé. La contrainte `single_reservation` arbitre deux acceptations
  concurrentes.

## Les garde-fous

- **Séparation des rôles.** Les routes de gestion exigent un compte de
  l'équipe (`staff` : admin, editor ou reader) ; les routes `/api/me/*`, un
  client. Un test (`tests/test_storefront_access.py`) parcourt toutes les
  routes et vérifie qu'un client reçoit 403 partout ailleurs que dans
  `/api/public/*` et `/api/me/*` ; la liste des routes ouvertes hors `staff` y
  est fixée. Les clients n'apparaissent pas dans `/api/users`.
- **Sessions.** Cookies `HttpOnly`, `SameSite=Strict` et `Secure` derrière
  HTTPS ; toute requête qui modifie vérifie l'en-tête `Origin`.
- **Débit.** Lectures publiques, inscriptions, connexions, demandes et avis
  sont limités.
- **Avis.** Cinq par heure et par adresse, 1 000 gardés au plus. Le texte ne
  sort pas de l'écran des avis : la file « À toi », le brief et le chat n'en
  reçoivent que le nombre ([fiche 0060](decisions/0060-avis-prives-sans-identite.md)).
- **Demandes.** Dix demandes en attente au plus par client ; une demande sans
  réponse expire au bout de 7 jours, constaté à la lecture.
- **Données des clients.** Durées de conservation appliquées chaque nuit par
  `purge`, droits exercés dans **Mon compte**, effacement d'un client par
  `forget` ou de demandes closes par `forget-requests` : voir
  [Données personnelles](RGPD.md).
- **Preuve d'adresse.** L'activation d'un compte ne donne pas accès aux
  demandes invitées de son adresse. Le lien du vendeur reste nécessaire.
  La migration marque le contact d'origine des anciennes demandes inconnu,
  même si l'historique d'un lot contient un nom et un e-mail : ils servent à
  l'effacement. Le vendeur doit retrouver le destinataire dans sa messagerie
  et le confirmer sur la demande avant tout rattachement. Une preuve
  d'adresse ne contourne pas cette étape. Supprimer son compte détache ces
  demandes sans les détruire.
  Le vendeur les traite séparément, par leur identité invitée
  ([fiche 0040](decisions/0040-preuve-adresse-client.md)).
- **Indexation.** `X-Robots-Tag: noindex, nofollow` sur la gestion et l'API,
  sauf les photos publiques ; `noindex` sur une fiche absente. Avec
  `POKEPRICE_INDEXING=off`, `noindex` sur toute la vitrine et les photos
  ([Partage et indexation](#partage-et-indexation)).

## Frais de port et conditions de vente

Le panier de réservation calcule le devis d'expédition en temps réel selon le mode
choisi :
- **Remise en main propre.** Gratuite (0 €), sélectionnée au panier par l'option
  dédiée.
- **Expédition postale.** Calculée à partir du nombre total de cartes (environ 2 g
  par carte) et du conditionnement rigide protecteur (10 g par défaut, réglable
  par `POKEPRICE_PACKING_GRAMS`).
- **Lettre suivie et recommandé.** En dessous du seuil de confort (50,00 € de
  cartes par défaut, réglable en euros par `POKEPRICE_REGISTERED_THRESHOLD_EUR`),
  l'envoi se fait en lettre suivie. Dès que le sous-total atteint ce seuil,
  l'envoi bascule automatiquement en recommandé R2 avec remise contre signature
  pour sécuriser l'acheminement et l'indemnisation.
- **Réponse à l'acheteur.** Dans l'espace de gestion (`/gestion`), chaque demande
  réservée propose un bouton de copie en un clic d'un message prérempli à
  destination de l'acheteur (liste des cartes avec montants, affranchissement,
  total, coordonnées de paiement et rappel du délai de garde de 7 jours).
- **Conditions de vente.** Les pages `/conditions` et `/en/conditions` détaillent
  la grille tarifaire postale, tirée des mêmes tarifs que le panier, les
  modalités de paiement, le délai de réponse (48 h quand les alertes au vendeur
  sont actives, 120 h sinon, réglable par `POKEPRICE_RESPONSE_DELAY_HOURS`) et
  les règles relatives aux retours.

## Les alertes au vendeur

Chaque demande de réservation prévient le vendeur par une notification Web Push
sur les téléphones où la gestion est installée
([fiche 0033](decisions/0033-notifications-web-push.md)). Deux autres canaux,
ntfy et le courriel (SMTP), restent dans le code et s'allument avec leurs
variables ; le serveur ne les configure pas. Les variables sont décrites dans
[Où vivent les secrets](DEPLOYMENT.md#où-vivent-les-secrets).

- **Contenu.** Le nombre de cartes, le total et le lien vers la demande dans
  `/gestion` : jamais le nom, l'adresse, le message ni aucune donnée du client.
- **File d'attente.** L'alerte est écrite dans la table `notifications` dans la
  transaction qui crée la demande, puis envoyée par un fil d'arrière-plan : la
  réponse HTTP n'attend jamais l'envoi et un redémarrage ne perd rien.
- **Réessais.** Un échec est retenté après 1 min, 5 min, 30 min, 2 h puis 6 h,
  avant abandon. Le journal ne garde ni adresse ni contenu.
- **Rappels.** Tant que la demande attend une réponse, un rappel part à J+2 et
  un autre à J+5 ; aucun ne part une fois la demande acceptée, refusée,
  annulée ou expirée.
- **Désactivation.** Sans variable, un canal est éteint et rien n'est mis en
  file ; la vitrine fonctionne comme avant.
- **Risque de `POKEPRICE_SMTP_SECURITY=none`.** Le courriel et le mot de passe
  SMTP circulent en clair : seulement vers un relais sur la même machine ou un
  réseau privé de confiance.

## Les prochaines étapes

- D'autres langues que l'anglais ([feuille de route](ROADMAP.md#prévu)).
- Un essai de bout en bout automatisé sur une copie de la base (jalon M5).
- Un service d'envoi d'e-mails, puis des intégrations autorisées aux
  plateformes de vente.

**Critère de réception**, tenu : un visiteur voit les cartes publiées sans
compte et envoie une demande avec son seul e-mail ; son acceptation crée
un lot réservé ; deux acceptations concurrentes ne réservent jamais deux fois le
même exemplaire ; aucune réponse publique ou client ne contient de champ privé.

## Confort, chargement et reprise

La grille propose deux colonnes sur téléphone, trois sur tablette et quatre
sur grand écran. Les noms longs gardent le prix dans sa propre zone. La fiche
rapproche photo et informations sur grand écran ; le mode agrandi reste disponible.
À propos reprend les couleurs et la marque de la vitrine, avec des liens directs
vers le catalogue et le contact.

Le menu Compte se ferme à Échap et au clic extérieur. Les formulaires se focalisent
sur leur premier champ ; leur fermeture revient au bouton Compte. Une soumission
en cours est annoncée et les activations répétées sont ignorées jusqu'à la réponse.
La sélection vide et la demande envoyée proposent un retour aux cartes.

La zone des résultats réserve de la place avant leur chargement et se réduit
lorsqu'aucune carte ne correspond. Une photo en échec présente un repli explicite ;
la fiche permet de réessayer. Chaque essai renouvelle les adresses des variantes
pour relancer aussi les images en échec conservées en mémoire par WebKit, tout en
gardant le choix adapté à l'écran. Sans JavaScript, un message mène au contact.

Les fichiers statiques publics se conservent avec revalidation obligatoire : une
empreinte ETag inchangée produit une réponse 304 sans corps. Le favicon se conserve
un jour sans requête réseau, puis se revalide par ETag ; ouvrir ou fermer une fiche
réutilise ainsi l'icône en cache. HTML, API, comptes et
photos restent en `no-store`. Une publication retirée cesse donc de servir ses
photos à toute nouvelle requête. Les photos et les appels de catalogue disposent
chacun d'un budget de lectures publiques ; une réponse 429 indique le délai de
reprise par `Retry-After`.
