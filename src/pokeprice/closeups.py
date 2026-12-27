"""Close-up shots in series (decision 0048), in binder order.

The queue is the review agent's current verdict on the cards in scope (an
import, an album or a list of copies), worked out in simulation: nothing is
written to build it, so it works while ``agent_review_apply`` is off, when the
agent records no request. A view already shot in a series, or already retaken
for a recorded request, is not asked again (decision 0022): the card goes to a
person instead.

A shot goes through the copy's own photo path; afterwards the card is read
again on its new photos and the agent runs on it alone, writing only when the
setting allows. Its verdict is logged on the copy (``closeup-review``).

The condition series (decision 0056) does not wait for the agent's requests:
each card in scope comes out of its sleeve for a flat front and back and the
crease question, until both faces are out of sleeve and the crease is
answered. Its ``creases`` preset gathers the cards whose crease answer counts
most: a condition confirmed LP, PL or PO (where creases are found) and the
cards of value (where a missed crease costs the most).
"""

import json
import threading
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from .agent_review import VIEW_SIDE, is_open, request_events, review_apply, run_events
from .condition_assessment import (
    CREASE_ANSWERS,
    CREASE_EVENT,
    GRADES,
    latest_crease,
    out_of_sleeve_faces,
)

SHOT_EVENT = "closeup-shot"
REVIEW_EVENT = "closeup-review"
# The card in hand: its front first (one photo for the face, the most specific
# view the agent asked), then turned over for the back.
STEP_ORDER = {"holo": 0, "corner": 1, "front": 2, "back": 3}
DEFAULT_GRID = "3x3"
# A new reading normally comes back within a minute. Past this delay without a
# verdict, the work after the response was lost (a restart): it is started again.
STALE_AFTER = timedelta(minutes=10)
# Decision 0056: the condition series, both faces out of sleeve.
CONDITION_VIEWS = {
    "front": "Recto hors pochette, à plat : l’état se note sur cette photo (décision 0056).",
    "back": "Verso hors pochette, à plat : sans lui, un NM ne se confirme pas (décision 0056).",
}
# The ``creases`` preset: worn cards confirmed in hand, where creases are found.
CREASE_PRESET_GRADES = ("LP", "PL", "PO")


def side_of(view):
    return "back" if VIEW_SIDE[view] == "back_photo" else "front"


def shot_events(db, copy_ids):
    """Series shots and their later verdicts, per copy, oldest first."""
    found: dict[str, list[dict]] = {copy_id: [] for copy_id in copy_ids}
    if not copy_ids:
        return found
    marks = ",".join("?" * len(copy_ids))
    for row in db.execute(
        f"SELECT copy_id,kind,after_json,created_at FROM events WHERE kind IN (?,?) "
        f"AND copy_id IN ({marks}) ORDER BY id",
        (SHOT_EVENT, REVIEW_EVENT, *copy_ids),
    ):
        found[row["copy_id"]].append(
            {"kind": row["kind"], "at": row["created_at"], **json.loads(row["after_json"])}
        )
    return found


class Closeups:
    """``review`` is the app's AgentReview; ``grids()`` maps an album id to the
    grid of its latest binder import."""

    def __init__(self, store, review, grids=None, clock=None):
        self.store, self.review = store, review
        self.grids: Callable[[], dict[str, str]] = grids or dict
        self.clock: Callable[[], datetime] = clock or (lambda: datetime.now(UTC))
        # Two shots of one card land a few seconds apart: its second reading
        # waits for the first instead of failing on "already running".
        self.guard = threading.Lock()
        self.locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def scope(self, db, *, import_id=None, album=None, copy_ids=None, preset=None,
              threshold_cents=1000, answered=False):
        """Available copies in scope, in binder order.

        ``preset="creases"``: the cards whose condition is confirmed LP, PL or
        PO, whose price reaches ``threshold_cents`` or that a condition series
        has started; without a crease answer yet, unless ``answered`` (the
        results of the series keep them).
        """
        query = (
            "SELECT c.id FROM copies c JOIN albums a ON a.id=c.album_id "
            "WHERE c.deleted_at='' AND c.stock_state='available'"
        )
        args: list = []
        if preset == "creases":
            grades = ",".join("?" * len(CREASE_PRESET_GRADES))
            if not answered:
                query += " AND c.id NOT IN (SELECT copy_id FROM events WHERE kind=?)"
                args.append(CREASE_EVENT)
            # A crease above LP, or an agent's confirmation, is lost with the
            # series: a card started in it stays until its crease is answered.
            query += (
                f" AND ((c.condition_confirmed=1 AND c.condition IN ({grades}))"
                " OR c.reference_cents>=?"
                " OR c.id IN (SELECT copy_id FROM events WHERE kind=?"
                " AND json_extract(after_json,'$.series')='condition'))"
            )
            args += [*CREASE_PRESET_GRADES, threshold_cents, SHOT_EVENT]
        elif preset:
            raise ValueError(f"Préréglage inconnu : {preset}.")
        if import_id:
            query += " AND c.source_key LIKE ?"
            args.append(f"binder:{import_id}:%")
        if album:
            query += " AND (a.id=? OR a.name=?)"
            args += [album, album]
        if copy_ids is not None:
            query += f" AND c.id IN ({','.join('?' * len(copy_ids))})"
            args += list(copy_ids)
        query += " ORDER BY a.name,c.page,c.position,c.id"
        return [row[0] for row in db.execute(query, args)]

    @staticmethod
    def answered(card, view, shots, requests, undone):
        """A view shot in a series, or retaken for a recorded request."""
        if any(s["kind"] == SHOT_EVENT and s["view"] == view for s in shots):
            return True
        return any(
            r["view"] == view and r["run_id"] not in undone and not is_open(r, undone)
            for r in requests
        )

    @staticmethod
    def pending(card, shots):
        """The last shot whose new reading has not come back yet, else None."""
        last_shot = max(
            (i for i, s in enumerate(shots) if s["kind"] == SHOT_EVENT), default=None
        )
        if last_shot is None:
            return None
        if any(s["kind"] == REVIEW_EVENT for s in shots[last_shot + 1:]):
            return None
        return shots[last_shot]

    def stale(self, shot):
        """A shot left without a verdict past STALE_AFTER: its reading was lost."""
        try:
            taken = datetime.fromisoformat(shot["at"])
        except (KeyError, TypeError, ValueError):
            return True
        if taken.tzinfo is None:
            taken = taken.replace(tzinfo=UTC)
        return self.clock() - taken > STALE_AFTER

    @staticmethod
    def place(card):
        """Where the card is, and what it is, for a step or a list."""
        return {
            "copy_id": card["id"],
            "version": card["version"],
            "album_id": card["album_id"],
            "album": card.get("album") or "",
            "page": card["page"],
            "position": card["position"],
            "name": card["name"],
            "number": card["number"],
            "set_name": card["set_name"],
        }

    def queue(self, *, import_id=None, album=None, copy_ids=None, preset=None,
              series="requests", threshold_cents=1000):
        """The steps of a series: one card each, its views in the order of the hand.

        ``series="condition"`` (decision 0056, implied by a preset): the
        missing out-of-sleeve faces and the crease question, on every card in
        scope, whatever the agent asks.
        """
        if not (import_id or album or copy_ids or preset):
            raise ValueError("Choisissez un import, un album, des exemplaires ou un préréglage.")
        if series not in ("requests", "condition"):
            raise ValueError(f"Série inconnue : {series}.")
        with self.store.connect() as db:
            ids = self.scope(db, import_id=import_id, album=album, copy_ids=copy_ids,
                             preset=preset, threshold_cents=threshold_cents)
        if preset or series == "condition":
            return self.condition_queue(ids)
        report = self.review.run(
            apply=False, read=False, copy_ids=ids, threshold_cents=threshold_cents,
            trigger="closeup-queue",
        )
        asked = {item["copy_id"]: item["views"] for item in report["photo_requests"]}
        grids = self.grids()
        steps, handed, pending = [], [], []
        with self.store.connect() as db:
            _, undone = run_events(db)
            shots = shot_events(db, ids)
            for copy_id in ids:
                card = self.store.get(db, copy_id)
                place = self.place(card)
                waiting = self.pending(card, shots[copy_id])
                if waiting is not None:
                    pending.append({**place, "stale": self.stale(waiting)})
                    continue
                if copy_id not in asked:
                    continue
                requests = request_events(db, copy_id)
                views, again = [], []
                for want in asked[copy_id]:
                    if self.answered(card, want["view"], shots[copy_id], requests, undone):
                        again.append(want["reason"])
                    else:
                        views.append({
                            "view": want["view"],
                            "side": side_of(want["view"]),
                            "glint": want["view"] == "holo",
                            "reason": want["reason"],
                        })
                if again:
                    handed.append({
                        **place,
                        "reason": "La photo déjà reprise ne suffit pas : la carte reste en l’état. "
                        + " ".join(again),
                    })
                    continue
                views.sort(key=lambda v: STEP_ORDER[v["view"]])
                steps.append({
                    **place,
                    "crease": latest_crease(db, copy_id),
                    "grid": grids.get(card["album_id"], DEFAULT_GRID),
                    "has_photo": bool(card["photo"]),
                    "has_back": bool(card["back_photo"]),
                    "views": views,
                })
        return {
            "apply": review_apply(self.store),
            "series": "requests",
            "cards": len(ids),
            "steps": steps,
            "handed": handed,
            "pending": pending,
            # Lost readings, started again after the response (see the route).
            "resumed": [p["copy_id"] for p in pending if p["stale"]],
            "shots": sum(len(s["views"]) for s in steps),
        }

    def condition_queue(self, ids):
        """The condition series (decision 0056): what each card still lacks.

        A face already photographed out of sleeve is not asked again; a card
        with both faces out of sleeve and a crease answer is done. A card
        whose faces are done but whose crease is unanswered keeps a step
        without a photo, for the question alone.
        """
        grids = self.grids()
        steps, pending = [], []
        with self.store.connect() as db:
            shots = shot_events(db, ids)
            for copy_id in ids:
                card = self.store.get(db, copy_id)
                place = self.place(card)
                waiting = self.pending(card, shots[copy_id])
                if waiting is not None:
                    pending.append({**place, "stale": self.stale(waiting)})
                    continue
                faces = out_of_sleeve_faces(db, card)
                crease = latest_crease(db, copy_id)
                views = [
                    {"view": view, "side": view, "glint": False, "reason": reason}
                    for view, reason in CONDITION_VIEWS.items() if view not in faces
                ]
                if not views and crease is not None:
                    continue
                steps.append({
                    **place,
                    "crease": crease,
                    "grid": grids.get(card["album_id"], DEFAULT_GRID),
                    "has_photo": bool(card["photo"]),
                    "has_back": bool(card["back_photo"]),
                    "views": views,
                })
        return {
            "apply": review_apply(self.store),
            "series": "condition",
            "cards": len(ids),
            "steps": steps,
            "handed": [],
            "pending": pending,
            "resumed": [p["copy_id"] for p in pending if p["stale"]],
            "shots": sum(len(s["views"]) for s in steps),
        }

    def record_shot(self, copy_id, view, photo, actor, series="requests"):
        with self.store.connect(write=True) as db:
            self.store.event(
                db, copy_id, actor, SHOT_EVENT,
                "Prise de près en série : " + view,
                {}, {"view": view, "side": side_of(view), "photo": photo, "series": series},
            )

    def record_crease(self, copy_id, answer, actor):
        """The crease answer given in hand during the series (decision 0052).

        A crease or a dent on a condition confirmed better than LP unconfirms
        it: Cardmarket allows no bend from GD up, so the grade goes back to a
        person (decision 0056).
        """
        if answer not in CREASE_ANSWERS:
            raise ValueError("Réponse attendue : non, pli, enfoncement ou doute.")
        with self.store.connect(write=True) as db:
            card = self.store.get(db, copy_id)  # KeyError if unknown.
            self.store.event(
                db, copy_id, actor, CREASE_EVENT,
                "Pli observé en main : " + answer, {}, {"answer": answer},
            )
        if (
            answer in ("pli", "enfoncement")
            and card["condition_confirmed"]
            and card["condition"] in GRADES
            and GRADES.index(card["condition"]) < GRADES.index("LP")
        ):
            with self.store.connect() as db:
                version = self.store.get(db, copy_id)["version"]
            self.store.patch(
                copy_id, {"condition_confirmed": False}, version, actor,
                f"{answer.capitalize()} signalé en main : l’état confirmé "
                f"({card['condition']}) dépasse LP, à noter de nouveau (décisions 0052, 0056)",
            )

    def after_crease(self, copy_id, threshold_cents=1000):
        """Let the agent decide again with a crease answer, on the readings it has.

        Nothing is read and no verdict is logged: a shot still waiting for its
        reading keeps its place, and its own verdict will use the answer.
        """
        with self.guard:
            lock = self.locks[copy_id]
        with lock:
            with self.store.connect() as db:
                card = self.store.get(db, copy_id)
                if self.pending(card, shot_events(db, [copy_id])[copy_id]) is not None:
                    return None
            apply = review_apply(self.store)
            return self.review.run(
                apply=apply, read=False, copy_ids=[copy_id],
                threshold_cents=threshold_cents, trigger="crease",
            )

    def after_shot(self, copy_id, threshold_cents=1000):
        """Read the card on its new photos, then let the agent decide on it alone.

        It writes only when ``agent_review_apply`` is on; its verdict is logged
        either way. A failure is logged too, never raised.
        """
        with self.guard:
            lock = self.locks[copy_id]
        with lock:
            return self._after_shot(copy_id, threshold_cents)

    def _after_shot(self, copy_id, threshold_cents):
        apply = review_apply(self.store)
        try:
            errors = self.review.read_missing(copy_id, threshold_cents)
            report = self.review.run(
                apply=apply, read=False, copy_ids=[copy_id],
                threshold_cents=threshold_cents, trigger="closeup",
            )
        except Exception as error:  # noqa: BLE001 - Never in the person's way.
            errors, report = [type(error).__name__], None
        verdict = {"applied": apply, "errors": errors, "outcome": "error", "views": [],
                   "reason": ""}
        if report is not None:
            # Decision 0050: a partial confirmation still leaves the photo or
            # the « en l'état » to say.
            if report["confirmed"] and not report["confirmed"][0].get("partial"):
                verdict["outcome"] = "confirm"
            elif report["photo_requests"]:
                verdict["outcome"] = "photo"
                verdict["views"] = [v["view"] for v in report["photo_requests"][0]["views"]]
                verdict["reason"] = " ".join(
                    v["reason"] for v in report["photo_requests"][0]["views"])
            elif report["kept"] or report["skipped"]:
                # Decision 0049: what the photos do not settle stays as recorded.
                verdict["outcome"] = "keep"
                verdict["reason"] = (report["kept"] or report["skipped"])[0]["reason"]
            else:
                verdict["outcome"] = "none"
        with self.store.connect(write=True) as db:
            card = self.store.get(db, copy_id)
            self.store.event(
                db, copy_id, self.review.actor, REVIEW_EVENT,
                "Nouvelle lecture après une prise de près"
                + ("" if apply else " (simulation)"),
                {}, {**verdict, "photo": card["photo"] or "", "back_photo": card["back_photo"] or ""},
            )
        return verdict

    def results(self, *, import_id=None, album=None, copy_ids=None, preset=None):
        """The latest verdict after a series shot, per card, in binder order."""
        with self.store.connect() as db:
            ids = self.scope(db, import_id=import_id, album=album, copy_ids=copy_ids,
                             preset=preset, answered=True)
            shots = shot_events(db, ids)
            out = []
            for copy_id in ids:
                verdicts = [s for s in shots[copy_id] if s["kind"] == REVIEW_EVENT]
                if not verdicts and not shots[copy_id]:
                    continue
                card = self.store.get(db, copy_id)
                out.append({
                    "copy_id": copy_id,
                    "album": card.get("album") or "",
                    "page": card["page"],
                    "position": card["position"],
                    "name": card["name"],
                    "number": card["number"],
                    "shots": [s["view"] for s in shots[copy_id] if s["kind"] == SHOT_EVENT],
                    "verdict": verdicts[-1] if verdicts else None,
                })
        return out
