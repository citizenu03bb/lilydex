"""Erasing closed requests one by one, the client's account kept."""

import json
import sys

import pytest
from basket_helpers import accepted_prices
from test_privacy import accepted_request, dump
from test_reservations import activate, client_of, shop, signup  # noqa: F401

from pokeprice import manage
from pokeprice.inventory import Store
from pokeprice.inventory_backup import backup
from pokeprice.privacy import Privacy, erasure_log, parse_erasures, read_erasures


def ask(client, store, listing):
    return client.post("/api/me/requests", json={
        "listing_ids": [listing["id"]], "expected_prices": accepted_prices(store, [listing["id"]]),
        "message": "Test de la vitrine",
    }).json()


def outbox(store, request_id):
    with store.connect(write=True) as db:
        db.execute("INSERT INTO notifications(id,request_id,kind,channel,due_at) VALUES(?,?,?,?,?)",
                   (request_id + "-new", request_id, "new", "webpush", "2026-01-01T00:00:00+00:00"))


def journal_lines(store):
    return [json.loads(line) for line in erasure_log(store.root).read_text().splitlines()]


def test_closed_requests_go_and_the_account_stays(shop):
    admin, store, listings = shop
    me, accepted, sale_id = accepted_request(admin, store, listings)
    sale = next(s for s in admin.get("/api/sales").json() if s["id"] == sale_id)
    store.update_sale(sale_id, {"status": "cancelled"}, sale["version"], "pat", "Annulation")
    cancelled = ask(me, store, listings[1])
    me.post(f"/api/me/requests/{cancelled['id']}/cancel", json={"expected_version": 1})
    waiting = ask(me, store, listings[2])
    for request_id in (accepted["id"], cancelled["id"], waiting["id"]):
        outbox(store, request_id)

    result = Privacy(store).forget_requests([accepted["id"], cancelled["id"]])

    assert result == {"requests": 2, "lots": 1}
    assert [r["id"] for r in me.get("/api/me/requests").json()] == [waiting["id"]]
    assert me.get("/api/me").status_code == 200  # same session, same account
    sale = next(s for s in admin.get("/api/sales").json() if s["id"] == sale_id)
    assert sale["status"] == "cancelled" and sale["title"] == "Vitrine · client effacé"
    with store.connect() as db:
        assert [r[0] for r in db.execute("SELECT request_id FROM notifications")] == [waiting["id"]]
        assert "Sacha Ketchum" not in json.dumps(
            [dict(r) for r in db.execute("SELECT * FROM sale_events WHERE sale_id=?", (sale_id,))],
            ensure_ascii=False)
    log = journal_lines(store)
    assert [(e["kind"], e["phase"]) for e in log] == [("requests", "intent"), ("requests", "done")]
    assert all("user_id" not in e for e in log)  # older code rejects the journal, never erases the account
    assert log[0]["request_ids"] == [accepted["id"], cancelled["id"]]
    assert "sacha" not in erasure_log(store.root).read_text().lower()


@pytest.mark.parametrize("case", ["waiting", "reserved lot", "unknown", "empty"])
def test_nothing_is_erased_unless_every_request_is_closed(shop, case):
    admin, store, listings = shop
    me, accepted, _ = accepted_request(admin, store, listings)
    refused = ask(me, store, listings[1])
    admin.post(f"/api/requests/{refused['id']}/refuse",
               json={"expected_version": refused["version"], "reason": "Test"})
    other = {"waiting": ask(me, store, listings[2])["id"], "reserved lot": accepted["id"],
             "unknown": "inconnue", "empty": " "}[case]
    before = dump(store)

    with pytest.raises(KeyError if case == "unknown" else ValueError):
        Privacy(store).forget_requests([] if case == "empty" else [refused["id"], other])

    assert dump(store) == before
    assert not erasure_log(store.root).exists() or erasure_log(store.root).read_text() == ""


def test_a_waiting_request_past_its_expiry_counts_as_closed(shop):
    admin, store, listings = shop
    signup(store, "client@example.org")
    activate(admin, "client@example.org")
    late = ask(client_of(store, "client@example.org"), store, listings[0])
    with store.connect(write=True) as db:
        db.execute("UPDATE requests SET expires_at='2000-01-01T00:00:00+00:00' WHERE id=?", (late["id"],))
    assert Privacy(store).forget_requests([late["id"]]) == {"requests": 1, "lots": 0}


def test_cli_erasure_is_replayed_by_a_restore_and_the_account_stays(shop, tmp_path, monkeypatch, capsys):
    admin, store, listings = shop
    me, _, _ = accepted_request(admin, store, listings)
    refused = ask(me, store, listings[1])
    admin.post(f"/api/requests/{refused['id']}/refuse",
               json={"expected_version": refused["version"], "reason": "Test"})
    archive = tmp_path / "avant.zip"
    backup(store, archive)
    monkeypatch.setattr(sys, "argv", ["manage", "--data", str(store.root), "forget-requests", refused["id"]])
    manage.main()
    assert json.loads(capsys.readouterr().out) == {"requests": 1, "lots": 0}

    restored = store.root.parent / "restauree"
    monkeypatch.setattr(sys, "argv", ["manage", "--data", str(restored), "restore", str(archive)])
    manage.main()
    assert json.loads(capsys.readouterr().out)["erasures"] == {"replayed": 0, "requests": 1}
    with Store(restored).connect() as db:
        assert db.execute("SELECT 1 FROM requests WHERE id=?", (refused["id"],)).fetchone() is None
        assert db.execute("SELECT 1 FROM users WHERE email='sacha@example.org'").fetchone()
        assert db.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1  # the open one stays


def test_an_interrupted_erasure_keeps_its_intent_for_restore(shop, tmp_path, monkeypatch):
    admin, store, listings = shop
    me, _, _ = accepted_request(admin, store, listings)
    refused = ask(me, store, listings[1])
    admin.post(f"/api/requests/{refused['id']}/refuse",
               json={"expected_version": refused["version"], "reason": "Test"})
    archive = tmp_path / "avant.zip"
    backup(store, archive)
    erase = Privacy.erase_requests

    def interrupted(self, db, request_ids, secrets=()):
        erase(self, db, request_ids, secrets)
        raise RuntimeError("Arrêt avant validation")

    with monkeypatch.context() as patch:
        patch.setattr(Privacy, "erase_requests", interrupted)
        with pytest.raises(RuntimeError):
            Privacy(store).forget_requests([refused["id"]])
    with store.connect() as db:
        assert db.execute("SELECT 1 FROM requests WHERE id=?", (refused["id"],)).fetchone()
    journal = read_erasures(erasure_log(store.root))
    assert journal["incomplete"] == 1 and journal["standalone_requests"] == [refused["id"]]
    assert Privacy(store).replay(journal) == {"replayed": 0, "requests": 1, "incomplete": 1}


def encode(rows):
    return ("\n".join(json.dumps(row) for row in rows) + "\n").encode()


REQUESTS = {"kind": "requests", "request_ids": ["a", "b"], "phase": "intent", "operation": "op"}


def test_request_entries_are_parsed_in_order_beside_account_entries():
    rows = [{"user_id": "client"}, REQUESTS, {**REQUESTS, "phase": "done"},
            {**REQUESTS, "request_ids": ["c", "a"], "operation": "op2"}]
    journal = parse_erasures(encode(rows))
    assert journal["users"] == {"client"}
    assert journal["standalone_requests"] == ["a", "b", "c"]
    assert journal["incomplete"] == 1


@pytest.mark.parametrize("entry", [
    {**REQUESTS, "user_id": "client"},
    {**REQUESTS, "kind": "autre"},
    {**REQUESTS, "request_ids": []},
    {**REQUESTS, "request_ids": ["a", "a"]},
    {**REQUESTS, "request_ids": "a"},
    {key: value for key, value in REQUESTS.items() if key != "phase"},
    {key: value for key, value in REQUESTS.items() if key != "operation"},
    {**REQUESTS, "phase": "done"},
])
def test_malformed_request_entries_fail_closed(entry):
    with pytest.raises(ValueError):
        parse_erasures(encode([entry]))


def test_the_nightly_purge_takes_the_notifications_of_old_closed_requests(shop):
    admin, store, listings = shop
    signup(store, "client@example.org")
    activate(admin, "client@example.org")
    me = client_of(store, "client@example.org")
    old = ask(me, store, listings[0])
    me.post(f"/api/me/requests/{old['id']}/cancel", json={"expected_version": 1})
    outbox(store, old["id"])
    with store.connect(write=True) as db:
        db.execute("UPDATE requests SET updated_at='2000-01-01T00:00:00+00:00' WHERE id=?", (old["id"],))
    assert Privacy(store).purge()["requests"] == 1
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 0
