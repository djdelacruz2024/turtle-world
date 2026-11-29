"""His requests, your answers, and the research export."""

import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.inner import wishes
from app.main import create_app
from app.sim.objects import generate_starter_world
from app.sim.world import World

LOCAL = {"origin": "http://localhost:5173"}


@pytest.fixture
def world() -> World:
    return World(generate_starter_world(), rng=random.Random(9))


def wear_out_wardrobe(w: World) -> None:
    w.counts["dress_up"] = 8
    for item in w.wardrobe:
        for _ in range(6):
            w.inner.familiarity.bump(f"wear:{item}", w.game_hours)


def test_he_asks_for_something_he_wants(world: World) -> None:
    wear_out_wardrobe(world)
    req = wishes.maybe_ask(world)
    assert req and req.wish == "party_hat"
    assert "party hat" in req.text


def test_he_doesnt_ask_without_a_reason(world: World) -> None:
    assert wishes.maybe_ask(world) is None


def test_one_request_at_a_time_and_a_rest_between_asks(world: World) -> None:
    wear_out_wardrobe(world)
    world.counts["paint"] = 10
    for _ in range(10):
        world.inner.familiarity.bump("paint", world.game_hours)
    world.requests.append(wishes.maybe_ask(world))  # type: ignore[arg-type]
    assert wishes.maybe_ask(world) is None  # one is already open
    world.decide_request(world.requests[0].id, approve=True, message=None)
    assert wishes.maybe_ask(world) is None  # just decided: he waits a few days
    world.game_hours += wishes.ASK_COOLDOWN_HOURS + 1
    # Three days on, his hats feel fresh again, so he has no reason to ask...
    assert wishes.maybe_ask(world) is None
    wear_out_wardrobe(world)  # ...until he's worn them all out again.
    nxt = wishes.maybe_ask(world)
    assert nxt is not None and nxt.wish == "party_hat"  # and never the paints he already got


def test_yes_brings_the_thing_into_his_world(world: World) -> None:
    wear_out_wardrobe(world)
    req = wishes.maybe_ask(world)
    world.requests.append(req)  # type: ignore[arg-type]
    assert world.decide_request(req.id, approve=True, message="Happy birthday!") is None  # type: ignore[union-attr]
    assert "party_hat" in world.wardrobe
    kinds = [e.kind for e in world.drain_events()]
    assert "request_granted" in kinds and "owner_message" in kinds


def test_your_note_is_a_memory_not_a_mood_boost(world: World) -> None:
    joys = []
    for message in (None, "I love you, little turtle!"):
        w = World(generate_starter_world(), rng=random.Random(9))
        wear_out_wardrobe(w)
        req = wishes.maybe_ask(w)
        w.requests.append(req)  # type: ignore[arg-type]
        w.decide_request(req.id, approve=True, message=message)  # type: ignore[union-attr]
        joys.append(w.inner.emotions.joy)
    assert joys[0] == joys[1]


def test_no_is_a_small_disappointment_and_he_waits_to_ask_again(world: World) -> None:
    wear_out_wardrobe(world)
    req = wishes.maybe_ask(world)
    world.requests.append(req)  # type: ignore[arg-type]
    before = world.inner.emotions.sadness
    world.decide_request(req.id, approve=False, message="Not yet.")  # type: ignore[union-attr]
    assert 0 < world.inner.emotions.sadness - before < 0.15
    world.game_hours += wishes.ASK_COOLDOWN_HOURS + 1
    again = wishes.maybe_ask(world)
    assert again is None or again.wish != "party_hat"  # not the same thing so soon


def test_a_bench_appears_at_his_favorite_spot(world: World) -> None:
    world.inner.places.add("cell:2:2", world.game_hours, 2.0)
    world.counts["rest"] = 9
    req = wishes.maybe_ask(world)
    assert req and req.wish == "bench"
    world.requests.append(req)
    world.decide_request(req.id, approve=True, message=None)
    bench = world.objects["bench-1"]
    assert abs(bench.x - 10.8) < 0.01 and abs(bench.z - 10) < 0.01


def test_answering_twice_is_refused(world: World) -> None:
    wear_out_wardrobe(world)
    req = wishes.maybe_ask(world)
    world.requests.append(req)  # type: ignore[arg-type]
    world.decide_request(req.id, approve=True, message=None)  # type: ignore[union-attr]
    assert "already" in (world.decide_request(req.id, approve=False, message=None) or "")  # type: ignore[union-attr]


def test_requests_and_answers_survive_restart(world: World) -> None:
    wear_out_wardrobe(world)
    req = wishes.maybe_ask(world)
    world.requests.append(req)  # type: ignore[arg-type]
    world.decide_request(req.id, approve=False, message="Maybe later")  # type: ignore[union-attr]
    loaded = World.from_dict(world.to_dict(), list(world.objects.values()))
    assert loaded.requests[0].reply == "Maybe later"
    assert loaded.requests[0].status == "declined"


def test_he_asks_rarely_in_a_long_life(world: World) -> None:
    for _ in range(int(21 * 24 * 60 / 0.5)):  # three weeks, coarse steps
        world.tick(0.5)
    asked = [r for r in world.requests]
    assert 1 <= len(asked) <= 1  # never answered, so exactly one stays open


# ---------------------------------------------------------------- API


def test_inbox_api(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        rt = client.app.state.runtime  # type: ignore[attr-defined]
        wear_out_wardrobe(rt.world)
        req = wishes.maybe_ask(rt.world)
        rt.world.requests.append(req)

        assert client.get("/api/requests").json()[0]["status"] == "open"
        r = client.post(
            f"/api/requests/{req.id}/decision",
            json={"approve": True, "message": "Here you go!"},
            headers=LOCAL,
        )
        assert r.status_code == 200 and r.json()["reply"] == "Here you go!"
        again = client.post(
            f"/api/requests/{req.id}/decision", json={"approve": False}, headers=LOCAL
        )
        assert again.status_code == 409


def test_other_websites_cant_answer_for_you(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        r = client.post(
            "/api/requests/request-1/decision",
            json={"approve": True},
            headers={"origin": "https://evil.example"},
        )
        assert r.status_code == 403


def test_replies_have_a_length_limit(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        r = client.post(
            "/api/requests/x/decision", json={"approve": True, "message": "a" * 501}, headers=LOCAL
        )
        assert r.status_code == 422


# ---------------------------------------------------------------- research export


def test_mood_is_logged_every_game_hour(world: World) -> None:
    world.time_scale = 1.0  # one game hour per real second
    for _ in range(int(5.5 / 0.25)):
        world.tick(0.25)
    hours = [s["hour"] for s in world.pending_mood_samples]
    assert hours == sorted(set(hours)) and len(hours) >= 5


def test_export(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        rt = client.app.state.runtime  # type: ignore[attr-defined]
        rt.world.time_scale = 1.0
        for _ in range(12):
            rt.world.tick(0.25)
        data = client.get("/api/export").json()
        assert {"inner", "companions", "milestones", "paintings", "mood_log", "events"} <= set(data)
        assert data["mood_log"]
        csv = client.get("/api/export/mood.csv").text.splitlines()
        assert csv[0].startswith("hour,day,time_of_day,mood")
        assert len(csv) >= 2
