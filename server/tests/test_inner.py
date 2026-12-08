"""Unit tests for the pieces of his inner life."""

import random
import sqlite3
from pathlib import Path

import pytest

from app.inner import activities as act
from app.inner.familiarity import NOVELTY_FLOOR, Familiarity
from app.inner.feelings import Emotions, Needs, Personality, expression_for
from app.inner.mind import InnerLife, level_for
from app.inner.places import Places, cell_key
from app.inner.surprises import MAX_SEEDS, spawn
from app.sim.objects import generate_starter_world
from app.sim.world import World
from app.store import Store


@pytest.fixture
def world() -> World:
    return World(generate_starter_world(), rng=random.Random(5))


def settle(life: InnerLife, hours: float, *, now: float = 0.0, **kw) -> None:
    for i in range(int(hours * 10)):
        life.update(
            0.1, now=now + i * 0.1, place_key="cell:0:0", storm=False, sheltered=False, **kw
        )


# ---------------------------------------------------------------- familiarity


def test_repetition_wears_novelty_down_and_time_apart_restores_it() -> None:
    f = Familiarity()
    first = f.novelty("pond", 0)
    for _ in range(5):
        f.bump("pond", 0)
    worn = f.novelty("pond", 0)
    missed = f.novelty("pond", 72)  # three days later
    assert first == pytest.approx(1.0)
    assert worn < 0.4
    assert missed > 0.85  # he missed it


def test_novelty_never_hits_zero() -> None:
    f = Familiarity()
    for _ in range(100):
        f.bump("sunset", 0)
    assert f.novelty("sunset", 0) == pytest.approx(NOVELTY_FLOOR, abs=1e-6)


def test_familiarity_round_trips() -> None:
    f = Familiarity()
    f.bump("a", 10, 3)
    g = Familiarity.from_dict(f.to_dict(10), 10)
    assert g.value("a", 10) == pytest.approx(3, abs=1e-3)


# ---------------------------------------------------------------- feelings


def test_boredom_is_not_sadness() -> None:
    life = InnerLife(Personality())
    life.needs = Needs(novelty=0.0, social=1.0)
    settle(life, 6)
    assert life.emotions.boredom > 0.8
    assert life.emotions.sadness < 0.05


def test_feelings_return_to_baseline() -> None:
    life = InnerLife(Personality())
    life.emotions.add(joy=0.7, sadness=0.6, frustration=0.8)
    settle(life, 24)
    assert life.emotions.joy == pytest.approx(0.2, abs=0.05)
    assert life.emotions.frustration < 0.05
    assert life.emotions.sadness < 0.15


def test_sleep_settles_feelings_faster() -> None:
    awake, asleep = InnerLife(Personality()), InnerLife(Personality())
    for life in (awake, asleep):
        life.emotions.add(sadness=0.6)
    asleep.sleeping = True
    settle(awake, 3)
    settle(asleep, 3)
    assert asleep.emotions.sadness < awake.emotions.sadness


def test_storms_rattle_timid_turtles_more() -> None:
    timid, brave = InnerLife(Personality(bravery=0.1)), InnerLife(Personality(bravery=0.9))
    for life in (timid, brave):
        for _ in range(10):
            life.update(0.1, now=0, place_key="x", storm=True, sheltered=False)
    assert timid.emotions.nervousness > brave.emotions.nervousness


def test_face_shows_strongest_feeling() -> None:
    assert expression_for(Emotions(joy=0.9)) == "happy"
    assert expression_for(Emotions(sadness=0.7, joy=0.1)) == "sad"
    assert expression_for(Emotions(joy=0.2, calm=0.3)) is None


# ---------------------------------------------------------------- learning


def test_better_than_expected_raises_taste() -> None:
    life = InnerLife(Personality())
    before = life.tastes["swim"]
    life.learn_taste("swim", expected=0.2, actual=0.5)
    assert life.tastes["swim"] > before
    life.learn_taste("rest", expected=0.5, actual=0.1)
    assert life.tastes["rest"] < Personality().tastes["rest"]


def test_skill_levels_and_mastery_keeps_hobbies_rewarding() -> None:
    assert [level_for(h) for h in (0, 0.5, 2, 4.5, 8)] == [0, 1, 2, 3, 4]
    life = InnerLife(Personality())
    for _ in range(50):
        life.familiarity.bump("stargaze", 0)
        life.familiarity.bump("sky:night", 0)
    novice = life.novelty("stargaze", "sky:night", 0)
    life.skills["stargazing"] = 20.0  # level 6
    assert life.novelty("stargaze", "sky:night", 0) > novice


def test_good_moments_make_favorite_places() -> None:
    p = Places()
    p.add("cell:1:1", 0, 0.5)
    p.add("cell:2:2", 0, 1.5)
    assert [k for k, _ in p.favorites(0)] == ["cell:2:2", "cell:1:1"]
    assert p.attachment("cell:2:2", 240) == pytest.approx(0.75)  # fades very slowly


# ---------------------------------------------------------------- choosing


def test_sad_routine_lover_seeks_comfort_open_one_seeks_joy(world: World) -> None:
    def comfort_share(p: Personality) -> float:
        world.inner = InnerLife(p)
        world.inner.emotions.add(sadness=0.7)
        world.inner.needs.comfort = 0.2
        picks = [act.choose(world).kind for _ in range(300)]  # type: ignore[union-attr]
        return sum(k in ("rest", "shelter") for k in picks) / len(picks)

    homebody = comfort_share(Personality(openness=0.2, routine_love=0.9))
    adventurer = comfort_share(Personality(openness=0.95, routine_love=0.2))
    assert homebody > adventurer


def test_tired_turtle_goes_to_bed_at_night(world: World) -> None:
    world.time_of_day = 23.5
    world.inner.needs.energy = 0.3
    picks = [act.choose(world).kind for _ in range(100)]  # type: ignore[union-attr]
    assert picks.count("sleep") > 70


def test_he_lives_on_his_own(world: World) -> None:
    for _ in range(int(60 * 30 / 0.25)):  # 30 game minutes
        world.tick(0.25)
    kinds = {e.kind for e in world.drain_events()}
    assert "experienced" in kinds


def test_owner_can_switch_autonomy_off(world: World) -> None:
    world.set_autonomy(False)
    for _ in range(400):
        world.tick(0.25)
    assert world.run is None
    assert world.body.action == "idle"


# ---------------------------------------------------------------- surprises


def test_shooting_stars_only_on_clear_nights() -> None:
    def stars(t: float, overcast: float) -> int:
        rng = random.Random(0)
        n = 0
        for _ in range(500):
            n += sum(
                s.kind == "shooting_star"
                for s in spawn(
                    rng=rng,
                    hours=0.1,
                    now=0,
                    time_of_day=t,
                    overcast=overcast,
                    boredom=0,
                    active=[],
                    flower_spots=[(0, 0)],
                    turtle=(0, 0),
                    next_id=0,
                )
            )
        return n

    assert stars(23, 0) > 0
    assert stars(12, 0) == 0
    assert stars(23, 0.9) == 0


def test_seeds_wash_up_and_become_objects(world: World) -> None:
    seeds = 0
    for _ in range(int(60 * 60 * 72 / 0.5)):  # 72 game hours, coarse steps
        world.tick(0.5)
        seeds = sum(o.kind == "seed" for o in world.objects.values())
        if seeds:
            break
    assert seeds >= 1
    assert seeds <= MAX_SEEDS


# ---------------------------------------------------------------- persistence


def test_inner_life_survives_save_and_load(tmp_path: Path, world: World) -> None:
    for _ in range(2000):
        world.tick(0.25)
    store = Store(tmp_path / "t.db")
    store.save_world(world)
    loaded, _ = store.load_world()  # type: ignore[misc]
    a, b = world.inner, loaded.inner
    assert b.personality == a.personality
    assert b.tastes == a.tastes
    assert b.needs.as_dict() == a.needs.as_dict()
    key = cell_key(world.body.x, world.body.z)
    assert b.familiarity.value(key, world.game_hours) == pytest.approx(
        a.familiarity.value(key, world.game_hours), abs=1e-3
    )


def test_old_database_gets_migrated(tmp_path: Path) -> None:
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, "
        "day INTEGER NOT NULL, time_of_day REAL NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL);"
        "INSERT INTO events(at, day, time_of_day, kind, data) VALUES (0, 1, 8, 'born', '{}');"
    )
    conn.commit()
    conn.close()
    store = Store(db)
    assert store.recent_events()[0]["importance"] == 1


def test_his_body_overrides_choices_when_exhausted(world: World) -> None:
    world.time_of_day = 23.5
    world.inner.needs.energy = 0.15
    assert {c.kind for c in act.candidates(world)} <= {"sleep", "rest"}
    world.inner.needs.energy = 0.5  # tired-ish, not exhausted: everything is still possible
    assert len({c.kind for c in act.candidates(world)}) > 3
