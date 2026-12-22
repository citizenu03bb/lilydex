# Le verso et l'aide à l'état

> **Pour qui :** toute personne qui photographie le verso de ses cartes ou demande une proposition d'état.
> **Vous y trouverez :** le parcours, ce que le modèle reçoit et rend, les garde-fous, la conservation des données et ce qui est vérifié.
> **Statut :** en vigueur. Le mode d'emploi pas à pas est dans le [guide de l'application](APP.md#le-verso-et-létat).

L'état d'une carte (de MT à PO, sur l'échelle de Cardmarket) se décide carte en
main. L'application aide en deux temps : elle garde une photo du verso avec celle du
recto, puis propose un état à partir de ces photos. Une personne retient
l'état, ou l'agent de revue le confirme quand les preuves concordent ; sinon,
l'agent demande une autre prise de vue.

## Le parcours

La fiche présente le recto et le verso, chacun avec capture, téléversement,
préparation et agrandissement. Le verso ne crée pas un exemplaire de plus et ne
sert pas à reconnaître l'édition. Après l'enregistrement d'une nouvelle carte,
la fiche propose d'ajouter le verso.

**Évaluer l'état** transmet à Gemini (`gemini-3.8-flash` par défaut, [fiche 0054](decisions/0054-modele-gemini-unique.md)) les photos entières
normalisées, avant les corrections locales. L'action annonce cet envoi.
Téléverser une photo n'envoie rien : l'évaluation ne part que si vous la
demandez. Une photo ancienne dont la version avant correction n'est pas
disponible reste utilisable, avec cette limite signalée.

## Ce que rend le modèle

Un état proposé, les défauts de chaque face, une justification, la qualité des
photos et les limites de l'examen. La proposition peut être **indéterminable**.
Un verso absent, le flou, les reflets et les contours coupés doivent être
signalés. Aucune note PSA ou BGS, aucune confiance chiffrée et aucune
estimation de prix ne sont demandées.

## Les garde-fous

- Le serveur applique ses propres règles, sans les déléguer au prompt : une
  proposition NM exige un recto exploitable et original, des photos de
  qualité suffisante et, s'il y a un verso, sa version originale ; sinon elle
  est retirée. Un verso absent ne la retire pas : « Verso non vu » est inscrit
  dans les limites ([décision 0049](decisions/0049-etat-sans-manipulation.md)).
- La qualité des photos ne juge que les faces fournies (protocole
  `card-condition-v3`) ; une évaluation faite sous un protocole plus ancien est
  relue par l'agent.
- La note suit le barème écrit de Cardmarket : NM, très peu de points blancs
  minuscules et aucune rayure ; EX, quelques points blancs et des rayures
  fines, aucun pli visible au premier coup d'œil ; GD, usure forte et
  rayures, aucune pliure ; LP, pliure admise. Le défaut le plus pénalisant
  décide, et le doute donne la note inférieure. La lecture dit aussi si elle
  voit un pli ([décision 0052](decisions/0052-pli-en-main-et-bareme-cardmarket.md)).
- La proposition et sa provenance sont immuables : modèle, version du
  protocole, photos réellement envoyées, réponse brute, auteur et date.
- Elle n'écrase jamais l'état courant, même non confirmé. Vous choisissez
  l'état final, confirmez avoir examiné la carte et inscrivez un motif ; cette
  validation est enregistrée à part.
- Une proposition fondée sur des photos remplacées devient obsolète et ne peut
  plus être validée. Les modifications concurrentes de la fiche sont refusées
  par son numéro de version.
- Le modèle reçoit l'original, pas la photo retouchée.

## L'agent de revue

L'agent de revue (`agent:revue`, module `agent_review.py`) confirme
l'identité d'une carte importée et la variante **par le même chemin
d'écriture qu'une personne** : la
fiche change de version, l'événement de validation garde les lectures, et
porte en plus `decided_by: agent`, le score et l'identifiant du passage.

Il confirme la variante si :

- la lecture de finition est « proposée », sur une photo de qualité
  suffisante, sans désaccord de finition, de tampon ou de langue ;
- le contrôle d'édition par l'image désigne l'édition de la fiche, avec au
  moins la marge de 0,05 de la [décision 0006](decisions/0006-dinov2-marge.md) ;
- au seuil de valeur (10 € par défaut) ou sans valeur prudente connue, le
  verso est aussi exploitable ([décision 0008](decisions/0008-reverses-examen-physique.md)).

Il ne juge pas l'état : une personne le note
([décision 0055](decisions/0055-etat-note-par-une-personne.md)). Il ne le
confirme pas et ne demande aucune photo pour lui ; il lit encore l'état, parce
que cette lecture dit si le verso est exploitable. L'interrupteur `condition`
de `agent_review_apply`, fermé, le garde ainsi ; ouvert après une nouvelle
mesure à l'aveugle, l'agent confirmerait l'état si l'évaluation est
exploitable sur le recto et de qualité suffisante, avec la même règle de
verso au seuil.

Chaque facette établie est écrite, sauf si une photo demandée dans le même
passage l'effacerait : une photo du recto efface la variante et l'état, une
photo du verso efface l'état. Sur une carte importée, l'identité confirmée est
toujours écrite. Si elle ne se confirme pas, rien n'est écrit
([décision 0050](decisions/0050-confirmer-par-facette.md)).

Aucune carte ne sort du classeur pour l'agent
([décision 0049](decisions/0049-etat-sans-manipulation.md)). Au-dessus du
seuil, sans verso exploitable, l'agent ne demande pas le verso : la variante
reste provisoire jusqu'à la photo du verso prise pour l'annonce, et le passage
suivant tranche.

Une **prise au reflet** (la carte inclinée sous une lampe, hors pochette)
tranche la question des reverses quand elle est de qualité suffisante : une
bande arc-en-ciel sur le corps de la carte propose la reverse, un corps
nettement mat propose la Standard, même au-dessus du seuil. La fiche d'une
carte dont la finition demande un examen offre le bouton **Photo au reflet** ;
la photo qui répond à une demande « reflet holo » de l'agent compte aussi comme
prise au reflet. Une photo ordinaire ne prouve toujours pas la Standard
([décision 0047](decisions/0047-import-de-classeur-sur-le-serveur.md)).
Elle ne prouve pas non plus une holo quand le catalogue n'exclut pas une
version mate de l'édition (il en connaît une, ou ne dit rien) : un dégradé
imprimé peut imiter le holo. L'agent demande alors une prise au reflet, où
l'illustration qui brille propose la holo si le catalogue désigne l'impression
([décision 0053](decisions/0053-holo-de-face-seulement-sans-version-mate.md)).

Pour une carte créée par l'import d'un classeur et encore « à vérifier », il
confirme aussi l'identité, en premier, avec la variante, ou rien
([décision 0047](decisions/0047-import-de-classeur-sur-le-serveur.md)) :
le catalogue a trouvé cette seule édition, au nom exact et à la référence
complète ; le contrôle d'édition par l'image la désigne avec la marge ; la
langue lue est celle de l'édition ; la carte est sous le seuil de valeur.
Le réglage `agent_review_apply` a un interrupteur par facette (`identity`,
`variant`, `condition`), tous fermés sans réglage ; `on` sans facette ouvre
l'identité et la variante, jamais l'état. Une facette fermée n'est écrite par
aucun appelant (processus d'import, série, photo qui répond à une demande ou
`agent-review --apply`) : le rapport dit seulement qu'il la confirmerait.

Sinon, il inscrit une **demande de photo** dans le journal (`photo-request`) :
la carte, la vue (recto net, verso, reflet holo ; coins de près seulement si
l'état est ouvert à l'agent) et une raison
en une phrase. Une seule vue par face, la plus précise. La gestion les liste
sous « Photos à reprendre », dans l'ordre du classeur. Le bouton ouvre
l'appareil photo du téléphone ; la nouvelle photo ferme la demande et le
serveur relance seul les lectures et la décision pour cette carte. Tant que
`agent_review_apply` n'ouvre aucune facette, la photo est lue et rien n'est écrit
([décision 0051](decisions/0051-porte-sur-les-erreurs-graves.md)). Une vue déjà
reprise sans succès n'est pas redemandée : la carte reste en l'état, avec son
état enregistré. Le rapport la range dans `kept`, avec ce que les photos ne
tranchent pas, et personne ne l'examine en main.
Un désaccord avec la fiche n'appelle pas de photo : la carte reste « À examiner ».

### Les prises de près en série

**Collection → Prises de près** (administrateur) enchaîne les photos que
l'agent demande, carte après carte dans l'ordre du classeur, pour un import,
un album, la sélection en cours ou une liste d'exemplaires portée par un lien
(`/gestion?prises=<id>,<id>,…`, 500 au plus) ; l'import d'un classeur offre le
même bouton pour ses cartes
([décision 0048](decisions/0048-serie-de-prises-de-pres.md)). La liste est le
verdict de l'agent en simulation sur ces cartes, calculé à l'ouverture : elle
existe donc aussi quand `agent_review_apply` n'ouvre aucune facette et que
l'agent n'inscrit aucune demande.

À chaque carte, la série demande aussi : « Pli, cassure ou marque enfoncée ? »
(non, pli, enfoncement ou doute). La réponse reste au journal de la carte
pour la personne qui note l'état. Si l'état est ouvert à l'agent, un pli ou un
enfoncement plafonne à LP l'état qu'il confirme ; une carte qu'il ne confirme pas (photo à
reprendre, carte de valeur, recto insuffisant) garde son état enregistré. Un
doute le laisse tel qu'enregistré. La réponse ne relance aucune lecture :
l'agent décide de nouveau sur les lectures qu'il a. Sans réponse en
main, un pli vu par la lecture plafonne aussi la note ; une réponse en main
l'emporte ([décision 0052](decisions/0052-pli-en-main-et-bareme-cardmarket.md)).

Une carte en pochette n'appelle aucune demande de photo pour l'état : seule
une photo hors pochette le confirme, et seulement aux extrêmes
([décision 0056](decisions/0056-etat-hors-pochette.md)). Pour la sortir de la
pochette, la série a un second mode, l'**état hors pochette** : sur chaque
carte choisie, il demande le recto et le verso hors pochette qui manquent et
la question du pli, quoi que demande l'agent ; une carte dont les deux faces
sont déjà prises garde une étape pour la seule question. Il s'ouvre sur la
sélection en cours ou sur le préréglage **Plis à noter** : les cartes sans
réponse sur le pli dont l'état est confirmé LP, PL ou PO, ou dont le prix
atteint 10 €, dans l'ordre du classeur ; une carte commencée y reste jusqu'à
la réponse sur le pli. Une nouvelle photo retire d'ordinaire la confirmation
de l'état ; dans une série d'état, le recto ou le verso garde celle qu'une
personne a posée, puisque la carte en main est celle qu'elle a notée. Un pli
ou un enfoncement signalé sur un état confirmé meilleur que LP retire la
confirmation : la note revient à une personne.

Chaque étape montre la page, la pochette sur la grille de l'import, la
vignette actuelle et la vue à prendre : reflet (la carte inclinée sous une
lampe rasante), coins de près (le recto hors pochette, les quatre coins nets),
recto net, puis verso. Un geste ouvre l'appareil photo ; la carte suivante
s'affiche aussitôt, et l'envoi part en fond. La photo remplace la face visée
par le chemin de la fiche ; un reflet est enregistré comme tel. Après la
réponse, le serveur relit la carte (finition, édition par l'image, état) et
l'agent décide sur elle seule : il écrit les facettes que `agent_review_apply`
ouvre, et son verdict reste dans le journal de la carte (`closeup-review`). Si
cette relecture n'a pas rendu de verdict au bout de dix minutes (un
redémarrage du service l'a interrompue), l'ouverture suivante de la série la
relance. Deux photos de la même carte prises coup sur coup lancent leurs
relectures l'une après l'autre. Une vue déjà prise dans une série n'est pas
redemandée : la carte passe dans « Restent en l'état ». En fin de série, l'écran donne la médiane du temps par
carte et les verdicts de l'agent.

En lot : `pokeprice-manage --data <base> agent-review` simule, `--apply`
écrit les facettes que le réglage ouvre et les demandes de photo, `--read`
lance les lectures manquantes. `agent-review-apply on|off --facet <facette>`
ouvre ou ferme une facette, avec sa raison. Le rapport compte les cartes
confirmées, les demandes de photo, les cartes laissées de côté et les
décisions humaines évitées. `agent-review-runs` liste les passages ;
`agent-review-undo <passage> --actor <compte>` les annule, sauf les fiches
modifiées depuis, signalées.

## Noter l'état en main

La méthode reprend celle d'un service de gradation professionnel : chaque
face est examinée sur quatre points, puis l'état suit le barème de Cardmarket.
Le guide [`pokeprice-etat`](../skills/pokeprice-etat/SKILL.md) conduit cette
séance carte par carte.

1. **Sortez la carte de sa pochette.** La pochette cache l'usure : les erreurs
   graves mesurées par la [décision 0055](decisions/0055-etat-note-par-une-personne.md)
   étaient toutes trop optimistes.
2. **Vérifiez qu'elle est authentique** : regardez sa tranche sous une loupe.
   Une carte authentique montre les couches de son carton ; si elles
   manquent, la carte reste hors vente jusqu'à un examen.
3. **Examinez le recto puis le verso**, sous une lampe rasante et à la loupe,
   sur les quatre points :

   | Point | Défauts à chercher |
   |---|---|
   | Surface | rayures, marques, traces de pression, pli ou cassure |
   | Bords | points blancs, effilochage, bords écrasés |
   | Coins | points blancs, coins arrondis ou effilochés |
   | Centrage | écart des marges, de gauche à droite et de haut en bas |

4. **Retenez l'état du barème** : le défaut le plus pénalisant décide, sur
   l'une ou l'autre face, et le doute donne la note inférieure. Une gradation
   pèse le recto pour 75 % et le verso pour 25 % ; l'état de Cardmarket, lui,
   suit le pire défaut, verso compris.
5. **Notez le centrage à part.** Le barème de Cardmarket ne le nomme pas ; il
   compte en revanche pour une gradation : au-delà de 60/40, une carte ne
   reçoit plus 9.

## Les données

Chaque exemplaire peut référencer, en plus de sa photo du recto, le recto avant
correction, le verso préparé et le verso avant correction ; les évaluations
ont leur propre table. Les photos restent privées et nommées par leur
empreinte. Les originaux historiques ne sont retrouvés que si leur preuve de
préparation correspond à la photo courante.

Les sauvegardes emportent toutes les versions des photos et les évaluations ;
la restauration vérifie aussi les photos du verso et les pièces de
l'évaluation. L'export JSON garde toute la provenance ; l'export HTML autonome
inclut le verso. Une proposition n'est jamais exportée comme un état confirmé.

## Ce qui est vérifié

Les tests portent, sur des collections temporaires, sur la migration, la
séparation du recto et du verso, l'envoi des originaux, les droits de lecture
et d'écriture, les erreurs du fournisseur, les réponses incohérentes,
l'évaluation sans modification de la fiche, la confirmation humaine, les photos
remplacées, la concurrence, la sauvegarde, la restauration et l'export hors
connexion.

Le parcours a été confirmé à l'usage sur Android, et le format de réponse
validé sur deux mires synthétiques, que le modèle a bien reconnues sans carte.
**La fiabilité des états proposés sur de vraies cartes n'est pas mesurée** :
présentez l'évaluation comme une aide. Sa calibration sur les ventes réelles
est prévue après le MVP ([feuille de route](ROADMAP.md#prévu)).
