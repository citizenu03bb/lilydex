"""The review agent confirms identity and variant when the evidence suffices.

Otherwise it asks for one more photo. It writes through the very path a human
uses (``VariantCheckService.confirm`` and ``ConditionService.confirm``), as
``agent:revue``, with the readings, its scores and its run as evidence. Each
run is one event, and undoing it restores every copy nobody touched since.

Photo requests live in the events table (``photo-request``): a request stays
open while the photo of its face is unchanged, its run is not undone and the
copy is still available. A new photo closes it and, on the server, starts a
fresh analysis of that copy (``after_photo``).

Each facet (identity, variant, condition) is written only when its own
setting allows it, whoever runs the agent; the condition is not even judged
while its setting is off: a person grades it (decision 0055).

See docs/CONDITION-ASSESSMENT.md and docs/decisions/0022.
"""

import json
import uuid

from .condition_assessment import PROTOCOL as CONDITION_PROTOCOL
from .condition_assessment import (
    assessment_rows,
    auto_condition_decision,
    latest_crease,
    out_of_sleeve_faces,
)
from .edition_check import MARGIN
from .inventory import Conflict, now
from .verification import (
    auto_identity_decision,
    auto_variant_decision,
    check_inputs,
    check_rows,
    edition_score,
    high_stakes,
    propose_variant,
)

ACTOR = "agent:revue"
VIEWS = ("front", "back", "holo", "corner")
# The face a requested view replaces: a holo glint or a corner close-up is a
# better front photo, read again by the same checks.
VIEW_SIDE = {"front": "photo", "holo": "photo", "corner": "photo", "back": "back_photo"}
VIEW_PRIORITY = {view: rank for rank, view in enumerate(VIEWS)}
# One photo per face answers every request on it: the most specific view wins.
# A close-up with four sharp corners is also a sharp front; a holo glint is
# what decision 0008 needs before any price.
SPECIFIC = {"holo": 0, "corner": 1, "front": 2, "back": 0}


class Interrupted(Conflict):
    """The second confirmation failed after the first one was written.

    ``record`` is the undo record of what stays written (None once the first
    confirmation was taken back), so the half-done copy is never lost.
    """

    def __init__(self, message, record=None):
        super().__init__(message)
        self.record = record


def run_events(db):
    """Runs by id, and the ids of the undone ones."""
    runs, undone = {}, set()
    for row in db.execute(
        "SELECT kind,after_json,created_at FROM events "
        "WHERE copy_id IS NULL AND kind IN ('agent-review','agent-review-undo') ORDER BY id"
    ):
        data = json.loads(row["after_json"])
        if row["kind"] == "agent-review":
            runs[data["run_id"]] = {**data, "created_at": row["created_at"]}
        else:
            undone.add(data["run_id"])
    return runs, undone


def request_events(db, copy_id=None):
    """Every photo request with its copy's placement, oldest first."""
    query = (
        "SELECT e.id,e.copy_id,e.after_json,e.created_at,c.photo,c.back_photo,"
        "c.deleted_at,c.stock_state,c.name,c.number,c.set_name,c.page,c.position,"
        "c.album_id,c.version,a.name album FROM events e JOIN copies c ON c.id=e.copy_id "
        "JOIN albums a ON a.id=c.album_id WHERE e.kind='photo-request'"
    )
    args = ()
    if copy_id:
        query += " AND e.copy_id=?"
        args = (copy_id,)
    return [
        {**dict(row), **json.loads(row["after_json"])}
        for row in db.execute(query + " ORDER BY e.id", args)
    ]


def binder_reading(db, card):
    """The latest reading of an imported copy: its retake's, else its creation's."""
    if not str(card.get("source_key") or "").startswith("binder:"):
        return None
    for row in db.execute(
        "SELECT after_json FROM events WHERE copy_id=? AND kind='identification' ORDER BY id DESC",
        (card["id"],),
    ):
        data = json.loads(row[0])
        if data.get("type") == "binder-import":
            return data
    row = db.execute("SELECT raw_json FROM sources WHERE copy_id=?", (card["id"],)).fetchone()
    data = json.loads(row[0]) if row else {}
    return data if data.get("type") == "binder-import" else None


def is_open(request, undone):
    side = VIEW_SIDE[request["view"]]
    return (
        request["run_id"] not in undone
        and not request["deleted_at"]
        and request["stock_state"] == "available"
        and (request[side] or "") == (request["photos"].get(side) or "")
    )


class AgentReview:
    """``inputs(copy_id, threshold_cents)`` returns the catalogue snapshot and
    valuation of a copy; the services are the app's own."""

    def __init__(
        self,
        store,
        variant_checks,
        conditions,
        edition_checks=None,
        inputs=None,
        actor=ACTOR,
    ):
        self.store, self.variant_checks, self.conditions = store, variant_checks, conditions
        self.edition_checks = edition_checks
        self.inputs = inputs or (
            lambda copy_id, threshold: check_inputs(store, None, copy_id, threshold)
        )
        self.actor = actor

    # -- Reading -----------------------------------------------------------

    def candidates(self, db, album=None, copy_ids=None, condition=True):
        """Identified, available copies still waiting for a confirmation, in binder order.

        Without ``condition``, a copy whose identity and variant are confirmed
        has nothing left for the agent: its condition waits for a person.
        """
        settled = "c.identification_status='confirmed' AND c.variant_confirmed"
        if condition:
            settled += " AND c.condition_confirmed"
        query = (
            "SELECT c.id FROM copies c JOIN albums a ON a.id=c.album_id "
            "WHERE c.deleted_at='' AND c.stock_state='available' "
            # An imported copy « à vérifier » with the catalogue's exact edition:
            # the agent may confirm its identity too (decision 0047).
            "AND (c.identification_status='confirmed' OR (c.identification_status='review' "
            "AND c.catalog_id IS NOT NULL AND c.source_key LIKE 'binder:%')) "
            f"AND NOT ({settled})"
        )
        args = []
        if album:
            query += " AND (a.id=? OR a.name=?)"
            args += [album, album]
        if copy_ids is not None:
            query += f" AND c.id IN ({','.join('?' * len(copy_ids))})"
            args += list(copy_ids)
        query += " ORDER BY a.name,c.page,c.position,c.id"
        return [row[0] for row in db.execute(query, args)]

    def evidence(self, copy_id, threshold_cents):
        """Current card, readings and stakes; readings on replaced photos are stale."""
        snapshot, valuation = self.inputs(copy_id, threshold_cents)
        with self.store.connect() as db:
            card = self.store.get(db, copy_id)
            checks = check_rows(db, card)
            editions = check_rows(db, card, "edition")
            try:
                assessments = assessment_rows(self.store, db, card)
            except ValueError:  # A referenced photo is missing.
                assessments = []
            reading = binder_reading(db, card)
            crease = latest_crease(db, copy_id)
            out_of_sleeve = out_of_sleeve_faces(db, card)
        return {
            "crease": crease,
            "out_of_sleeve": out_of_sleeve,
            "card": card,
            "reading": reading,
            "snapshot": snapshot,
            "valuation": valuation,
            "check": next((c for c in checks if not c["stale"]), None),
            "edition": next((e for e in editions if not e["stale"]), None),
            # An assessment made under an older protocol is read again (0049).
            "assessment": next(
                (a for a in assessments
                 if not a["stale"] and a.get("protocol") == CONDITION_PROTOCOL),
                None,
            ),
        }

    def read_missing(self, copy_id, threshold_cents):
        """Run the checks the copy lacks on its current photos; errors are reported."""
        found = self.evidence(copy_id, threshold_cents)
        card, errors = found["card"], []
        steps = []
        if not card["photo"]:
            return errors
        if not found["check"] and not card["variant_confirmed"]:
            steps.append(
                lambda: self.variant_checks.evaluate(
                    copy_id,
                    card["version"],
                    self.actor,
                    snapshot=found["snapshot"],
                    valuation=found["valuation"],
                    trigger="agent",
                )
            )
        if (
            not found["edition"]
            and not card["variant_confirmed"]
            and self.edition_checks is not None
            and self.edition_checks.available
        ):
            steps.append(
                lambda: self.edition_checks.evaluate(
                    copy_id, card["version"], self.actor, "agent"
                )
            )
        if not found["assessment"] and not card["condition_confirmed"]:
            steps.append(
                lambda: self.conditions.evaluate(copy_id, card["version"], self.actor)
            )
        for step in steps:
            try:
                step()
            except (Conflict, RuntimeError, ValueError, KeyError) as error:
                errors.append(str(error))
            except Exception as error:  # noqa: BLE001 - Never leak provider details.
                errors.append(type(error).__name__)
        return errors

    # -- Deciding ----------------------------------------------------------

    def decide(self, found, answered=frozenset(), condition=True):
        """One decision per facet, and the facets that can be written now.

        Decision 0050: what is established is written even when another facet
        waits, unless a photo asked in the same pass would reset it. A new
        front resets the variant and the condition, a new back the condition;
        the identity stays. A view in ``answered`` was already retaken: it will
        not be asked again, so it holds nothing back. ``confirm`` still says
        that every facet is settled. Without ``condition``, the condition is
        not a facet of the agent: no decision, no photo asked for it (0055).
        """
        card, valuation = found["card"], found["valuation"]
        high_value = high_stakes(valuation)
        assessment = found["assessment"]
        back_usable = bool(
            card.get("back_photo")
            and assessment
            and assessment["result"].get("back_usable")
        )
        decisions = {}
        if card["identification_status"] == "review":
            decisions["identity"] = auto_identity_decision(
                card,
                found.get("reading"),
                edition_score(card, found["edition"]) if found["edition"] else None,
                MARGIN,
                high_value=high_value,
            )
            if decisions["identity"]["action"] == "confirm":
                # The variant is judged on the identity about to be confirmed:
                # all the confirmations are written together, or none.
                card = {**card, "identification_status": "confirmed"}
        if not card["variant_confirmed"]:
            check = found["check"]
            proposal = (
                propose_variant(card, check["result"], found["snapshot"], valuation)
                if check
                else None
            )
            edition = None
            if found["edition"]:
                edition = edition_score(card, found["edition"])
            decisions["variant"] = auto_variant_decision(
                card,
                check,
                proposal,
                edition,
                MARGIN,
                high_value=high_value,
                back_usable=back_usable,
            )
            if decisions["variant"]["action"] == "confirm":
                decisions["variant"]["check_id"] = check["id"]
                decisions["variant"]["proposal"] = proposal
        if condition and not card["condition_confirmed"]:
            decisions["condition"] = auto_condition_decision(
                card,
                assessment,
                high_value=high_value,
                crease=found.get("crease"),
                out_of_sleeve=found.get("out_of_sleeve"),
            )
            if decisions["condition"]["action"] == "confirm":
                decisions["condition"]["assessment_id"] = assessment["id"]
        wanted = {}
        for d in decisions.values():
            if d["action"] != "photo":
                continue
            side = VIEW_SIDE[d["view"]]
            if side not in wanted or SPECIFIC[d["view"]] < SPECIFIC[wanted[side][0]]:
                wanted[side] = (d["view"], d["reason"])
        photos = sorted(wanted.values(), key=lambda item: VIEW_PRIORITY[item[0]])
        coming = {side for side, (view, _) in wanted.items() if view not in answered}
        write = [
            name
            for name, d in decisions.items()
            if d["action"] == "confirm"
            and (
                name == "identity"
                or (name == "variant" and "photo" not in coming)
                or (name == "condition" and not coming)
            )
        ]
        if "identity" in decisions and "identity" not in write:
            # A copy still « à vérifier » gets nothing written: its variant was
            # judged on an identity nobody confirmed (decision 0047).
            write = []
        skipped = [d["reason"] for d in decisions.values() if d["action"] == "skip"]
        kept = [d["reason"] for d in decisions.values() if d["action"] == "keep"]
        return {
            "high_value": high_value,
            "decisions": decisions,
            "photos": photos,
            "skipped": skipped,
            "kept": kept,
            "write": write,
            "confirm": bool(decisions)
            and all(d["action"] == "confirm" for d in decisions.values()),
        }

    # -- Writing -----------------------------------------------------------

    def confirm(self, found, verdict, run_id):
        """Apply the writable confirmations through the human path; returns the undo record.

        Identity (an imported copy), variant and condition are written in that
        order, all or none: a failure takes back what was already written.
        """
        card = found["card"]
        before = {
            k: card[k]
            for k in (
                "identification_status",
                "finish",
                "stamp",
                "stamp_state",
                "variant_confirmed",
                "condition",
                "condition_confirmed",
            )
        }
        decisions = {k: v for k, v in verdict["decisions"].items() if k in verdict["write"]}
        high_value = verdict["high_value"]

        def decided(score):
            return {"decided_by": "agent", "run_id": run_id, "score": score,
                    "high_value": high_value}

        steps = []
        if "identity" in decisions:
            identity = decisions["identity"]
            steps.append(("identity", lambda version: self.store.patch(
                card["id"], identity["values"], version, self.actor,
                "Identité confirmée par l’agent : " + identity["reason"],
                evidence={"type": "identity-validation", "catalog_id": card["catalog_id"],
                          **decided(identity["score"])},
            )))
        if "variant" in decisions:
            variant = decisions["variant"]
            steps.append(("variant", lambda version: self.variant_checks.confirm(
                card["id"], variant["check_id"], version, variant["values"], self.actor,
                "Variante confirmée par l’agent : " + variant["reason"], variant["proposal"],
                decision=decided(variant["score"]),
            )))
        if "condition" in decisions:
            condition = decisions["condition"]
            steps.append(("condition", lambda version: self.conditions.confirm(
                card["id"], condition["assessment_id"], version, condition["grade"], self.actor,
                f"État {condition['grade']} confirmé par l’agent sur photos",
                decision=decided(condition["score"]),
            )))
        version, applied = card["version"], []
        for name, write in steps:
            try:
                version = write(version)["version"]
            except Exception as error:  # noqa: BLE001 - All halves, or none.
                if not applied:
                    raise
                raise self.take_back(card, before, version, applied, error) from error
            applied.append(name)
        return {"copy_id": card["id"], "before": before, "version": version, "applied": applied}

    def take_back(self, card, before, version, applied, error):
        """Withdraw the variant written before a failed condition confirmation."""
        cause = str(error) if isinstance(error, (Conflict, ValueError, KeyError)) else type(error).__name__
        record = {"copy_id": card["id"], "before": before, "version": version, "applied": applied}
        try:
            self.store.patch(
                card["id"],
                before,
                version,
                self.actor,
                "Confirmations de l’agent remises en attente : la suivante n’a pas pu être écrite",
            )
        except Exception:  # noqa: BLE001 - Keep the record so the undo can still try.
            return Interrupted(
                "État non confirmé et variante restée confirmée, annulable par "
                "agent-review-undo : " + cause,
                record,
            )
        return Interrupted("État non confirmé, variante remise en attente : " + cause)

    def request(self, db, card, view, reason, run_id, undone):
        """Record a photo request unless the same view is already open.

        A view asked once and answered is not asked again: the copy is left
        to a human instead of looping on photos. Returns None or the reason.
        """
        status = asked_before(db, card["id"], view, undone)
        if status:
            return status
        self.store.event(
            db,
            card["id"],
            self.actor,
            "photo-request",
            "Photo demandée par l’agent : " + reason,
            {},
            {
                "run_id": run_id,
                "view": view,
                "reason": reason,
                "photos": {"photo": card["photo"] or "", "back_photo": card["back_photo"] or ""},
            },
        )
        return None

    def run(
        self,
        *,
        apply=False,
        read=False,
        album=None,
        copy_ids=None,
        limit=None,
        threshold_cents=1000,
        trigger="batch",
    ):
        """Review every waiting copy; without ``apply``, nothing is written.

        With ``apply``, a facet is written only if its setting allows it
        (``review_facets``); the simulation says what the agent would confirm.
        """
        facets = review_facets(self.store)
        run_id = str(uuid.uuid4()) if apply else None
        report = {
            "run_id": run_id,
            "applied": apply,
            "trigger": trigger,
            "confirmed": [],
            "interrupted": [],
            "photo_requests": [],
            "skipped": [],
            "kept": [],
            "human_decisions_saved": 0,
        }
        with self.store.connect() as db:
            ids = self.candidates(db, album, copy_ids, condition=facets["condition"])
        if limit is not None:
            ids = ids[:limit]
        for copy_id in ids:
            errors = self.read_missing(copy_id, threshold_cents) if read and apply else []
            found = self.evidence(copy_id, threshold_cents)
            card = found["card"]
            label = f"{card['name']} {card['number']} · p.{card['page']} #{card['position']}"
            item = {"copy_id": copy_id, "label": label}
            if not card["photo"]:
                verdict = {
                    "confirm": False,
                    "photos": [("front", "Aucune photo du recto : photographiez la carte.")],
                    "skipped": [],
                    "kept": [],
                }
            else:
                verdict = self.decide(found, condition=facets["condition"])
                if verdict["photos"]:
                    with self.store.connect() as db:
                        _, undone = run_events(db)
                        answered = frozenset(
                            view for view, _ in verdict["photos"]
                            if asked_before(db, copy_id, view, undone) == "answered"
                        )
                    if answered:
                        verdict = self.decide(found, answered, condition=facets["condition"])
            held = []
            if apply:
                # Read again for each copy: an administrator may close a facet
                # while a long run goes on.
                open_now = review_facets(self.store)
                allowed = [name for name in verdict.get("write", ()) if open_now[name]]
                if "identity" in verdict.get("decisions", {}) and "identity" not in allowed:
                    # Decision 0047: a copy still « à vérifier » gets nothing
                    # written while its identity is not.
                    allowed = []
                held = [name for name in verdict.get("write", ()) if name not in allowed]
                verdict = {**verdict, "write": allowed}
            held_reasons = [held_reason(held)] if held else []
            if verdict.get("write"):
                partial = not verdict["confirm"] or bool(held)
                saved = len(verdict["write"])
                if apply:
                    try:
                        record = self.confirm(found, verdict, run_id)
                    except (Conflict, ValueError, KeyError) as error:
                        # The copy stays in the queue; a half-written one is undoable.
                        record = getattr(error, "record", None)
                        if record:
                            report["interrupted"].append({**item, "undo": record})
                        report["skipped"].append({**item, "reason": str(error)})
                        continue
                    saved = len(record["applied"])
                done = {**item, "decisions": saved, **({"partial": True} if partial else {})}
                if apply:
                    done["undo"] = record
                report["confirmed"].append(done)
                report["human_decisions_saved"] += saved
                if held:
                    # The held facets travel with the confirmation, not as a skip.
                    done["held"] = held_reason(held)
                    held_reasons = []
                if verdict["confirm"]:
                    continue
            if verdict["photos"]:
                asked = []
                for view, reason in verdict["photos"]:
                    if apply:
                        with self.store.connect(write=True) as db:
                            _, undone = run_events(db)
                            status = self.request(db, card, view, reason, run_id, undone)
                        if status == "answered":
                            # Decision 0049: no card leaves the binder for this;
                            # it stays as recorded.
                            report["kept"].append(
                                {
                                    **item,
                                    "reason": "La photo déjà reprise ne suffit pas : la carte reste en l’état. "
                                    + reason,
                                }
                            )
                            continue
                        if status == "open":
                            continue
                    asked.append({"view": view, "reason": reason})
                if asked:
                    report["photo_requests"].append({**item, "views": asked})
                continue
            reasons = errors + held_reasons + verdict["skipped"]
            if verdict["kept"] and not reasons:
                report["kept"].append({**item, "reason": " ".join(dict.fromkeys(verdict["kept"]))})
                continue
            reasons += verdict["kept"]
            report["skipped"].append(
                {**item, "reason": " ".join(dict.fromkeys(reasons)) or "Rien à décider."}
            )
        if apply:
            with self.store.connect(write=True) as db:
                self.store.event(
                    db,
                    None,
                    self.actor,
                    "agent-review",
                    f"Passage de l’agent de revue ({trigger})",
                    {},
                    {
                        "run_id": run_id,
                        "trigger": trigger,
                        "threshold_cents": threshold_cents,
                        "facets": review_facets(self.store),
                        "confirmed": [
                            {k: c[k] for k in ("copy_id", "decisions", "undo", "partial")
                             if k in c}
                            for c in report["confirmed"]
                        ],
                        "interrupted": [
                            {k: c[k] for k in ("copy_id", "undo")}
                            for c in report["interrupted"]
                        ],
                        "photo_requests": len(report["photo_requests"]),
                        "skipped": len(report["skipped"]),
                        "kept": len(report["kept"]),
                        "human_decisions_saved": report["human_decisions_saved"],
                    },
                )
        return report

    def undo(self, run_id, actor, reason=""):
        """Withdraw a whole run: its confirmations and its photo requests.

        A copy changed since the run (its version moved) is left as it is and
        reported; the person decides.
        """
        with self.store.connect() as db:
            runs, undone = run_events(db)
        if run_id not in runs:
            raise KeyError("Passage introuvable.")
        if run_id in undone:
            raise Conflict("Ce passage est déjà annulé.")
        restored, kept = [], []
        reason = reason or f"Annulation du passage de l’agent {run_id}"
        for item in runs[run_id]["confirmed"] + runs[run_id].get("interrupted", []):
            record = item["undo"]
            try:
                self.store.patch(
                    record["copy_id"], record["before"], record["version"], actor, reason
                )
                restored.append(record["copy_id"])
            except (Conflict, ValueError) as error:
                kept.append({"copy_id": record["copy_id"], "reason": str(error)})
        with self.store.connect(write=True) as db:
            self.store.event(
                db,
                None,
                actor,
                "agent-review-undo",
                reason,
                {},
                {"run_id": run_id, "restored": restored, "kept": kept, "at": now()},
            )
        return {"run_id": run_id, "restored": restored, "kept": kept}

    # -- Reading back --------------------------------------------------------

    def runs(self):
        with self.store.connect() as db:
            runs, undone = run_events(db)
        return [
            {
                "run_id": run_id,
                "created_at": run["created_at"],
                "trigger": run["trigger"],
                "confirmed": len(run["confirmed"]),
                "photo_requests": run["photo_requests"],
                "skipped": run["skipped"],
                "kept": run.get("kept", 0),
                "human_decisions_saved": run["human_decisions_saved"],
                "undone": run_id in undone,
            }
            for run_id, run in reversed(runs.items())
        ]

    def photo_requests(self):
        """Open requests in binder order: album, page, pocket."""
        with self.store.connect() as db:
            _, undone = run_events(db)
            requests = [r for r in request_events(db) if is_open(r, undone)]
        latest = {}
        for r in requests:  # One line per copy and face, the latest request.
            latest[(r["copy_id"], VIEW_SIDE[r["view"]])] = r
        return [
            {
                "copy_id": r["copy_id"],
                "version": r["version"],
                "album_id": r["album_id"],
                "album": r["album"],
                "page": r["page"],
                "position": r["position"],
                "name": r["name"],
                "number": r["number"],
                "set_name": r["set_name"],
                "view": r["view"],
                "side": "back" if VIEW_SIDE[r["view"]] == "back_photo" else "front",
                "reason": r["reason"],
                "requested_at": r["created_at"],
            }
            for r in sorted(
                latest.values(),
                key=lambda r: (
                    r["album"],
                    r["page"],
                    r["position"],
                    VIEW_PRIORITY[r["view"]],
                ),
            )
        ]

    def after_photo(self, copy_id, threshold_cents=1000):
        """A photo answered a request: read the copy again and decide, in the background.

        Only copies the agent asked about are read; a failure stays in the
        events, never in the person's way.
        """
        try:
            with self.store.connect() as db:
                if not request_events(db, copy_id):
                    return None
            # Decision 0051: no automatic write before the gate opened the setting;
            # the new photo is read all the same, as in the close-up series.
            apply = review_apply(self.store)
            if not apply:
                self.read_missing(copy_id, threshold_cents)
            return self.run(
                apply=apply,
                read=apply,
                copy_ids=[copy_id],
                threshold_cents=threshold_cents,
                trigger="photo",
            )
        except Exception as error:  # noqa: BLE001 - A background review never breaks an upload.
            known = isinstance(error, (Conflict, RuntimeError, ValueError, KeyError))
            with self.store.connect(write=True) as db:
                self.store.event(
                    db,
                    copy_id,
                    self.actor,
                    "verification-failed",
                    "Nouvelle analyse automatique après photo impossible",
                    {},
                    {
                        "kind": "agent-review",
                        "trigger": "photo",
                        "error": str(error) if known else type(error).__name__,
                    },
                )
            return None


# -- The write switch (decisions 0047 and 0055) -------------------------------
# Until the blind check at the binder passes its gate (ROADMAP, M2), the agent
# runs in simulation. Writing is one setting of the base, one switch per facet,
# all off without a row, changed only by an active administrator, and logged.
# The condition switch also says whether the agent judges the condition at all.

APPLY_KEY = "agent_review_apply"
APPLY_EVENT = "agent-review-apply"
FACETS = ("identity", "variant", "condition")
FACET_LABELS = {"identity": "Identité", "variant": "Variante", "condition": "État"}
# Switched on without naming facets: the condition stays with a person (0055).
DEFAULT_ON = ("identity", "variant")


def held_reason(held):
    """Why a confirmable facet is not written: its switch is off."""
    labels = [FACET_LABELS[name] for name in held]
    if len(labels) == 1:
        return (
            f"{labels[0]} confirmable, mais l’agent ne l’écrit pas tant que "
            "agent_review_apply n’ouvre pas cette facette."
        )
    named = " et ".join([labels[0]] + [label.lower() for label in labels[1:]])
    return (
        f"{named} confirmables, mais l’agent ne les écrit pas tant que "
        "agent_review_apply n’ouvre pas ces facettes."
    )


def asked_before(db, copy_id, view, undone):
    """``open`` or ``answered`` if the agent already asked this view, else None."""
    for previous in request_events(db, copy_id):
        if previous["view"] != view or previous["run_id"] in undone:
            continue
        return "open" if is_open(previous, undone) else "answered"
    return None


def review_facets(source):
    """Which facets the agent writes, from a store or an open connection.

    The setting is a dict of facets. The older single switch (``true``) meant
    every facet; it now means identity and variant, never the condition (0055).
    """
    if hasattr(source, "connect"):
        with source.connect() as db:
            return review_facets(db)
    row = source.execute("SELECT value_json FROM settings WHERE key=?", (APPLY_KEY,)).fetchone()
    value = json.loads(row[0]) if row else False
    if isinstance(value, dict):
        return {name: value.get(name) is True for name in FACETS}
    return {name: value is True and name in DEFAULT_ON for name in FACETS}


def review_apply(source):
    """Whether the agent writes any facet, from a store or an open connection."""
    return any(review_facets(source).values())


def set_review_apply(store, value, actor, reason, facets=None):
    """Switch facets of the agent's writing on or off; the reason names the gate's evidence.

    Without ``facets``, on means identity and variant, off means every facet.
    """
    if not isinstance(value, bool):
        raise ValueError("Valeur vraie ou fausse attendue.")
    if facets is None:
        facets = DEFAULT_ON if value else FACETS
    facets = tuple(dict.fromkeys(facets))
    if not facets or any(name not in FACETS for name in facets):
        raise ValueError("Facettes attendues : " + ", ".join(FACETS) + ".")
    reason = (reason or "").strip()
    if value and not reason:
        raise ValueError("Dites quelle mesure à l’aveugle autorise l’écriture.")
    with store.connect(write=True) as db:
        if not db.execute(
            "SELECT 1 FROM users WHERE username=? AND role='admin' AND disabled=0 AND status='active'",
            (actor,),
        ).fetchone():
            from .floor_requests import HumanOnly

            raise HumanOnly("Seul un compte administrateur fait écrire l’agent de revue.")
        before = review_facets(db)
        after = {**before, **{name: value for name in facets}}
        stamp = now()
        db.execute(
            "INSERT INTO settings(key,value_json,updated_by,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,"
            "updated_by=excluded.updated_by,updated_at=excluded.updated_at",
            (APPLY_KEY, json.dumps(after), actor, stamp),
        )
        db.execute(
            "INSERT INTO events(copy_id,actor,kind,reason,before_json,after_json,created_at) "
            "VALUES(NULL,?,?,?,?,?,?)",
            (actor, APPLY_EVENT, reason or (
                "Agent de revue remis en simulation." if not any(after.values())
                else "Facette fermée : " + ", ".join(facets) + "."),
             json.dumps({"apply": any(before.values()), "facets": before}),
             json.dumps({"apply": any(after.values()), "facets": after}), stamp),
        )
    return {"apply": any(after.values()), "previous": any(before.values()), "facets": after}
