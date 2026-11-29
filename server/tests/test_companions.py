"""His neighbors and his friendships with them."""

import random

import pytest

from app.inner.companions import (
    BEST_FRIEND,
    FRIEND,
    Companion,
    befriend,
    is_active,
    spawn_companions,
    update_companion,
)
from app.inner.simulate import live
from app.sim.objects import generate_starter_world
from app.sim.world import World

TREES = [(5.0, 8.0, 1.0), (-6.0, 4.0, 1.2)]


def step(c: Companion, *, turtle=(50.0, 50.0), speed=0.0, t=12.0, seconds=1.0) -> None:
    for _ in range(int(seconds / 0.1)):
        update_companion(
            c,
            dt=0.1,
            hours=0.1 / 60,
            t=t,
            rng=random.Random(1),
            turtle=turtle,
            turtle_speed=speed,
            trees=TREES,
        )


def test_everyone_moves_in() -> None:
    comps = spawn_companions(random.Random(0), TREES)
    assert sorted(c.species for c in comps.values()) == ["bird", "bird", "frog", "rabbit"]


def test_rushing_at_a_shy_creature_scares_it_off() -> None:
    rabbit = Companion("r", "rabbit", 0, 0, 0, 0)
    step(rabbit, turtle=(1.5, 0), speed=2.5, t=7, seconds=0.2)  # rabbits are out at dawn
    assert rabbit.state == "fleeing"


def test_a_trusted_friend_lets_him_come_close() -> None:
    rabbit = Companion("r", "rabbit", 0, 0, 0, 0, trust=0.9, peak_trust=0.9)
    step(rabbit, turtle=(1.0, 0), speed=1.0, t=7, seconds=0.2)
    assert rabbit.state != "fleeing"


def test_shy_creatures_take_longer_to_trust() -> None:
    frog = Companion("f", "frog", 0, 0, 0, 0)
    rabbit = Companion("r", "rabbit", 0, 0, 0, 0)
    for c in (frog, rabbit):
        befriend(c, hours=3, calm=0.5)
    assert frog.trust > rabbit.trust


def test_friendship_levels_are_reported_once_reached() -> None:
    frog = Companion("f", "frog", 0, 0, 0, 0)
    reached = [befriend(frog, hours=1, calm=1.0) for _ in range(60)]
    assert "friend" in reached and "best friend" in reached
    assert frog.trust >= BEST_FRIEND


def test_friends_dont_forget() -> None:
    frog = Companion("f", "frog", 0, 0, 0, 0, trust=0.8, peak_trust=0.8)
    step(frog, seconds=0)  # no-op warmup
    for _ in range(24 * 60):  # 60 days apart, in hour steps
        update_companion(
            frog,
            dt=0.0,
            hours=1.0,
            t=12,
            rng=random.Random(0),
            turtle=(50, 50),
            turtle_speed=0,
            trees=TREES,
        )
    assert frog.trust == pytest.approx(0.4)  # half the peak, never lower


def test_daily_schedules() -> None:
    assert not is_active("bird", 23) and is_active("bird", 10)
    assert not is_active("rabbit", 13) and is_active("rabbit", 7)
    assert is_active("frog", 3)
    bird = Companion("b", "bird", 1, 1, 5, 8)
    step(bird, t=23)
    assert bird.state == "hidden" and (bird.x, bird.z) == (5, 8)


def test_companions_survive_save_and_load() -> None:
    w = World(generate_starter_world(), rng=random.Random(3))
    w.companions["frog-1"].trust = 0.42
    loaded = World.from_dict(w.to_dict(), list(w.objects.values()))
    assert loaded.companions["frog-1"].trust == 0.42


def test_he_makes_a_friend_on_his_own() -> None:
    life = live(14, 1)
    assert any(t >= FRIEND for _, t in life.friends.values())
    assert "first friend" in life.milestones
    assert life.awake_share().get("visit_friend", 0) > 0.05
