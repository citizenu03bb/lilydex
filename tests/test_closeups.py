"""Close-up shots in series (decision 0048): the queue, the shot, the new reading."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from test_agent_review import (
    Stakes,
    card_of,
    imported,
    make_app,
    open_condition,
    open_gate,
)
from test_condition_assessment import picture
from test_verification import reading

from pokeprice.closeups import STALE_AFTER

# An original holo with a reverse print and no matte one: a holo artwork is
# settled from the face (decision 0053), a matte one may still be the reverse.
HOLO_WITH_REVERSE = {
    "catalog_id": "swsh7-077",
    "variants": {"holo": True, "normal": False, "reverse": True},
    "raw": {"tcgplayer": {"holofoil": {"market": 1.5}, "reverse-holofoil": {"market": 2.0}}},
}


PASSWORD = "Collection-test-2026!"


@pytest.fixture
def env(tmp_path):
    app, readers = make_app(tmp_path)
    with TestClient(app) as client:
        client.post("/api/setup", json={"username": "pat", "password": PASSWORD})
        client.post("/api/albums", json={"name": "Test"})
        stakes = Stakes()
        app.state.agent_review.inputs = stakes
        yield client, app.state.closeups, readers, stakes


def checked(client, card):
    """The import's own checks on the copy, as the worker runs them."""
    state = client.app.state
    review = state.agent_review
    state.variant_checks.evaluate_new_copy(
        card["id"], "pat", lambda copy_id: review.inputs(copy_id, 1000))
    state.edition_checks.evaluate_new_copy(card["id"], "pat")
    state.conditions.evaluate(card["id"], card_of(client, card)["version"], "pat")
    return card_of(client, card)


def shoot(client, card, view, color=(90, 40, 160), version=None, series="requests"):
    version = version or card_of(client, card)["version"]
    return client.put(
        f"/api/closeups/{card['id']}/shot?version={version}&view={view}&series={series}",
        content=picture(color), headers={"Content-Type": "image/jpeg"},
    )


def queue(client, **scope):
    response = client.post("/api/closeups/queue", json=scope)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def binder(env):
    """Two imported cards: pocket 2 a possible reverse, pocket 1 corners unreadable."""
    client, closeups, readers, stakes = env
    reverse = imported(client, position=2)
    stakes.snapshot = HOLO_WITH_REVERSE
    readers["finish"].result = reading(artwork="matte")
    checked(client, reverse)
    corners = imported(client, position=1, color=(10, 200, 30))
    ver = card_of(client, corners)["version"]
    assert client.put(
        f"/api/copies/{corners['id']}/photo?version={ver}&side=front&out_of_sleeve=true",
        content=picture((10, 200, 30)),
    ).status_code == 200
    readers["finish"].result = reading()
    readers["condition"].quality = "limited"
    checked(client, corners)
    readers["condition"].quality = "adequate"
    return {"reverse": reverse, "corners": corners}


def history(client, card, kind):
    return [e for e in card_of(client, card)["history"] if e["kind"] == kind]


def test_the_queue_follows_the_binder_and_writes_nothing_in_simulation(env, binder):
    client, *_ = env
    before = {k: card_of(client, c)["version"] for k, c in binder.items()}
    # Every facet closed: the condition is a person's, no corner is asked (0055).
    default = queue(client, album="Test")
    assert default["apply"] is False and default["cards"] == 2 and default["shots"] == 1
    assert [[v["view"] for v in s["views"]] for s in default["steps"]] == [["holo"]]
    open_condition(client)
    result = queue(client, album="Test")
    assert result["apply"] is True and result["cards"] == 2 and result["shots"] == 2
    steps = result["steps"]
    assert [(s["album"], s["page"], s["position"]) for s in steps] == [("Test", 3, 1), ("Test", 3, 2)]
    assert [[v["view"] for v in s["views"]] for s in steps] == [["corner"], ["holo"]]
    assert steps[1]["views"][0]["glint"] is True and steps[1]["views"][0]["side"] == "front"
    assert steps[0]["grid"] == "3x3" and "coins" in steps[0]["views"][0]["reason"]
    # Simulation: no request recorded, no run, no version moved.
    assert client.get("/api/photo-requests").json() == []
    assert client.app.state.agent_review.runs() == []
    assert {k: card_of(client, c)["version"] for k, c in binder.items()} == before


def test_scope_by_copies_or_import_and_admins_only(env, binder):
    client, *_ = env
    only = queue(client, copy_ids=[binder["reverse"]["id"]])
    assert [s["copy_id"] for s in only["steps"]] == [binder["reverse"]["id"]]
    # The import's copies carry its id in their source key (binder:imp:...).
    assert queue(client, import_id="imp")["cards"] == 2
    assert queue(client, import_id="autre")["steps"] == []
    assert client.post("/api/closeups/queue", json={}).status_code == 422
    client.post("/api/users", json={"username": "lily", "password": PASSWORD, "role": "editor"})
    client.post("/api/logout")
    client.post("/api/login", json={"username": "lily", "password": PASSWORD})
    assert client.post("/api/closeups/queue", json={"album": "Test"}).status_code == 403
    assert shoot(client, binder["reverse"], "holo").status_code == 403


def test_the_pocket_is_drawn_on_the_import_grid(env, binder):
    client, *_ = env
    created = client.post("/api/binder-imports", json={"album_name": "Test", "grid": "4x3"})
    assert created.status_code == 201, created.text
    assert {s["grid"] for s in queue(client, album="Test")["steps"]} == {"4x3"}


def test_a_glint_shot_takes_the_glint_path_then_the_agent_reads_again(env, binder):
    client, closeups, readers, _ = env
    card = binder["reverse"]
    response = shoot(client, card, "holo")
    assert response.status_code == 200, response.text
    detail = card_of(client, card)
    assert response.json()["version"] == detail["version"]
    glints = history(client, card, "glint-photo")
    assert len(glints) == 1 and '"photo": "' + detail["photo"] in glints[0]["after_json"]
    assert len(history(client, card, "closeup-shot")) == 1
    # Until its new reading comes back, the card is out of the queue.
    result = queue(client, album="Test")
    assert [s["copy_id"] for s in result["pending"]] == [card["id"]]
    assert card["id"] not in [s["copy_id"] for s in result["steps"]]
    # Matte under the lamp: the glint shot settles the Standard (decision 0047).
    readers["finish"].result = reading(artwork="matte", background_shine="not_visible")
    verdict = closeups.after_shot(card["id"])
    assert verdict["applied"] is False and verdict["outcome"] == "confirm", verdict
    detail = card_of(client, card)
    assert detail["identification_status"] == "review" and not detail["variant_confirmed"]
    assert len(history(client, card, "closeup-review")) == 1
    assert queue(client, album="Test")["pending"] == []
    results = client.post("/api/closeups/results", json={"album": "Test"}).json()
    assert [(r["copy_id"], r["album"], r["shots"], r["verdict"]["outcome"]) for r in results] == [
        (card["id"], "Test", ["holo"], "confirm")
    ]


def test_a_view_shot_once_is_not_asked_again(env, binder):
    client, closeups, readers, _ = env
    card = binder["reverse"]
    shoot(client, card, "holo")
    readers["finish"].result = reading(artwork="matte", background_shine="unclear")
    verdict = closeups.after_shot(card["id"])
    assert verdict["outcome"] == "photo" and verdict["views"] == ["holo"]
    result = queue(client, album="Test")
    assert card["id"] not in [s["copy_id"] for s in result["steps"]]
    assert [h["copy_id"] for h in result["handed"]] == [card["id"]]
    assert "reste en l’état" in result["handed"][0]["reason"]


def test_a_back_shot_completes_the_back_only(env, binder):
    client, *_ = env
    card = binder["corners"]
    front = card_of(client, card)["photo"]
    response = shoot(client, card, "back", (200, 200, 200))
    assert response.status_code == 200, response.text
    detail = card_of(client, card)
    assert detail["photo"] == front and detail["back_photo"]
    assert history(client, card, "glint-photo") == []


def test_a_stale_version_is_refused(env, binder):
    client, *_ = env
    assert shoot(client, binder["corners"], "corner", version=1).status_code == 409


def test_with_the_gate_open_the_new_reading_writes(env, binder):
    client, closeups, readers, _ = env
    open_gate(client)
    open_condition(client)
    card = binder["corners"]
    shoot(client, card, "corner", (12, 190, 40))
    verdict = closeups.after_shot(card["id"])
    assert verdict["applied"] is True and verdict["outcome"] == "confirm", verdict
    detail = card_of(client, card)
    assert detail["identification_status"] == "confirmed"
    assert detail["variant_confirmed"] and detail["condition_confirmed"]


def test_a_failed_reading_is_logged_never_raised(env, binder, monkeypatch):
    client, closeups, *_ = env
    card = binder["corners"]
    shoot(client, card, "corner")
    monkeypatch.setattr(closeups.review, "read_missing", lambda *a: 1 / 0)
    verdict = closeups.after_shot(card["id"])
    assert verdict["outcome"] == "error" and verdict["errors"] == ["ZeroDivisionError"]


def test_the_server_reads_again_after_the_response(tmp_path):
    app, readers = make_app(tmp_path, auto_checks=True)
    with TestClient(app) as client:
        client.post("/api/setup", json={"username": "pat", "password": PASSWORD})
        client.post("/api/albums", json={"name": "Test"})
        app.state.agent_review.inputs = Stakes()
        card = imported(client)
        response = shoot(client, card, "corner")
        assert response.status_code == 200, response.text
        assert len(history(client, card, "closeup-review")) == 1


def test_a_lost_reading_is_started_again_when_the_queue_opens(tmp_path):
    app, readers = make_app(tmp_path, auto_checks=True)
    with TestClient(app) as client:
        client.post("/api/setup", json={"username": "pat", "password": PASSWORD})
        client.post("/api/albums", json={"name": "Test"})
        app.state.agent_review.inputs = Stakes()
        closeups = app.state.closeups
        card = imported(client)
        after_shot = closeups.after_shot
        closeups.after_shot = lambda *a: None  # the service restarts: the work is lost
        assert shoot(client, card, "corner").status_code == 200
        closeups.after_shot = after_shot
        assert history(client, card, "closeup-review") == []

        fresh = queue(client, copy_ids=[card["id"]])
        assert [p["copy_id"] for p in fresh["pending"]] == [card["id"]]
        assert fresh["pending"][0]["stale"] is False and fresh["resumed"] == []
        assert history(client, card, "closeup-review") == []

        real_clock = closeups.clock
        closeups.clock = lambda: real_clock() + STALE_AFTER + timedelta(minutes=1)
        late = queue(client, copy_ids=[card["id"]])
        assert late["resumed"] == [card["id"]]
        assert len(history(client, card, "closeup-review")) == 1
        closeups.clock = real_clock
        assert queue(client, copy_ids=[card["id"]])["pending"] == []


def test_two_readings_of_one_card_wait_for_each_other(env, binder, monkeypatch):
    import threading
    import time

    _, closeups, _, _ = env
    card = binder["corners"]
    inside, most = [0], [0]
    lock = threading.Lock()

    def slow(copy_id, threshold_cents):
        with lock:
            inside[0] += 1
            most[0] = max(most[0], inside[0])
        time.sleep(0.05)
        with lock:
            inside[0] -= 1
        return []

    monkeypatch.setattr(closeups.review, "read_missing", slow)
    threads = [threading.Thread(target=closeups.after_shot, args=(card["id"],)) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert most[0] == 1


def test_a_crease_told_in_hand_caps_the_condition_the_agent_writes(env):
    client, closeups, readers, _ = env
    open_gate(client)
    open_condition(client)
    card = imported(client)
    for side, col in (("front", (20, 120, 200)), ("back", (200, 120, 20))):
        ver = card_of(client, card)["version"]
        assert client.put(
            f"/api/copies/{card['id']}/photo?version={ver}&side={side}&out_of_sleeve=true",
            content=picture(col),
        ).status_code == 200
    readers["condition"].grade = "NM"
    response = client.post(f"/api/closeups/{card['id']}/crease", json={"answer": "pli"})
    assert response.status_code == 200, response.text
    # The route starts this after the response; the readings are already there.
    checked(client, card)
    closeups.after_crease(card["id"])
    detail = card_of(client, card)
    # Decision 0056: a crease caps NM to LP, which is a middle grade kept for a person.
    assert not detail["condition_confirmed"]
    events = [e for e in detail["history"] if e["kind"] == "crease-observation"]
    assert events and "pli" in events[-1]["reason"]
    # An extreme worn grade (PL) is still confirmed even with a crease in hand.
    readers["condition"].grade = "PL"
    ver = card_of(client, card)["version"]
    assert client.put(
        f"/api/copies/{card['id']}/photo?version={ver}&side=front&out_of_sleeve=true",
        content=picture((30, 130, 210)),
    ).status_code == 200
    checked(client, card)
    closeups.after_crease(card["id"])
    detail = card_of(client, card)
    assert detail["condition_confirmed"] and detail["condition"] == "PL"
    bad = client.post(f"/api/closeups/{card['id']}/crease", json={"answer": "peut-être"})
    assert bad.status_code == 422
    assert client.post("/api/closeups/nope/crease", json={"answer": "non"}).status_code == 404


def test_the_crease_question_is_for_admins_only(env):
    client, *_ = env
    card = imported(client)
    client.post("/api/logout")
    assert client.post(f"/api/closeups/{card['id']}/crease", json={"answer": "non"}).status_code == 401


def test_a_crease_answer_leaves_a_pending_shot_alone(env):
    client, closeups, readers, _ = env
    card = imported(client)
    assert shoot(client, card, "corner").status_code == 200  # Its reading has not run.
    calls = readers["condition"].calls
    assert closeups.after_crease(card["id"]) is None
    assert readers["condition"].calls == calls
    assert [p["copy_id"] for p in queue(client, copy_ids=[card["id"]])["pending"]] == [card["id"]]


def set_copy(client, card, **columns):
    """Set stored columns directly (a condition confirmed in hand, a price)."""
    store = client.app.state.store
    sets = ",".join(f"{k}=?" for k in columns)
    with store.connect(write=True) as db:
        db.execute(f"UPDATE copies SET {sets} WHERE id=?", (*columns.values(), card["id"]))


def faces(client, card):
    from pokeprice.condition_assessment import out_of_sleeve_faces

    store = client.app.state.store
    with store.connect() as db:
        return out_of_sleeve_faces(db, store.get(db, card["id"]))


def test_a_condition_series_takes_both_faces_out_of_sleeve_and_the_crease(env):
    client, closeups, *_ = env
    open_condition(client)
    card = imported(client)
    checked(client, card)
    # In sleeve, the agent asks nothing for the condition (decision 0056).
    assert queue(client, album="Test")["steps"] == []
    result = queue(client, album="Test", series="condition")
    assert result["series"] == "condition" and result["shots"] == 2
    assert [[(v["view"], v["side"], v["glint"]) for v in s["views"]] for s in result["steps"]] == [
        [("front", "front", False), ("back", "back", False)]
    ]
    assert "0056" in result["steps"][0]["views"][0]["reason"]
    assert shoot(client, card, "front", series="condition").status_code == 200
    # Until its new reading comes back, the card waits.
    assert [p["copy_id"] for p in queue(client, album="Test", series="condition")["pending"]] == [card["id"]]
    closeups.after_shot(card["id"])
    assert faces(client, card) == {"front"}
    step = queue(client, album="Test", series="condition")["steps"][0]
    assert [v["view"] for v in step["views"]] == ["back"]
    assert shoot(client, card, "back", series="condition").status_code == 200
    closeups.after_shot(card["id"])
    assert faces(client, card) == {"front", "back"}
    # Both faces done, the crease unanswered: a step for the question alone.
    step = queue(client, album="Test", series="condition")["steps"][0]
    assert step["views"] == [] and step["crease"] is None
    assert client.post(f"/api/closeups/{card['id']}/crease", json={"answer": "non"}).status_code == 200
    assert queue(client, album="Test", series="condition")["steps"] == []


def test_the_creases_preset_gathers_worn_cards_and_cards_of_value(env):
    client, closeups, *_ = env
    worn = imported(client, position=1)
    set_copy(client, worn, condition="PL", condition_confirmed=1)
    valuable = imported(client, position=2, color=(200, 40, 40))
    set_copy(client, valuable, identification_status="confirmed", reference_cents=1500)
    imported(client, position=3, color=(40, 200, 40))  # cheap, condition not confirmed
    fine = imported(client, position=4, color=(200, 200, 40))
    set_copy(client, fine, condition="NM", condition_confirmed=1)
    result = queue(client, preset="creases")
    assert result["series"] == "condition" and result["cards"] == 2
    assert [s["copy_id"] for s in result["steps"]] == [worn["id"], valuable["id"]]
    # Set without a person's event, its confirmation goes with the new
    # photo; a card started in a condition series stays all the same.
    assert shoot(client, worn, "front", series="condition").status_code == 200
    closeups.after_shot(worn["id"])
    assert not card_of(client, worn)["condition_confirmed"]
    assert [s["copy_id"] for s in queue(client, preset="creases")["steps"]] == [worn["id"], valuable["id"]]
    # An answered card leaves the preset; the results of the series keep it.
    client.post(f"/api/closeups/{worn['id']}/crease", json={"answer": "pli"})
    assert [s["copy_id"] for s in queue(client, preset="creases")["steps"]] == [valuable["id"]]
    results = client.post("/api/closeups/results", json={"preset": "creases"}).json()
    assert [(r["copy_id"], r["shots"]) for r in results] == [(worn["id"], ["front"])]
    assert client.post("/api/closeups/queue", json={"preset": "autre"}).status_code == 422
    assert client.post("/api/closeups/queue", json={"album": "Test", "series": "autre"}).status_code == 422


def confirm(client, card, grade, actor="pat"):
    """The condition confirmed by ``actor``, as the grading screen writes it."""
    store = client.app.state.store
    version = card_of(client, card)["version"]
    store.patch(card["id"], {"condition": grade, "condition_confirmed": True}, version, actor,
                "Note en main")


def test_a_condition_series_keeps_the_grade_a_person_confirmed(env):
    client, closeups, *_ = env
    kept, by_agent = imported(client, position=1), imported(client, position=2, color=(200, 40, 40))
    confirm(client, kept, "PL")
    confirm(client, by_agent, "PL", actor="agent:revue")
    for card in (kept, by_agent):
        assert shoot(client, card, "front", series="condition").status_code == 200
        closeups.after_shot(card["id"])
    detail = card_of(client, kept)
    assert detail["condition_confirmed"] and detail["condition"] == "PL"
    assert any("conservé" in e["reason"] for e in history(client, kept, "correction"))
    assert not card_of(client, by_agent)["condition_confirmed"]
    # Outside a condition series, a new photo unconfirms it as before.
    assert shoot(client, kept, "corner").status_code == 200
    assert not card_of(client, kept)["condition_confirmed"]


def test_a_crease_told_in_hand_unconfirms_a_grade_above_lp(env):
    client, *_ = env
    fine, worn = imported(client, position=1), imported(client, position=2, color=(200, 40, 40))
    confirm(client, fine, "EX")
    confirm(client, worn, "PL")
    for card in (fine, worn):
        assert client.post(f"/api/closeups/{card['id']}/crease", json={"answer": "pli"}).status_code == 200
    detail = card_of(client, fine)
    assert not detail["condition_confirmed"] and detail["condition"] == "EX"
    assert any("dépasse LP" in e["reason"] for e in history(client, fine, "correction"))
    assert card_of(client, worn)["condition_confirmed"]
