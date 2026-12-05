# 0056 — L'état ne se confirme que sur photos hors pochette, aux extrêmes seulement

> **Statut :** en vigueur, précise la décision [0055](0055-etat-note-par-une-personne.md) (la facette `condition` reste fermée tant qu'une mesure à l'aveugle hors pochette ne passe pas la porte [0051](0051-porte-sur-les-erreurs-graves.md)) · **Date :** 2026-12-05

**Contexte.** La décision 0055 a retiré la confirmation d'état à l'agent parce
que les photos de pages de classeur sous pochette masquent l'usure des coins,
des tranches et de la surface. Une relecture comparative des deux échantillons
à l'aveugle montre pourtant une séparation nette entre photos en pochette et
prises de près hors pochette, ainsi qu'entre les extrêmes du barème et le
milieu :

- **En pochette** (second échantillon, 38 cartes, protocole v3) : même `NM`
  échoue (`3/18` erreurs graves contre la main, `6/18` contre le plafond
  Cardmarket) et un décalage conservateur d'un cran échoue aussi (`2/38`, borne
  haute `17,7 %`). Seules les cartes très usées (`PL`/`PO`) restent sans
  erreur grave (`0/5`).
- **Hors pochette** (premier échantillon, 57 prises de près v2) :
  - `NM` : `1/29` erreur grave (`27 NM`, `1 EX`, `1 GD`) ;
  - `PL`/`PO` : `0/11` erreur grave (`0/16` en cumulant les deux échantillons) ;
  - **Extrêmes (`NM`, `PL`, `PO`)** : `70 %` des cartes (`40/57`), `1/40` erreur
    grave ;
  - **Milieu (`EX`, `GD`)** : `30 %` des cartes (`17/57`), mais `6/7` des
    erreurs graves (`86 %`).
- Un essai zéro-shot sur ces mêmes 59 prises de près avec deux modèles publics
  de notation Pokémon (`Poke-Grader-Grade-Regressor` EfficientNet-B4 et
  `Poke-Grader-Defect-Classifier` Swin-Tiny) s'est effondré par dérive de
  domaine (scans PSA en boîtier vs photos au téléphone) : Spearman
  $\rho = -0{,}033$ ($p = 0{,}80$) et $\rho = +0{,}192$ ($p = 0{,}15$), contre
  $\rho = +0{,}894$ pour Gemini v2.

Jusqu'ici, `agent_review.py` ne distinguait pas une photo découpée d'une page
de classeur d'une photo prise hors pochette.

**Options.**
1. **Tout garder à la main sans distinction** : sûr, mais impose de noter à la
   main des cartes déjà photographiées hors pochette dont l'état extrême est
   évident.
2. **Trier l'état par provenance hors pochette, aux extrêmes seulement** :
   laisser les photos en pochette strictement sous la décision 0055, et ne
   permettre la confirmation d'état (sous `10 €`, facette `condition` ouverte
   après mesure à l'aveugle) que sur photos hors pochette vérifiées par
   empreinte de fichier, aux extrêmes (`NM` recto + verso hors pochette,
   `PL`/`PO` recto hors pochette), le milieu (`EX`, `GD`, `LP`) et les cartes
   `≥ 10 €` restant à une personne.
3. **Entraîner tout de suite un classifieur vision local (DINOv2/ConvNeXt)** :
   prématuré sans 300–500 paires recto/verso hors pochette notées à la main.

**Décision.** Option 2.
- **Provenance liée au fichier courant (`out_of_sleeve_faces`)** : une face
  (`front` ou `back`) n'est considérée hors pochette que si le nom de fichier
  courant sur l'exemplaire correspond à un événement `closeup-shot` (vues
  `front`, `corner` ou `back` — jamais `holo`, prise au reflet) ou à un
  événement `out-of-sleeve-photo` posé lors d'un envoi direct
  (`PUT /api/copies/{id}/photo?out_of_sleeve=true`). Si une découpe de page de
  classeur remplace ensuite la photo, l'empreinte ne correspond plus et le
  statut hors pochette est automatiquement révoqué.
- **Règle de triage dans `auto_condition_decision`** :
  - **En pochette** (`front` absent de `out_of_sleeve`) : action `keep`, aucune
    confirmation, aucune demande de coins.
  - **Carte de valeur (`≥ 10 €`)** : action `keep`, toujours notée par une
    personne.
  - **Hors pochette sous `10 €`** :
    - `PL` ou `PO` : confirmable dès le recto hors pochette (`adequate`, sans
      doute sur le pli) ;
    - `NM` : confirmable uniquement si **le recto et le verso** sont tous deux
      hors pochette et exploitables (`back_usable`) ; sinon `keep` ;
    - `EX`, `GD`, `LP` (y compris un `NM` plafonné à `LP` par un pli) : action
      `keep`, laissé à une personne.
- **Garde-fou inchangé** : la facette `condition` de `agent_review_apply` reste
  fermée en production jusqu'à ce qu'un nouvel échantillon à l'aveugle hors
  pochette recto + verso passe la porte de la décision 0051.

**Conséquences.**
- Les photos de pages en pochette gardent exactement le comportement de la
  décision 0055.
- Sur les cartes photographiées hors pochette, le triage coupe ~70 % de la
  charge manuelle tout en éliminant la zone où se concentrent 86 % des erreurs
  graves (`EX`/`GD`), et chaque carte hors pochette notée à la main constitue
  un futur jeu d'entraînement propre (recto + verso + note Cardmarket) si un
  classifieur local multi-recadrages est entraîné plus tard.

**Preuve.** `tests/test_agent_review.py`, `tests/test_closeups.py`.
