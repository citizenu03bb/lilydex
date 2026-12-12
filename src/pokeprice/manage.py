"""Local management commands, separate from OCR and its service credentials."""

import argparse
import json
from pathlib import Path
import sys

from .extras import MissingExtra
from .inventory import Store


def main():
    parser = argparse.ArgumentParser(
        description="Gestion privée de la collection Pokémon"
    )
    parser.add_argument(
        "--data", default="data/inventory", help="Dossier persistant de base et photos"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    media_cache = actions.add_parser(
        "public-media-cache", help="Mesurer et nettoyer les seuls dérivés publics obsolètes"
    )
    media_cache.add_argument("--apply", action="store_true", help="Appliquer le plan borné ; simulation par défaut")
    media_cache.add_argument("--min-age-days", type=int, default=30, help="Ancienneté minimale, au moins 30 jours")
    media_cache.add_argument("--max-files", type=int, default=200, help="Nombre maximal supprimé par passage")
    media_cache.add_argument("--max-bytes", type=int, default=67108864, help="Octets maximaux supprimés par passage")
    importer = actions.add_parser(
        "import", help="Import conservateur, sans écraser les modifications"
    )
    importer.add_argument("manifest")
    actions.add_parser("status", help="Comptes et rapprochement de la collection")
    actions.add_parser(
        "reference-audit",
        help="Audit local du référentiel et des références héritées ; aucune migration ou correction",
    )
    recheck = actions.add_parser(
        "reference-recheck",
        help="Suspensions de cotations liées devenues incompatibles (après mise à jour des règles)",
    )
    recheck.add_argument(
        "--apply", action="store_true", help="Inscrire les suspensions au journal"
    )
    recheck.add_argument("--reason", default="Mise à jour du référentiel")
    archive = actions.add_parser(
        "reference-archive",
        help="Archiver une pièce justificative (PDF, HTML, JSON) par empreinte SHA-256",
    )
    archive.add_argument("document")
    user = actions.add_parser(
        "user", help="Créer un accès avec saisie confidentielle du mot de passe"
    )
    user.add_argument("username")
    user.add_argument("--role", choices=["admin", "editor", "reader"], default="reader")
    agents = actions.add_parser("agent-create", help="Déléguer un album à un agent")
    agents.add_argument("name")
    agents.add_argument("--owner", required=True, help="Compte de gestion délégant")
    agents.add_argument("--album", required=True)
    agents.add_argument(
        "--client", required=True, help="Client et destinataire des données/photos"
    )
    agents.add_argument("--days", type=int, default=7)
    agents.add_argument("--photos", action="store_true")
    agents.add_argument("--drafts", action="store_true")
    agents.add_argument(
        "--corrections",
        action="store_true",
        help="Appliquer seulement des corrections préautorisées",
    )
    agents.add_argument(
        "--assistant",
        action="store_true",
        help="Outils en lecture de l’assistant de gestion, sur toute la collection",
    )
    agents.add_argument(
        "--lots-read",
        action="store_true",
        help="Outil des lots : lire le stock, l’état et les plans (administrateur seulement)",
    )
    agents.add_argument(
        "--lots-compose",
        action="store_true",
        help="Outil des lots : composer, faire tourner, annuler des brouillons (administrateur seulement)",
    )
    agents.add_argument(
        "--lots-publish",
        action="store_true",
        help="Outil des lots : publier et retirer des lots (administrateur seulement)",
    )
    agents.add_argument(
        "--value-ceiling-eur",
        default="10",
        help="Plafond de valeur par carte ; 20 € au plus pour un accès lots.",
    )
    agents.add_argument(
        "--actor", default="", help="Compte inscrit au journal (system:manage sinon)"
    )
    agents.add_argument(
        "--token-file",
        required=True,
        help="Nouveau fichier privé ; aucun secret sur stdout",
    )
    actions.add_parser("agent-list", help="Lister les délégations sans leurs secrets")
    revoke = actions.add_parser(
        "agent-revoke", help="Révoquer immédiatement un accès agent"
    )
    revoke.add_argument("grant_id")
    revoke.add_argument(
        "--actor", default="", help="Compte inscrit au journal (system:manage sinon)"
    )
    approve = actions.add_parser(
        "agent-approve-corrections",
        help="Autoriser un plan précis de rattachements catalogue",
    )
    approve.add_argument("grant_id")
    approve.add_argument("--request-file", required=True)
    approve.add_argument("--reason", required=True)
    actions.add_parser(
        "agent-schema", help="Contrat OpenAPI agent hors ligne, sans ouvrir de base"
    )
    server = actions.add_parser("serve", help="Interface locale privée")
    server.add_argument("--port", type=int, default=3820)
    server.add_argument(
        "--no-agent-api", action="store_true", help="Désactiver les routes agent"
    )
    server.add_argument(
        "--host",
        default="127.0.0.1",
        help="Adresse d’écoute : 127.0.0.1 ou l’adresse Wi-Fi pour le réseau local",
    )
    server.add_argument(
        "--secure-cookie",
        action="store_true",
        help="Cookie HTTPS derrière un proxy local",
    )
    server.add_argument(
        "--allowed-host", action="append", help="Nom d’hôte autorisé derrière le proxy"
    )
    server.add_argument(
        "--no-auto-checks",
        action="store_true",
        help="Ne pas lire la finition (Gemini) automatiquement après chaque saisie photo",
    )
    saver = actions.add_parser("backup", help="Sauvegarde SQLite cohérente et photos")
    saver.add_argument(
        "output", nargs="?", help="ZIP ; par défaut, archive datée dans data/backups"
    )
    daily = actions.add_parser(
        "backup-daily", help="Sauvegarde quotidienne et restauration de contrôle"
    )
    daily.add_argument("--force", action="store_true")
    actions.add_parser("backup-status", help="État local et copie externe")
    actions.add_parser(
        "backup-key",
        help="Créer (une fois) la clé de chiffrement des copies Drive ; affiche la clé publique",
    )
    drive = actions.add_parser(
        "backup-drive", help="Copie Drive déterministe et restauration de contrôle"
    )
    drive.add_argument("--remote", default="gdrive")
    drive.add_argument("--rclone", default=None)
    for name, summary in (
        ("backup-server-pull", "Rapatrier et vérifier la sauvegarde du serveur"),
        ("backup-server-drive", "Copie Drive de la sauvegarde rapatriée du serveur"),
    ):
        mirrored = actions.add_parser(name, help=summary)
        mirrored.add_argument("--host", required=True, help="utilisateur@serveur")
        mirrored.add_argument(
            "--mirror",
            default="data/oci-backups",
            help="Archives rapatriées ; jamais un dossier de collection",
        )
        mirrored.add_argument("--ssh", default="ssh")
        if name == "backup-server-drive":
            mirrored.add_argument("--remote", default="gdrive")
            mirrored.add_argument("--rclone", default=None)
    actions.add_parser(
        "backup-record-failure", help="Signaler un échec de copie externe"
    )
    uploaded = actions.add_parser(
        "backup-record-upload",
        help="Enregistrer une copie Drive après contrôle de ses métadonnées",
    )
    uploaded.add_argument("archive")
    uploaded.add_argument("file_id")
    uploaded.add_argument("size", type=int)
    uploaded.add_argument(
        "--expected-sha256", help="SHA-256 capturé avant le téléversement"
    )
    restore = actions.add_parser(
        "restore", help="Restaurer dans un nouveau dossier --data"
    )
    restore.add_argument("archive")
    restore.add_argument("--journal", help="Journal d’effacement courant ; par défaut à côté de --data")
    restore.add_argument("--sans-journal", action="store_true",
                         help="Restaurer sans rejeu : risque de réintroduire des données effacées")
    restore.add_argument(
        "--photos",
        help="Réserve de photos d'une archive v2 ; par défaut, photos/ à côté de l'archive",
    )
    prices = actions.add_parser(
        "prices",
        help="Relevé TCGdex des identités confirmées (prix et variantes), un appel par édition",
    )
    prices.add_argument("--album", default="", help="Limiter à un album (identifiant)")
    prices.add_argument(
        "--only-missing",
        action="store_true",
        help="Seulement les cartes jamais relevées",
    )
    prices.add_argument(
        "--unpriced",
        action="store_true",
        help="Seulement les cartes sans prix de référence, relevées ou non",
    )
    prices.add_argument("--limit", type=int, default=None)
    prices.add_argument(
        "--from-guide",
        action="store_true",
        help="Coter d'abord par le guide des prix Cardmarket du jour (produit connu), sans requête TCGdex ; les autres cartes suivent le relevé habituel",
    )
    prices.add_argument(
        "--threshold",
        type=float,
        default=20,
        help="Variation signalée dans le rapport, en pour cent (cartes de 2 € et plus)",
    )
    prices.add_argument(
        "--actor", default="manage", help="Auteur inscrit dans l'historique"
    )
    repair = actions.add_parser(
        "repair-prices",
        help="Auditer les cotations perdues après précision de finition",
    )
    repair.add_argument("--apply", action="store_true", help="Appliquer le plan audité")
    repair.add_argument(
        "--copy-id", action="append", help="Limiter aux exemplaires indiqués"
    )
    pages = actions.add_parser(
        "repair-pages",
        help="Auditer les pages décalées par une couverture comptée comme page 1",
    )
    pages.add_argument("--apply", action="store_true", help="Appliquer le plan audité")
    review = actions.add_parser(
        "agent-review",
        help="L'agent confirme variante et état sur preuves, ou demande une photo ; simulation par défaut",
    )
    review.add_argument("--apply", action="store_true", help="Écrire confirmations et demandes de photo")
    review.add_argument(
        "--read",
        action="store_true",
        help="Lancer les lectures manquantes (Gemini, image) ; avec --apply seulement",
    )
    review.add_argument("--album", help="Limiter à un album (identifiant ou nom)")
    review.add_argument("--limit", type=int, help="Nombre maximal d'exemplaires")
    review.add_argument("--threshold-eur", default="10", help="Seuil de valeur (0008)")
    review_undo = actions.add_parser(
        "agent-review-undo", help="Annuler un passage entier de l'agent de revue"
    )
    review_undo.add_argument("run_id")
    review_undo.add_argument("--actor", required=True, help="Compte qui annule")
    actions.add_parser("agent-review-runs", help="Lister les passages de l'agent de revue")
    floor_audit = actions.add_parser(
        "floor-audit",
        help="Annonces en ligne sous le plancher anti-bradage du jour, sans rien republier",
    )
    floor_audit.add_argument(
        "--record",
        action="store_true",
        help="Inscrire une demande de dérogation ou de relèvement par annonce, en gestion",
    )
    names = actions.add_parser(
        "names",
        help="Noms des éditions en plusieurs langues (TCGdex, une fois par édition)",
    )
    names.add_argument("--languages", default="fr,en,de,it,es,pt")
    forget = actions.add_parser(
        "forget", help="Effacer un client de la vitrine (e-mail ou identifiant)"
    )
    forget.add_argument("client")
    forget.add_argument("--reason", default="Demande de la personne")
    forget_requests = actions.add_parser(
        "forget-requests",
        help="Effacer des demandes closes de la vitrine, le compte du client gardé",
    )
    forget_requests.add_argument("request_ids", nargs="+", metavar="demande",
                                 help="Identifiant d'une demande refusée, expirée, annulée ou au lot annulé")
    forget_requests.add_argument("--reason", default="Demande de l’opérateur")
    actions.add_parser(
        "purge", help="Appliquer les durées de conservation des données clients et du chat"
    )
    actions.add_parser("audience-purge", help="Effacer les empreintes des jours précédents sans attendre une visite")
    brief = actions.add_parser(
        "brief", help="Brief du jour : ce que l'agent a fait, ce qui attend une décision"
    )
    brief.add_argument("--since", help="Depuis cette date (AAAA-MM-JJ) ; 24 heures par défaut")
    brief.add_argument(
        "--notify", action="store_true", help="Envoyer une notification courte (ntfy, e-mail, Web Push)"
    )
    maintenance = actions.add_parser(
        "maintenance-alert",
        help="Alerter une fois par état nouveau : avis de sécurité critique ou service en échec",
    )
    maintenance.add_argument("--report", help="État écrit par le timer root (POKEPRICE_MAINTENANCE_FILE par défaut)")
    maintenance.add_argument("--state", required=True, help="Fichier des alertes déjà envoyées")
    vapid = actions.add_parser(
        "vapid-keys", help="Générer la paire de clés VAPID des notifications Web Push"
    )
    vapid.add_argument("--output", help="Écrire les variables dans ce fichier (0600, jamais écrasé)")
    vapid.add_argument("--subject", default="", help="Contact du serveur : mailto:… ou https://…")
    # Chantier V1.1 « capture des échecs » (decision 0038).
    drafts = actions.add_parser(
        "assistant-drafts",
        help="Brouillons de cas du banc tirés des échanges signalés du chat (lecture seule)",
    )
    drafts.add_argument("--output", help="Écrire dans ce fichier (jamais écrasé) ; sortie standard sinon")
    actions.add_parser(
        "bench-harvest",
        help="Compter les variantes déjà confirmées par une personne, utilisables au banc d'essai (lecture seule)",
    )
    bench = actions.add_parser(
        "bench-sample",
        help="Proposer les cartes à vérifier sur la carte physique pour le banc d'essai, dans l'ordre du classeur (lecture seule)",
    )
    bench.add_argument("--count", type=int, default=60, help="Cartes proposées pour la séance")
    bench.add_argument("--target-total", type=int, default=200, help="Cartes vérifiées visées au total")
    bench.add_argument("--target-stratum", type=int, default=60, help="Cartes vérifiées visées par strate")
    bench.add_argument("--value-cents", type=int, default=1000, help="Seuil de la strate des cartes de valeur")
    bench.add_argument("--album", action="append", default=[], help="Limiter à cet album (nom ou identifiant) ; répétable")
    bench.add_argument("--blind-only", action="store_true", help="Ne compter comme acquises que les vérifications à l'aveugle")
    bench.add_argument("--format", choices=["json", "sheet"], default="json", help="JSON pour les outils, ou feuille de séance à remplir")
    bench.add_argument("--names", action="store_true", help="Feuille avec les noms : l'identité n'est alors plus vérifiée à l'aveugle")
    bench.add_argument("--output", help="Écrire dans ce fichier (jamais écrasé) ; sortie standard sinon")
    # Decision 0047: the binder import, on the server, the app's own service.
    binder = actions.add_parser(
        "binder-import",
        help="Importer un classeur : photos de pages dans l'ordre du classeur, exemplaires « à vérifier »",
    )
    binder.add_argument("photos", nargs="*", help="Photos de pages (ou de cartes avec --grid single)")
    binder.add_argument("--album", help="Nom de l'album (créé s'il n'existe pas)")
    binder.add_argument("--import-id", help="Ajouter les photos à un import existant")
    binder.add_argument("--grid", default="3x3", choices=["3x3", "2x2", "3x4", "4x3", "single"])
    binder.add_argument("--first-page", type=int, default=1, help="Numéro de la première photo")
    binder.add_argument("--budget-eur", type=float, help="Budget Gemini de l'import (3 € par défaut)")
    binder.add_argument("--actor", required=True, help="Compte administrateur qui importe")
    binder.add_argument(
        "--no-run", action="store_true", help="Seulement enregistrer : le processus de fond lit"
    )
    actions.add_parser(
        "binder-worker", help="Processus de fond des imports de classeur (service systemd)"
    )
    binder_status = actions.add_parser("binder-status", help="État d'un import, ou des derniers")
    binder_status.add_argument("import_id", nargs="?")
    binder_continue = actions.add_parser(
        "binder-continue", help="Continuer un import arrêté au budget (ajoute le budget initial)"
    )
    binder_continue.add_argument("import_id")
    binder_continue.add_argument("--actor", required=True)
    review_apply = actions.add_parser(
        "agent-review-apply",
        help="Faire écrire l'agent de revue, facette par facette, ou le remettre en simulation",
    )
    review_apply.add_argument("state", choices=["on", "off"])
    review_apply.add_argument(
        "--facet",
        action="append",
        choices=["identity", "variant", "condition"],
        help="Facette visée, répétable ; sans elle, on vise identité et variante, off toutes",
    )
    review_apply.add_argument("--actor", required=True, help="Compte administrateur")
    review_apply.add_argument("--reason", default="", help="La mesure à l'aveugle qui l'autorise")
    exporter = actions.add_parser("export", help="Export de la collection gérée")
    exporter.add_argument("format", choices=["csv", "json", "html"])
    exporter.add_argument("output")
    args = parser.parse_args()
    if args.action in ("brief", "maintenance-alert") and not any(
        arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]
    ):
        parser.error(f"{args.action} exige --data explicite")
    if args.action == "assistant-drafts":
        if not any(arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]):
            parser.error("assistant-drafts exige --data explicite")
        write_assistant_drafts(args.data, args.output)
        return
    if args.action in ("bench-harvest", "bench-sample"):
        if not any(arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]):
            parser.error(f"{args.action} exige --data explicite")
        try:
            write_bench(args)
        except (ValueError, FileNotFoundError, FileExistsError) as error:
            parser.error(str(error))
        return
    if args.action.startswith("binder-") or args.action == "agent-review-apply":
        if not any(arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]):
            parser.error(f"{args.action} exige --data explicite")
    if args.action == "binder-worker":
        import logging

        from .binder_worker import build, run_worker

        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
        run_worker(build(Store(args.data), holder="worker"))
        return
    if args.action == "vapid-keys":
        try:
            write_vapid_keys(args.output, args.subject)
        except (ValueError, FileExistsError) as error:
            parser.error(str(error))
        return
    if args.action == "audience-purge":
        if not any(arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]):
            parser.error("audience-purge exige --data explicite")
        from .audience import Audience

        result = Audience(args.data).purge()
    elif args.action == "public-media-cache":
        if not any(arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]):
            parser.error("public-media-cache exige --data explicite")
        from .media_cache import prune_public_media

        result = prune_public_media(args.data, apply=args.apply, min_age_days=args.min_age_days,
                                    max_files=args.max_files, max_bytes=args.max_bytes)
    elif args.action == "agent-schema":
        from .agent_api import schema

        result = schema()
    elif args.action == "reference-audit":
        from .reference_service import audit_directory

        result = audit_directory(args.data)
    elif args.action == "reference-archive":
        from .reference_service import archive_document

        result = archive_document(args.data, args.document)
    elif args.action == "backup-key":
        from .drive_backup import create_key

        result = create_key()
    elif args.action == "restore":
        from .inventory_backup import restore_backup

        from .privacy import erasure_log, erasures_guard

        if args.sans_journal:
            if args.journal:
                parser.error("--journal et --sans-journal sont incompatibles")
            result = restore_backup(args.archive, args.data, args.photos)
            result["warning"] = "Restauration sans journal : des données effacées peuvent réapparaître."
        else:
            # Hold the current journal stable until replay and publication.
            with erasures_guard(args.journal or erasure_log(args.data)) as journal:
                result = restore_backup(args.archive, args.data, args.photos, journal=journal)
    elif args.action in ("backup-server-pull", "backup-server-drive"):
        # The live base is on the server: --data is never opened here.
        from .server_backup import Mirror, pull_latest

        mirror = Mirror(args.mirror)
        if args.action == "backup-server-pull":
            result = pull_latest(mirror, args.host, ssh=args.ssh)
        else:
            from .drive_backup import upload_server

            result = upload_server(
                mirror,
                args.host,
                binary=args.rclone,
                remote=args.remote,
                ssh=args.ssh,
            )
    else:
        store = Store(args.data)
        if args.action == "import":
            from .inventory_import import import_collection

            try:
                result = import_collection(store, args.manifest)
            except MissingExtra as error:  # Reports are read with pandas.
                raise SystemExit(str(error)) from error
        elif args.action in (
            "agent-create",
            "agent-list",
            "agent-revoke",
            "agent-approve-corrections",
        ):
            from .agent import AgentService
            from .inventory import cents

            agents = AgentService(store)
            if args.action == "agent-list":
                result = agents.grants()
            elif args.action == "agent-revoke":
                result = agents.revoke(args.grant_id, actor=args.actor)
            elif args.action == "agent-approve-corrections":
                from .agent_corrections import CorrectionService

                source = Path(args.request_file)
                if source.stat().st_size > 65536:
                    raise ValueError("Plan limité à 64 Ko.")
                result = CorrectionService(store).approve(
                    args.grant_id, json.loads(source.read_text()), args.reason
                )
            else:
                import os

                permissions = ["copies:read"]
                if args.photos:
                    permissions.append("photos:read")
                if args.drafts:
                    permissions.append("drafts:create")
                if args.corrections:
                    permissions.append("corrections:apply")
                if args.assistant:
                    permissions.append("assistant:read")
                for flag, permission in (
                    (args.lots_read, "lots:read"),
                    (args.lots_compose, "lots:compose"),
                    (args.lots_publish, "lots:publish"),
                ):
                    if flag:
                        permissions.append(permission)
                path = Path(args.token_file)
                handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                grant = None
                try:
                    with os.fdopen(handle, "w") as stream:
                        grant = agents.issue(
                            args.name,
                            args.owner,
                            args.album,
                            permissions=permissions,
                            days=args.days,
                            client=args.client,
                            value_ceiling_cents=cents(args.value_ceiling_eur),
                            actor=args.actor,
                        )
                        stream.write(grant["token"] + "\n")
                    result = {k: v for k, v in grant.items() if k != "token"}
                    result["token_file"] = str(path.resolve())
                    if any(p.startswith("lots:") for p in grant["permissions"]):
                        print(
                            "Attention : les permissions lots portent sur toute la "
                            "collection, quel que soit l’album nommé par l’accès. "
                            "Plafond appliqué : "
                            f"{grant['value_ceiling_cents'] / 100:.2f} € par carte.",
                            file=sys.stderr,
                        )
                except BaseException:
                    if grant:
                        agents.revoke(grant["id"])
                    path.unlink(missing_ok=True)
                    raise
        elif args.action == "status":
            result = store.summary()
        elif args.action == "floor-audit":
            from .floor_requests import FloorRequests

            # Read only by default; --record only adds requests, never a price.
            result = FloorRequests(store).audit(record_requests=args.record)
        elif args.action == "reference-recheck":
            from .quote_ledger import recheck_all

            result = recheck_all(
                store, "system:reference-recheck", args.reason, apply=args.apply
            )
        elif args.action == "user":
            import getpass

            from .passwords import add_user
            from .schemas import UserCreate

            password = getpass.getpass("Mot de passe (10 caractères minimum) : ")
            if password != getpass.getpass("Confirmation : "):
                raise ValueError("Les mots de passe diffèrent.")
            with store.connect(write=True) as db:
                result = add_user(
                    db,
                    UserCreate(
                        username=args.username, password=password, role=args.role
                    ),
                )
        elif args.action == "serve":
            import uvicorn

            from .webapp import create_app

            uvicorn.run(
                create_app(
                    args.data,
                    secure_cookie=args.secure_cookie,
                    allowed_hosts=args.allowed_host
                    or ["127.0.0.1", "localhost", args.host],
                    auto_checks=not args.no_auto_checks,
                    agent_enabled=not args.no_agent_api,
                ),
                host=args.host,
                port=args.port,
                # Trust X-Forwarded-For from the local reverse proxy only, even
                # if FORWARDED_ALLOW_IPS is set; the app never reads the header.
                proxy_headers=True,
                forwarded_allow_ips="127.0.0.1,::1",
            )
            return
        elif args.action == "backup":
            from datetime import datetime, timezone

            from .inventory_backup import backup

            from .daily_backup import RESERVE

            folder = store.root.parent / "backups"
            # In the backups folder, photos join the reserve; elsewhere the
            # archive stays self-contained.
            target = args.output or folder / (
                "collection-"
                + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                + ".zip"
            )
            result = backup(
                store, target, reserve=None if args.output else folder / RESERVE
            )
        elif args.action in (
            "backup-drive",
            "backup-daily",
            "backup-status",
            "backup-record-upload",
            "backup-record-failure",
        ):
            from .daily_backup import daily, record_external, record_failure, status

            if args.action == "backup-drive":
                from .drive_backup import upload_daily

                result = upload_daily(store, binary=args.rclone, remote=args.remote)
            elif args.action == "backup-daily":
                result = daily(store, force=args.force)
            elif args.action == "backup-status":
                result = status(store)
            elif args.action == "backup-record-failure":
                result = record_failure(store)
            else:
                result = record_external(
                    store,
                    args.archive,
                    args.file_id,
                    args.size,
                    expected_sha256=args.expected_sha256,
                )
        elif args.action in ("forget", "purge"):
            from .privacy import Privacy

            privacy = Privacy(store)
            result = (
                privacy.forget(args.client, args.reason)
                if args.action == "forget"
                else privacy.purge()
            )
            if args.action == "purge":
                # The management chat keeps its conversations 30 days at most (decision 0034).
                from .assistant import Journal

                result["assistant"] = Journal(store.root).purge()
        elif args.action == "forget-requests":
            from .privacy import Privacy

            result = Privacy(store).forget_requests(args.request_ids, args.reason)
        elif args.action == "repair-prices":
            from .price_recovery import apply, candidates

            plan = candidates(store, copy_ids=args.copy_id)
            result = apply(store, plan) if args.apply else {"candidates": plan}
        elif args.action in ("agent-review", "agent-review-undo", "agent-review-runs"):
            from .agent_review import AgentReview
            from .condition_assessment import ConditionService
            from .edition_check import EditionCheckService
            from .inventory import cents
            from .verification import VariantCheckService, check_inputs

            catalogue = None
            if args.action == "agent-review" and args.read and args.apply:
                from .pricing import fetch_catalogue_card
                from .variant_catalogue import VariantCatalogue

                catalogue = VariantCatalogue(store, fetch_catalogue_card)
            review = AgentReview(
                store,
                VariantCheckService(store),
                ConditionService(store),
                EditionCheckService(store),
                lambda copy_id, threshold: check_inputs(store, catalogue, copy_id, threshold),
            )
            if args.action == "agent-review-runs":
                result = review.runs()
            elif args.action == "agent-review-undo":
                result = review.undo(args.run_id, args.actor)
            else:
                result = review.run(
                    apply=args.apply,
                    read=args.read,
                    album=args.album,
                    limit=args.limit,
                    threshold_cents=cents(args.threshold_eur),
                )
                for item in result["confirmed"]:
                    item.pop("undo", None)
                result["counts"] = {
                    key: len(result[key])
                    for key in ("confirmed", "photo_requests", "skipped", "kept")
                }
        elif args.action == "repair-pages":
            from .page_shift import apply, candidates

            plan = candidates(store)
            result = apply(store, plan) if args.apply else {"candidates": plan}
        elif args.action == "prices":
            from .cardmarket_guide import CardmarketGuide
            from .market_product import MarketProducts
            from .pricing import PriceService, fetch_card_with_guide

            if args.threshold <= 0:
                parser.error("--threshold doit être positif")
            guide = CardmarketGuide(store.root / "cardmarket", store)
            service = PriceService(
                store, fetch_card_with_guide(guide), market=MarketProducts(store)
            )
            options = {
                "album": args.album,
                "only_missing": args.only_missing,
                "unpriced": args.unpriced,
                "limit": args.limit,
                "threshold": args.threshold / 100,
            }
            result = (
                service.refresh_from_guide(args.actor, guide, **options)
                if args.from_guide
                else service.refresh_many(args.actor, **options)
            )
            from .listings import Listings

            # A newer quote never changes a storefront price by itself.
            result["stale_storefront"] = [
                {
                    "listing_id": listing["id"],
                    "title": listing["title"] or listing["items"][0]["name"],
                    "price_cents": listing["price_cents"],
                    "current_cents": listing["drift"]["current_cents"],
                    "price_date": listing["price_date"],
                }
                for listing in Listings(store).all()
                if listing["drift"]
            ]
            from .names import NameCatalog

            # New editions get their names too; known ones cost no request.
            result["names"] = NameCatalog(store).refresh()
        elif args.action == "names":
            from .names import NameCatalog

            result = NameCatalog(store).refresh(tuple(args.languages.split(",")))
        elif args.action == "brief":
            result = send_brief(store, args.since, args.notify)
        elif args.action == "maintenance-alert":
            result = send_maintenance_alert(store, args.report, args.state)
        elif args.action == "binder-import":
            result = binder_import(store, args)
        elif args.action == "binder-status":
            from .binder_import import BinderImports

            imports = BinderImports(store, reader=lambda photo: None, lookup=lambda query: {})
            result = (
                binder_summary(imports.get(args.import_id))
                if args.import_id
                else [binder_summary(i) for i in imports.listing()]
            )
        elif args.action == "binder-continue":
            from .binder_import import BinderImports

            require_admin(store, args.actor)
            imports = BinderImports(store, reader=lambda photo: None, lookup=lambda query: {})
            result = binder_summary(imports.continue_budget(args.import_id, args.actor))
        elif args.action == "agent-review-apply":
            from .agent_review import set_review_apply

            result = set_review_apply(
                store, args.state == "on", args.actor, args.reason, args.facet
            )
        elif args.action == "export":
            from .inventory_backup import export_csv, export_data, export_html

            output = Path(args.output)
            if output.exists():
                raise ValueError("Le fichier de sortie existe déjà.")
            output.parent.mkdir(parents=True, exist_ok=True)
            body = {
                "csv": export_csv,
                "html": export_html,
                "json": lambda s: json.dumps(
                    export_data(s), ensure_ascii=False, indent=2
                ),
            }[args.format](store)
            output.write_text(body, encoding="utf-8")
            result = {"path": str(output)}
    # Output lands in the systemd journal: the private Drive folder stays out of it.
    print(json.dumps(without_drive_folder(result), ensure_ascii=False, indent=2))


def require_admin(store, actor):
    with store.connect() as db:
        if not db.execute(
            "SELECT 1 FROM users WHERE username=? AND role='admin' AND disabled=0 AND status='active'",
            (actor,),
        ).fetchone():
            raise ValueError("Seul un compte administrateur actif importe un classeur.")


def binder_summary(item):
    """An import without its pockets' readings: enough for a terminal."""
    return {
        "id": item["id"],
        "album": item["album"],
        "grid": item["grid"],
        "status": item["status"],
        "note": item["note"],
        "budget_eur": item["budget_eur"],
        "cost": item["cost"],
        "progress": item["progress"],
        "counts": item["counts"],
        "pages": [
            {"page": p["page"], "status": p["status"], "error": p["error"],
             "cost_eur": p["cost_eur"], "review": p["review"],
             "to_retake": [k["position"] for k in p["pockets"] if k["status"] in ("retake", "failed")]}
            for p in item["pages"]
        ],
    }


def binder_import(store, args, imports=None):
    """Register the photos as pages, then run the steps here unless the worker holds them."""
    from .binder_worker import build

    require_admin(store, args.actor)
    imports = imports or build(store)
    if args.import_id:
        item = imports.get(args.import_id)
    else:
        if not args.album:
            raise ValueError("--album ou --import-id requis.")
        item = imports.create(args.actor, album_name=args.album, grid=args.grid,
                              budget_eur=args.budget_eur)
    for offset, path in enumerate(args.photos):
        imports.add_photo(item["id"], args.first_page + offset, 0, Path(path).read_bytes())
    if not args.no_run:
        try:
            imports.run_until_idle()
        finally:
            imports.release()
    return {**binder_summary(imports.get(item["id"])), "reference": imports.report(item["id"])}


def send_brief(store, since=None, notify=False, channels=None, origin=None, maintenance=None):
    """The brief, printed; with ``notify``, also pushed on the alert channels."""
    import os

    from .agent_review import AgentReview
    from .notifications import channels_from_env
    from .todo import Todo, brief_text, default_since, parse_since

    # Only the photo list is read: no review service is needed for it.
    review = AgentReview(store, None, None)
    brief = Todo(store, photo_requests=review.photo_requests).brief(
        parse_since(since) if since else default_since()
    )
    title, body = brief_text(brief)
    from .assistant import retention_warning

    warning = retention_warning(store.root)
    if warning:
        title = "La purge du chat demande une vérification"
        body = f"{warning}\n{body}"
    # The root timer's file; without the variable (a workstation), no server line.
    maintenance = os.environ.get("POKEPRICE_MAINTENANCE_FILE") if maintenance is None else maintenance
    if maintenance:
        from .maintenance import server_line

        line = server_line(maintenance)
        if line:
            body = f"{body}\n{line}"
            if not brief["waiting"] and not warning:
                title = "Le serveur demande une action"  # The title is all a phone may show.
        else:
            from .maintenance import server_news

            news = server_news(maintenance)  # Done by the night update: no action, no title.
            if news:
                body = f"{body}\n{news}"
    result = {"title": title, "text": body, "minutes": brief["minutes"],
              "waiting": len(brief["waiting"]), "done_since": brief["done_since"]}
    if notify:
        origin = os.environ.get("POKEPRICE_PUBLIC_ORIGIN", "") if origin is None else origin
        link = origin.rstrip("/") + "/gestion"
        channels = channels_from_env(store=store) if channels is None else channels
        if not channels:
            raise ValueError("Aucun canal d'alerte configuré (POKEPRICE_NTFY_URL, SMTP ou VAPID).")
        result["notified"], result["errors"] = [], {}
        for channel in channels:
            try:
                channel.send(title, f"{body}\n{link}", link)
                result["notified"].append(channel.name)
            except Exception as error:  # noqa: BLE001 - one channel down never hides the other.
                result["errors"][channel.name] = type(error).__name__
        if not result["notified"]:
            raise RuntimeError("Brief non envoyé : " + ", ".join(result["errors"].values()))
    return result


def send_maintenance_alert(store, report=None, state=None, channels=None, now=None):
    """Alert on the channels once per new Critical advisory or failed unit.

    Known items are not sent again; resolved ones leave the state, so a later
    recurrence alerts again. A stale or missing report sends nothing.
    """
    import os

    from .maintenance import (FORMAT, STALE_HOURS, alert_keys, alert_text, hours_since, now_utc,
                              read_report)
    from .notifications import channels_from_env

    report = report or os.environ.get("POKEPRICE_MAINTENANCE_FILE") or "/var/lib/pokeprice/maintenance.json"
    now = now or now_utc()
    try:
        current = read_report(report)
        if hours_since(current["checked_at"], now) > STALE_HOURS:
            return {"skipped": "stale"}
        if current.get("format") != FORMAT:
            return {"skipped": "format"}  # The brief asks for the root copy to be reinstalled.
    except FileNotFoundError:
        return {"skipped": "missing"}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"skipped": "unreadable"}  # The brief says so too.
    keys = alert_keys(current)
    state_path = Path(state)
    try:
        known = set(json.loads(state_path.read_text(encoding="utf-8")).get("notified", []))
    except FileNotFoundError:
        known = set()
    except (ValueError, AttributeError, TypeError):
        known = set()  # A damaged state alerts again rather than staying silent.
    fresh = sorted(set(keys) - known)
    result = {"alerts": len(keys), "new": len(fresh), "notified": [], "errors": {}}
    if fresh:
        channels = channels_from_env(store=store) if channels is None else channels
        if not channels:
            raise ValueError("Aucun canal d'alerte configuré (POKEPRICE_NTFY_URL, SMTP ou VAPID).")
        title, body = alert_text(keys)
        origin = os.environ.get("POKEPRICE_PUBLIC_ORIGIN", "")
        link = origin.rstrip("/") + "/gestion"
        for channel in channels:
            try:
                channel.send(title, f"{body}\n{link}", link)
                result["notified"].append(channel.name)
            except Exception as error:  # noqa: BLE001 - one channel down never hides the other.
                result["errors"][channel.name] = type(error).__name__
        if not result["notified"]:
            # State unchanged: the next check tries again.
            raise RuntimeError("Alerte non envoyée : " + ", ".join(result["errors"].values()))
    temporary = state_path.with_name(state_path.name + ".tmp")
    temporary.write_text(json.dumps({"notified": keys}) + "\n", encoding="utf-8")
    temporary.replace(state_path)
    return result


def write_assistant_drafts(data, output=None, stdout=None):
    """The flagged exchanges as draft bench cases; reads the base, writes only ``output``."""
    from .assistant_signals import drafts

    try:
        result = drafts(data)
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from None
    text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    if not output:
        (stdout or sys.stdout).write(text)
        return
    target = Path(output)
    with target.open("x", encoding="utf-8") as handle:  # never overwrites
        handle.write(text)
    print(f"{len(result['cases'])} brouillon(s) écrits dans {target}", file=sys.stderr)


def write_bench(args, stdout=None):
    """Bench harvest counts or the next verification session; the base is opened read-only."""
    from contextlib import closing

    from . import bench_sample

    # Never Store(): it would create or migrate the base it is given.
    with closing(bench_sample.open_readonly(args.data)) as db:
        if args.action == "bench-harvest":
            result = bench_sample.harvest(db, Path(args.data) / "photos")
            text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
        else:
            copies = bench_sample.load_copies(db)
            chosen = bench_sample.sample(
                copies,
                bench_sample.confirmations(db, copies),
                count=args.count,
                target_total=args.target_total,
                target_stratum=args.target_stratum,
                value_cents=args.value_cents,
                blind_only=args.blind_only,
                albums=args.album,
            )
            if args.format == "sheet":
                text = bench_sample.as_sheet(chosen, names=args.names)
            else:
                text = json.dumps(bench_sample.as_json(chosen), ensure_ascii=False, indent=1) + "\n"
    output = getattr(args, "output", None)
    if not output:
        (stdout or sys.stdout).write(text)
        return
    with Path(output).open("x", encoding="utf-8") as handle:  # never overwrites
        handle.write(text)


def write_vapid_keys(output=None, subject="", stdout=None):
    """A new VAPID pair, as environment lines: shown once, or written to a 0600 file.

    The keys are never stored anywhere else; the private one never reaches a
    log (this command is not run by a timer, its output is the operator's).
    """
    import os

    from .notifications import vapid_keys

    subject = subject.strip()
    if subject and not subject.startswith(("mailto:", "https://")):
        raise ValueError("Le sujet VAPID commence par mailto: ou https://.")
    public, private = vapid_keys()
    lines = [f"POKEPRICE_VAPID_PUBLIC_KEY={public}", f"POKEPRICE_VAPID_PRIVATE_KEY={private}"]
    if subject:
        lines.append(f"POKEPRICE_VAPID_SUBJECT={subject}")
    text = "\n".join(lines) + "\n"
    stdout = stdout or sys.stdout
    if output:
        # O_EXCL: an existing pair is never replaced (its phones would stop receiving).
        descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        print(f"Clés VAPID écrites dans {output} (0600).", file=stdout)
    else:
        print(text, end="", file=stdout)
    return public


def without_drive_folder(value):
    if isinstance(value, dict):
        return {
            key: without_drive_folder(item)
            for key, item in value.items()
            if key not in ("folder_id", "drive_folder_url")
        }
    return value


if __name__ == "__main__":
    main()
