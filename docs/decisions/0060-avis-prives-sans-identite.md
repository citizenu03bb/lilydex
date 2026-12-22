# 0060 — Les avis des visiteurs sont privés et sans identité

> **Statut :** en vigueur · **Date :** 2026-12-22

**Contexte.** La vitrine ne laisse aux visiteurs qu'une adresse de contact pour
dire ce qui les gêne sur le site. L'équipe veut recueillir des avis, surtout
sur l'ergonomie.

**Options.**
1. **Des commentaires publics** sous les cartes ou sur une page : visibles de
   tous, mais à modérer avant publication, exposés au spam, et peu utiles pour
   corriger l'ergonomie.
2. **Un service de formulaires externe** : rien à écrire, mais un
   sous-traitant de plus et des données qui sortent du serveur.
3. **Un formulaire maison, lu par l'équipe seule**, sans nom ni e-mail.

**Décision.** Option 3.
- Le visiteur choisit un sujet et écrit un message. La base garde le sujet, le
  message, la langue de la page et la date : ni adresse IP, ni navigateur, ni
  compte, même pour un client connecté.
- L'équipe lit les avis dans **Lots et ventes** ; un compte qui peut modifier
  les marque comme lus ou les supprime.
- La file « À toi », le brief et le chat de gestion ne reçoivent qu'un nombre.
  Le texte vient d'un inconnu : il pourrait contenir des consignes destinées à
  un agent.
- Cinq avis par heure et par adresse, 2 000 caractères par avis, 1 000 avis
  gardés au plus. La purge nocturne efface un avis au bout de 6 mois.

**Conséquences.**
- L'équipe ne peut pas répondre à un avis ; le formulaire le dit et renvoie
  au contact pour une question sur une carte.
- Un visiteur peut écrire quand même une donnée personnelle dans son message.
  L'équipe supprime alors l'avis.
- Une suppression à la main n'entre pas dans le journal d'effacement : une
  restauration peut faire revenir l'avis. La purge l'efface à son échéance.
- Les avis ne figurent pas dans l'export JSON de la collection.
