"""Storefront publications: a single card or a lot, each at one displayed price."""

import json
import re
import sqlite3
import uuid
from urllib.parse import quote, urlencode

from .inventory import Conflict, now
from .pricing import (
    FLOOR_CENTS,
    display_price,
    euros,
    lot_floor_cents,
    lot_max_margin,
    round_up_tenth,
)

# What the management screens show of each published copy.
ITEM_FIELDS = (
    "id",
    "name",
    "set_name",
    "number",
    "language",
    "condition",
    "finish",
    "stamp",
    "stock_state",
    "deleted_at",
    "photo",
)


def positive_cents(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def reference_cents(card):
    """Positive reference price of a copy for its floor, or 0 when none is known.

    With a variant to check, the lowest quote among the possible variants and
    the stored reference sets the floor, never none: a card worth 100 € in
    any variant is not sold for 0,50 € (decision 0026).
    """
    valuation = card.get("valuation") or {}
    if valuation.get("price_variant_issue"):
        quotes = [positive_cents(card.get("reference_cents"))] + [
            positive_cents(h.get("trend_cents")) for h in valuation.get("hypotheses") or []
        ]
        return min((q for q in quotes if q), default=0)
    for value in (
        card.get("reference_cents"),
        valuation.get("trend_cents"),
        valuation.get("prudent_cents"),
    ):
        if positive_cents(value):
            return value
    return 0


# Accounts that publish without a person behind each click (decision 0030).
LOTS_ACTOR = "pokeprice-lots"
NO_REFERENCE_FOR_AGENT = (
    "Sans prix de référence, un agent ne la publie pas seule : mettez-la dans un "
    "lot avec des cartes cotées, ou relevez d’abord son prix."
)


def single_floor_cents(reference, margin):
    """Floor of one copy alone: its reference less the margin, never under 0,50 €."""
    return max(FLOOR_CENTS, lot_floor_cents(reference, margin)) if reference else FLOOR_CENTS


def is_agent(actor):
    return actor.startswith("agent:") or actor == LOTS_ACTOR


def agent_lot_refusal(card):
    """Why an agent may not put this copy in a lot, or "" when it may.

    An offered bulk energy has no reference to protect (decision 0041); any
    other copy needs a confirmed identity, a stored reference and no pending
    review. People publishing from the management app are not held to it.
    """
    valuation = card.get("valuation") or {}
    if card.get("identification_status") != "confirmed":
        return "identité à confirmer : un agent ne la met pas en lot."
    if valuation.get("bulk"):
        return ""
    if not positive_cents(card.get("reference_cents")):
        return "carte sans cote : un agent ne la met pas en lot."
    if valuation.get("needs_review"):
        return "carte à examiner : un agent ne la met pas en lot."
    return ""


class FloorRefusal(ValueError):
    """A price under the anti-undercut floor, with what a waiver request needs.

    ``request_id`` is the waiver request recorded for an agent, or None.
    """

    def __init__(self, message, details):
        super().__init__(message)
        self.details = details
        self.request_id = None


class Listings:
    def __init__(self, store):
        self.store = store

    def refuse(self, message, copy_ids, refs, price_cents, floor, margin, actor, *, lot=False, title="", reason=""):
        error = FloorRefusal(
            message,
            {
                "copy_ids": list(copy_ids),
                "lot": lot,
                "title": title.strip(),
                "price_cents": price_cents,
                "floor_cents": floor,
                "references": [{"copy_id": c, "reference_cents": refs[c]} for c in copy_ids],
                "total_reference_cents": sum(refs.values()),
                "margin": margin,
                "refusal": message,
                "reason": reason.strip() or message,
            },
        )
        if is_agent(actor):
            from .floor_requests import record

            error.request_id = record(self.store, error.details, actor)
        raise error

    def cards(self, copy_ids=None):
        """Copies with their valuation, as the collection listing computes it."""
        rows = self.store.listing(limit=10**9, copy_ids=copy_ids)["items"]
        return {r["id"]: r for r in rows}

    def proposal(self, copy_id):
        card = self.cards([copy_id]).get(copy_id)
        if card is None:
            with self.store.connect() as db:
                card = self.store.get(db, copy_id)  # deleted: no valuation needed
            result = display_price(card, {})
            result["floor_cents"] = FLOOR_CENTS
            return result
        result = display_price(card, card["valuation"])
        ref = reference_cents(card)
        result["floor_cents"] = single_floor_cents(ref, lot_max_margin(self.store))
        return result

    @staticmethod
    def active(db, copy_id):
        row = db.execute(
            "SELECT l.* FROM listings l JOIN listing_items i ON i.listing_id=l.id "
            "WHERE i.copy_id=? AND i.active=1",
            (copy_id,),
        ).fetchone()
        return dict(row) if row else None

    def event(self, db, copy_id, actor, kind, reason, before, after):
        db.execute(
            "INSERT INTO events(copy_id,actor,kind,reason,before_json,after_json,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                copy_id,
                actor,
                kind,
                reason,
                json.dumps(before or {}, ensure_ascii=False),
                json.dumps(after or {}, ensure_ascii=False),
                now(),
            ),
        )

    def publish(
        self, copy_ids, actor, *, price_cents=None, title="", lot=False,
        price_mode="manual", price_source="Prix fixé à la main",
        waiver_by="", reason="", cards=None,
    ):
        """Publish one copy, or several copies as one lot at a single price.

        A copy alone takes its computed price unless a manual price is given; a lot
        always needs an explicit price, and the floor applies to the lot as a whole.

        Below the anti-undercut floor the refusal is a ``FloorRefusal``; from an
        agent it also records a waiver request for a human (decision 0030).
        ``waiver_by`` names the account that granted one: only the absolute
        floor of 0,50 € still applies.
        ``cards`` are these copies as ``cards()`` returns them, already read in the
        caller's write transaction: the caller vouches that nothing changed since.
        """
        if not copy_ids or len(copy_ids) != len(set(copy_ids)):
            raise ValueError("Sélectionnez des exemplaires distincts.")
        if lot and len(copy_ids) < 2:
            raise ValueError("Un lot réunit au moins deux exemplaires.")
        if len(copy_ids) > 1 and not lot:
            raise ValueError("Plusieurs exemplaires : publiez-les en lot, ou un par un.")
        if lot and price_cents is None:
            raise ValueError("Fixez le prix du lot.")
        if cards is None:
            cards = self.cards(copy_ids)
        # An imposed price keeps its origin, e.g. a trend to review later.
        override = (
            {"amount_cents": price_cents, "mode": price_mode, "source": price_source}
            if price_cents is not None
            else None
        )
        proposals = {}
        for copy_id in copy_ids:
            card = cards.get(copy_id)
            if card is None:
                raise Conflict("Un exemplaire a été supprimé de la collection.")
            proposals[copy_id] = display_price(
                card,
                card["valuation"],
                # The floor of a lot or manual price is checked below with its reference.
                {**override, "amount_cents": max(price_cents, FLOOR_CENTS)}
                if override
                else None,
            )
            if not proposals[copy_id]["publishable"]:
                raise ValueError(
                    f"{card['name']} : " + " ".join(proposals[copy_id]["reasons"])
                )
        agent = is_agent(actor)
        refs = {c: reference_cents(cards[c]) for c in copy_ids}
        total_ref = sum(refs.values())
        if agent and not total_ref:
            # Decision 0030: with no reference, nothing tells an agent the price is fair.
            raise ValueError(
                (f"{cards[copy_ids[0]]['name']} : " if not lot else "")
                + NO_REFERENCE_FOR_AGENT
            )
        if agent and lot:
            # Defense in depth: whoever calls, an agent never puts an unchecked card in a lot.
            for copy_id in copy_ids:
                refused = agent_lot_refusal(cards[copy_id])
                if refused:
                    raise ValueError(f"{cards[copy_id]['name']} : {refused}")
        margin = lot_max_margin(self.store)
        asked = price_cents
        if asked is None and agent:
            # A computed price is checked too when an agent publishes.
            asked = proposals[copy_ids[0]]["price_cents"]
        if lot:
            unrated = sum(r == 0 for r in refs.values())
            floor = max(FLOOR_CENTS, lot_floor_cents(total_ref, margin))
            if price_cents < FLOOR_CENTS or (price_cents < floor and not waiver_by):
                if not total_ref:
                    raise ValueError(
                        f"Un lot se vend au moins {euros(FLOOR_CENTS / 100)} (aucune carte du lot n’a de référence)."
                    )
                if price_cents < FLOOR_CENTS:  # No waiver under the absolute floor.
                    raise ValueError(
                        f"Prix du lot {euros(price_cents / 100)} sous le plancher absolu de "
                        f"{euros(FLOOR_CENTS / 100)} (plancher anti-bradage : {euros(floor / 100)})."
                    )
                note = f", dont {unrated} sans référence" if unrated else ""
                self.refuse(
                    f"Prix du lot {euros(price_cents / 100)} sous le plancher anti-bradage de "
                    f"{euros(floor / 100)} (somme des références {euros(total_ref / 100)} moins {margin} %{note}).",
                    copy_ids, refs, price_cents, floor, margin, actor, lot=True, title=title, reason=reason,
                )
        elif asked is not None:
            card = cards[copy_ids[0]]
            ref = refs[copy_ids[0]]
            floor = single_floor_cents(ref, margin)
            if asked < FLOOR_CENTS or (asked < floor and not waiver_by):
                if not ref:
                    raise ValueError(
                        f"{card['name']} : Sous le plancher de {euros(FLOOR_CENTS / 100)} "
                        f"({euros(asked / 100)}, carte sans référence) : à mettre dans un lot ou à offrir."
                    )
                if asked < FLOOR_CENTS:
                    raise ValueError(
                        f"{card['name']} : Prix {euros(asked / 100)} sous le plancher absolu de "
                        f"{euros(FLOOR_CENTS / 100)} (plancher anti-bradage : {euros(floor / 100)})."
                    )
                self.refuse(
                    f"{card['name']} : Prix {euros(asked / 100)} sous le plancher anti-bradage de "
                    f"{euros(floor / 100)} (référence {euros(ref / 100)} moins {margin} %).",
                    copy_ids, refs, asked, floor, margin, actor, title=title, reason=reason,
                )
            if price_cents is not None:
                proposals[copy_ids[0]]["price_cents"] = price_cents
        if waiver_by:
            price_source = f"Dérogation accordée par {waiver_by}"
            if not lot:
                proposals[copy_ids[0]]["source"] = price_source
        chosen = proposals[copy_ids[0]] if not lot else {
            "price_cents": price_cents,
            "mode": price_mode,
            "source": price_source,
            "date": now(),
        }
        timestamp = now()
        trace = f" (dérogation accordée par {waiver_by})" if waiver_by else ""
        with self.store.connect(write=True) as db:
            # The floor above was checked with a margin read before this transaction:
            # if the administration changed it since, nothing is written on the old one.
            if lot_max_margin(db) != margin:
                raise Conflict(
                    "La marge du plancher anti-bradage a changé entre-temps : recommencez la publication."
                )
            for copy_id in copy_ids:
                card = self.store.get(db, copy_id)
                if card["deleted_at"] or card["stock_state"] != "available":
                    raise Conflict("Un exemplaire a été réservé, vendu ou supprimé entre-temps.")
            current = self.active(db, copy_ids[0]) if not lot else None
            if current and db.execute(
                "SELECT COUNT(*) FROM listing_items WHERE listing_id=? AND active=1",
                (current["id"],),
            ).fetchone()[0] == 1:
                # Publishing a card again only updates the price of its publication.
                changes = {
                    "price_cents": chosen["price_cents"],
                    "price_mode": chosen["mode"],
                    "price_source": chosen["source"],
                    "price_date": chosen["date"] or "",
                }
                db.execute(
                    "UPDATE listings SET price_cents=?,price_mode=?,price_source=?,price_date=?,"
                    "updated_at=?,version=version+1 WHERE id=?",
                    (*changes.values(), timestamp, current["id"]),
                )
                self.event(db, copy_ids[0], actor, "listing", "Prix de vitrine mis à jour" + trace, current, changes)
                return self.get(db, current["id"])
            listing = {
                "id": str(uuid.uuid4()),
                "title": title.strip(),
                "state": "online",
                "price_cents": chosen["price_cents"],
                "price_mode": chosen["mode"],
                "price_source": chosen["source"],
                "price_date": chosen["date"] or "",
                "published_at": timestamp,
                "published_by": actor,
                "updated_at": timestamp,
            }
            db.execute(
                "INSERT INTO listings(" + ",".join(listing) + ") VALUES("
                + ",".join("?" for _ in listing) + ")",
                list(listing.values()),
            )
            try:
                db.executemany(
                    "INSERT INTO listing_items(listing_id,copy_id) VALUES(?,?)",
                    [(listing["id"], c) for c in copy_ids],
                )
            except sqlite3.IntegrityError:
                raise Conflict("Un exemplaire est déjà publié : retirez d’abord sa publication.")
            for copy_id in copy_ids:
                self.event(
                    db, copy_id, actor, "listing",
                    ("Publication en lot dans la vitrine" if lot else "Publication dans la vitrine") + trace,
                    {}, listing,
                )
            return self.get(db, listing["id"])

    def reprice(self, listing_id, version, price_cents, actor, reason, source="Prix fixé à la main"):
        """Change the price of an online publication, a lot included, without republishing it."""
        if price_cents < FLOOR_CENTS:
            raise ValueError(f"Une publication se vend au moins {euros(FLOOR_CENTS / 100)}.")
        with self.store.connect(write=True) as db:
            before = db.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
            if not before:
                raise KeyError("Publication introuvable.")
            if before["version"] != version:
                raise Conflict("La publication a changé. Rechargez-la avant de changer son prix.")
            if before["state"] != "online":
                raise Conflict("Cette publication est retirée.")
            changes = {
                "price_cents": price_cents,
                "price_mode": "manual",
                "price_source": source,
                "price_date": now(),
            }
            db.execute(
                "UPDATE listings SET price_cents=?,price_mode=?,price_source=?,price_date=?,"
                "updated_at=?,version=version+1 WHERE id=?",
                (*changes.values(), now(), listing_id),
            )
            for (copy_id,) in db.execute(
                "SELECT copy_id FROM listing_items WHERE listing_id=? AND active=1", (listing_id,)
            ).fetchall():
                self.event(db, copy_id, actor, "listing", reason, dict(before), changes)
            return self.get(db, listing_id)

    def unpublish(self, listing_id, version, actor, reason):
        if not reason.strip():
            raise ValueError("Précisez le motif.")
        with self.store.connect(write=True) as db:
            before = db.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
            if not before:
                raise KeyError("Publication introuvable.")
            if before["version"] != version:
                raise Conflict("La publication a changé. Rechargez-la avant de la retirer.")
            if before["state"] == "offline":
                raise Conflict("Cette publication est déjà retirée.")
            copies = [
                r[0]
                for r in db.execute(
                    "SELECT copy_id FROM listing_items WHERE listing_id=? AND active=1", (listing_id,)
                )
            ]
            db.execute(
                "UPDATE listings SET state='offline',updated_at=?,version=version+1 WHERE id=?",
                (now(), listing_id),
            )
            db.execute("UPDATE listing_items SET active=0 WHERE listing_id=?", (listing_id,))
            for copy_id in copies:
                self.event(db, copy_id, actor, "unlisting", reason, dict(before), {"state": "offline"})
            return self.get(db, listing_id)

    def get(self, db, listing_id):
        row = db.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
        if not row:
            raise KeyError("Publication introuvable.")
        listing = dict(row)
        items = []
        for (copy_id,) in db.execute(
            "SELECT copy_id FROM listing_items WHERE listing_id=? ORDER BY rowid", (listing_id,)
        ):
            card = self.store.get(db, copy_id)
            items.append({k: card[k] for k in ITEM_FIELDS})
        listing["items"] = items
        # Reserved, sold or deleted copies take the publication out of the storefront.
        listing["available"] = listing["state"] == "online" and all(
            i["stock_state"] == "available" and not i["deleted_at"] for i in items
        )
        return listing

    def all(self, state="online"):
        with self.store.connect() as db:
            listings = [
                self.get(db, r[0])
                for r in db.execute(
                    "SELECT id FROM listings WHERE (?='' OR state=?) ORDER BY published_at DESC",
                    (state, state),
                )
            ]
        trend_items = [
            l["items"][0]["id"] for l in listings if l["price_mode"] == "trend" and len(l["items"]) == 1
        ]
        cards = self.cards(trend_items) if trend_items else {}
        for listing in listings:
            listing["drift"] = None
            card = cards.get(listing["items"][0]["id"]) if listing["items"] else None
            if card and listing["price_mode"] == "trend":
                current = card["valuation"].get("trend_cents")
                # A newer reading never changes the displayed price by itself.
                if current is not None and round_up_tenth(current) != listing["price_cents"]:
                    listing["drift"] = {
                        "current_cents": round_up_tenth(current),
                        "price_date": card.get("price_date") or "",
                    }
        return listings


# The storefront shows only these fields, built one by one: nothing private
# (notes, provenance, history, album place, copy ids, raw prices) can leak.
# Codes only: the storefront's dictionaries name them (docs/decisions/0020).
FINISHES = ("non_holo", "holo", "holo_border", "reverse", "special")
CONDITIONS = ("MT", "NM", "NM/EX", "EX", "GD", "LP", "PL", "PO")


def public_condition(card):
    """Only an explicitly confirmed, nonempty grade is public."""
    return (card["condition"] or None) if card["condition_confirmed"] else None


def offered_energy(card):
    """A confirmed basic Energy without a cote: a gift in a lot (decisions 0015, 0041)."""
    from .energy_gate import basic_energy

    return (
        not card["reference_cents"]
        and card["identification_status"] == "confirmed"
        and bool(basic_energy(card["name"] or "")[0])
    )


def public_item(index, card):
    return {
        "index": index,
        "name": card["name"],
        "set_name": card["set_name"],
        "number": card["number"],
        "language": card["language"],
        # An estimated condition is never shown as a fact.
        "condition": public_condition(card),
        "finish": card["finish"] if card["finish"] in FINISHES else None,
        "stamp": card["stamp"] if card["stamp_state"] == "present" else None,
        "distribution": (
            card["distribution"] if card["distribution_state"] == "present" else None
        ),
        "photos": [
            side for side, key in (("front", "photo"), ("back", "back_photo")) if card[key]
        ],
    }


def one_slip(a, b):
    """True when b is a with one letter added, removed, changed or swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return a == b
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1 :] == b[i + 1 :] or (a[i : i + 2] == b[i : i + 2][::-1] and a[i + 2 :] == b[i + 2 :])
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    return longer[i + 1 :] == shorter[i:]


def near(term, text):
    """A search term found as is, or within one slip of a word for terms of five letters or more."""
    if term in text:
        return True
    return len(term) >= 5 and any(one_slip(term, word) for word in re.findall(r"\w+", text))


class Storefront:
    """Read-only view of online publications whose copies are all available."""

    def __init__(self, store):
        self.store = store
        from .public_media import PublicMedia

        self.media = PublicMedia(store.root)

    def rows(self, db, listing_id=None):
        rows = db.execute(
            "SELECT l.id,l.title,l.price_cents,l.price_date,l.published_at FROM listings l "
            "WHERE l.state='online' AND (? IS NULL OR l.id=?) AND NOT EXISTS ("
            " SELECT 1 FROM listing_items i JOIN copies c ON c.id=i.copy_id"
            " WHERE i.listing_id=l.id AND i.active=1"
            " AND (c.stock_state!='available' OR c.deleted_at!=''))",
            (listing_id, listing_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def cards(self, db, listing_id):
        return [
            dict(r)
            for r in db.execute(
                "SELECT c.* FROM listing_items i JOIN copies c ON c.id=i.copy_id "
                "WHERE i.listing_id=? AND i.active=1 ORDER BY i.rowid",
                (listing_id,),
            )
        ]

    def public(self, row, cards):
        items = []
        for index, card in enumerate(cards):
            item = public_item(index, card)
            item["media"] = {}
            for side, field in (("front", "photo"), ("back", "back_photo")):
                if not card[field]:
                    continue
                try:
                    description = self.media.describe(self.store.photos / card[field])
                except (OSError, ValueError):
                    # A missing/broken file must not hide the whole catalogue.
                    continue
                variants = []
                for variant in description["variants"]:
                    formats = ("jpeg",) if variant["size"] == "thumb" else variant.get("formats", self.media.formats)
                    for format in formats:
                        query = urlencode({"item": index, "side": side, "size": variant["size"], "format": format})
                        variants.append({
                            "size": variant["size"], "width": variant["width"],
                            "height": variant["height"], "format": format,
                            "url": f"/api/public/listings/{quote(row['id'], safe='')}/photo?{query}",
                        })
                item["media"][side] = {
                    "width": description["width"], "height": description["height"],
                    "variants": variants,
                }
            # In a lot, an offered Energy is a gift: told apart, and shown last (0041).
            if len(cards) > 1 and offered_energy(card):
                item["offered"] = True
            items.append(item)
        items.sort(key=lambda item: bool(item.get("offered")))
        return {
            "id": row["id"],
            "title": row["title"],
            "price_cents": row["price_cents"],
            "price_date": (row["price_date"] or row["published_at"])[:10],
            "items": items,
        }

    def search(
        self, query="", language="", max_cents=None, sort="recent", limit=48, offset=0,
        *, extension="", finish="", condition="", kind="",
    ):
        """Filter all available publications before sorting and pagination."""
        from .inventory import normalized

        terms = normalized(query).split()
        with self.store.connect() as db:
            rows = [
                dict(r)
                for r in db.execute(
                    "SELECT l.id,l.title,l.price_cents,l.price_date,l.published_at FROM listings l "
                    "WHERE l.state='online' AND NOT EXISTS ("
                    " SELECT 1 FROM listing_items i JOIN copies c ON c.id=i.copy_id"
                    " WHERE i.listing_id=l.id AND i.active=1"
                    " AND (c.stock_state!='available' OR c.deleted_at!=''))"
                )
            ]
            cards = {}
            for row in db.execute(
                "SELECT i.listing_id, c.* FROM listing_items i JOIN copies c ON c.id=i.copy_id "
                "JOIN listings l ON l.id=i.listing_id WHERE i.active=1 AND l.state='online' "
                "ORDER BY i.rowid"
            ):
                card = dict(row)
                cards.setdefault(card.pop("listing_id"), []).append(card)
            # Visitors search in their own language: Eevee finds Évoli.
            names = dict(
                db.execute(
                    "SELECT catalog_id, group_concat(name, ' ') FROM catalog_names GROUP BY catalog_id"
                ).fetchall()
            )
        # Facets describe all available publications, not just the current page.
        on_sale = [c for row in rows for c in cards.get(row["id"], [])]
        languages = sorted({c["language"] for c in on_sale} - {""})
        extensions = sorted({c["set_name"] for c in on_sale} - {""}, key=normalized)
        finishes = [key for key in FINISHES if any(c["finish"] == key for c in on_sale)]
        public_grades = {public_condition(c) for c in on_sale}
        conditions = [grade for grade in CONDITIONS if grade in public_grades]
        if None in public_grades:
            conditions.append("unknown")
        candidates = []
        for row in rows:
            items = cards.get(row["id"], [])
            if not items:
                continue
            if kind and (kind == "lot") != (len(items) > 1):
                continue
            # A lot must contain a card satisfying all card-level criteria.
            # Its price and contents remain those of the whole publication.
            if not any(
                (not language or c["language"] == language)
                and (not extension or c["set_name"] == extension)
                and (not finish or c["finish"] == finish)
                and (not condition or (public_condition(c) is None if condition == "unknown" else public_condition(c) == condition))
                for c in items
            ):
                continue
            if max_cents is not None and row["price_cents"] > max_cents:
                continue
            text = normalized(
                " ".join(
                    f"{c['name']} {names.get(c['catalog_id'], '')} {c['set_name']} {c['number']}"
                    for c in items
                )
                + " "
                + row["title"]
            )
            candidates.append((row, items, text))
        approximate = False
        matching = [p for p in candidates if all(t in p[2] for t in terms)]
        if terms and not matching:
            # One slip of the keyboard is forgiven, and the page says so.
            matching = [p for p in candidates if all(near(t, p[2]) for t in terms)]
            approximate = bool(matching)
        # A bulk publication takes minutes: within one day the name, then the id,
        # set the order, so it reads naturally and pages never overlap.
        matching.sort(key=lambda p: (normalized(p[0]["title"] or p[1][0]["name"]), p[0]["id"]))
        if sort != "name":
            matching.sort(key=lambda p: p[0]["published_at"][:10], reverse=True)
        if sort in ("price", "price_desc"):
            matching.sort(key=lambda p: p[0]["price_cents"], reverse=sort == "price_desc")
        result = {
            # Decode photo dimensions only for the returned page, never the whole catalogue.
            "items": [self.public(row, items) for row, items, _ in matching[offset : offset + limit]],
            "total": len(matching),
            "languages": languages, "extensions": extensions, "finishes": finishes,
            "conditions": conditions,
        }
        if approximate:
            result["approximate"] = True
        return result

    def get(self, listing_id):
        with self.store.connect() as db:
            rows = self.rows(db, listing_id)
            if not rows:
                raise KeyError("Carte absente de la vitrine.")
            return self.public(rows[0], self.cards(db, listing_id))

    def photo(self, listing_id, index, side, size):
        with self.store.connect() as db:
            if not self.rows(db, listing_id):
                raise KeyError("Carte absente de la vitrine.")
            cards = self.cards(db, listing_id)
        if not 0 <= index < len(cards):
            raise KeyError("Photo absente.")
        name = cards[index]["photo" if side == "front" else "back_photo"]
        if not name:
            raise KeyError("Photo absente.")
        return self.store.thumbnail(name) if size == "thumb" else self.store.photos / name
