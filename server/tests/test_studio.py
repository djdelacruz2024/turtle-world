"""His wardrobe and his art."""

import math
import random
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.inner import art, wardrobe
from app.main import create_app
from app.sim.objects import WorldObject, generate_starter_world
from app.sim.world import World
from app.store import Store


@pytest.fixture
def world() -> World:
    return World(generate_starter_world(), rng=random.Random(7))


def live_days(w: World, days: float) -> Counter:
    kinds: Counter = Counter()
    for _ in range(int(days * 24 * 60 / 0.25)):
        w.tick(0.25)
        for e in w.drain_events():
            kinds[e.kind] += 1
    return kinds


# ---------------------------------------------------------------- wardrobe


def test_dresser_and_easel_are_in_the_meadow(world: World) -> None:
    kinds = {o.kind for o in world.objects.values()}
    assert {"dresser", "easel"} <= kinds


def test_older_worlds_get_furniture() -> None:
    old = [o for o in generate_starter_world() if o.kind not in ("dresser", "easel")]
    w = World.from_dict(World(old).to_dict(), old)
    assert "dresser-1" in w.objects and "easel-1" in w.objects


def test_rain_hood_comes_out_in_the_rain(world: World) -> None:
    world.set_weather("rain", instant=True)
    hats = Counter(wardrobe.choose_outfit(world)["hat"] for _ in range(200))
    assert hats.most_common(1)[0][0] == "rain_hood"


def test_he_only_wears_what_he_has(world: World) -> None:
    for _ in range(200):
        for item in wardrobe.choose_outfit(world).values():
            assert item is None or item in world.wardrobe
    assert "party_hat" not in world.wardrobe  # something he'll have to ask for


def test_a_new_hat_is_exciting_then_familiar(world: World) -> None:
    outfit = {"hat": "beanie", "face": None, "neck": None}
    first = wardrobe.wear(world, outfit)
    for _ in range(5):
        later = wardrobe.wear(world, outfit)
    assert later < first


# ---------------------------------------------------------------- art


def test_sad_paintings_are_blue(world: World) -> None:
    world.inner.emotions.add(sadness=0.9, joy=-1)
    spec = art.compose(world, "pond", skill=0, seed=1)
    assert spec["dominant"] == "sadness"
    assert set(spec["palette"]) & set(art.FEELING_COLORS["sadness"])


def test_happy_paintings_are_warm(world: World) -> None:
    world.inner.emotions.add(joy=0.9)
    spec = art.compose(world, "flowers", skill=0, seed=1)
    assert spec["dominant"] == "joy"


def test_practice_steadies_his_hand(world: World) -> None:
    assert art.compose(world, "sun", 0, 1)["wobble"] > art.compose(world, "sun", 6, 1)["wobble"]


def test_he_paints_his_friends_once_he_trusts_them(world: World) -> None:
    world.companions["rabbit-1"].trust = 0.9
    subjects = Counter(art.choose_subject(world) for _ in range(300))
    assert subjects["rabbit"] == max(subjects.values())


def test_a_week_of_life_produces_varied_art(world: World) -> None:
    kinds = live_days(world, 7)
    assert kinds["painted"] >= 5
    subjects = Counter(p.subject for p in world.pending_paintings)
    assert max(subjects.values()) / sum(subjects.values()) < 0.5  # no single obsession
    assert kinds["dressed"] >= 2


def test_painting_lifts_sadness(world: World) -> None:
    world.inner.emotions.add(sadness=0.6)
    easel = world.objects["easel-1"]
    world.body.x, world.body.z = world.approach_point(easel).x, world.approach_point(easel).z
    world.visit("easel-1")
    for _ in range(2000):
        world.tick(0.25)
        if world.pending_paintings:
            break
    assert world.pending_paintings
    assert world.inner.emotions.sadness < 0.6


# ---------------------------------------------------------------- gallery


def test_paintings_are_saved_with_his_feelings(tmp_path: Path, world: World) -> None:
    store = Store(tmp_path / "t.db")
    p = art.paint(world, "stars")
    store.add_paintings([p])
    [saved] = store.paintings()
    assert saved["title"] == p.title
    assert saved["spec"]["elements"]
    assert "mood" in saved["feelings"]


def test_gallery_api(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        assert client.get("/api/paintings").json() == []


def test_paint_key_tracks_subject_not_easel() -> None:
    w = World([WorldObject("easel-1", "easel", 0, 0, 0, 1, 0)], rng=random.Random(1))
    w.visit("easel-1")
    for _ in range(50):
        w.tick(0.25)
        if w.run and w.run.phase == "doing":
            break
    assert w.run and w.run.plan.key.startswith("paint:")


def test_he_paints_from_the_front_of_the_easel(world: World) -> None:
    easel = world.objects["easel-1"]
    for start in [(easel.x - 3, easel.z - 3), (easel.x + 3, easel.z + 3)]:
        world.body.x, world.body.z = start
        spot = world.approach_point(easel)
        front = (math.sin(easel.rotation), math.cos(easel.rotation))
        to_spot = (spot.x - easel.x, spot.z - easel.z)
        assert front[0] * to_spot[0] + front[1] * to_spot[1] > 0  # always the canvas side
