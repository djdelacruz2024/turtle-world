import math
import random

import pytest

from app.sim.mathutil import wrap_angle
from app.sim.motion import RUN_SPEED, WALK_SPEED, MoveIntent, TurtleBody, Vec2, step_body
from app.sim.objects import generate_starter_world
from app.sim.terrain import (
    POND_X,
    POND_Z,
    WATER_LEVEL,
    WORLD_RADIUS,
    ground_y,
    height_at,
    is_near_pond,
)
from app.sim.weather import next_weather
from app.sim.world import DRIVE_TIMEOUT, World


def run(body: TurtleBody, intent: MoveIntent, seconds: float) -> tuple[TurtleBody, bool]:
    for _ in range(int(seconds * 60)):
        body, arrived = step_body(body, intent, 1 / 60)
        if arrived:
            return body, True
    return body, False


def tick(world: World, seconds: float, dt: float = 0.1) -> None:
    for _ in range(int(seconds / dt)):
        world.tick(dt)


@pytest.fixture
def world() -> World:
    return World(generate_starter_world(), rng=random.Random(1))


# --------------------------------------------------------------------- terrain / weather


def test_pond_is_under_water_and_home_is_flat() -> None:
    assert height_at(POND_X, POND_Z) < WATER_LEVEL - 0.5
    assert abs(height_at(0, 0)) < 0.05
    assert ground_y(POND_X, POND_Z) == pytest.approx(WATER_LEVEL - 0.22)


def test_weather_never_jumps_between_clear_and_rain() -> None:
    for i in range(100):
        assert next_weather("clear", i / 100) != "rain"
        assert next_weather("rain", i / 100) != "clear"


# --------------------------------------------------------------------- motion


def test_walks_to_target_and_arrives() -> None:
    body, arrived = run(TurtleBody(), MoveIntent(target=Vec2(3, -2)), 10)
    assert arrived
    assert math.hypot(body.x - 3, body.z + 2) < 0.2


def test_turns_in_place_before_walking_toward_target_behind() -> None:
    body, _ = step_body(TurtleBody(), MoveIntent(target=Vec2(0, -5)), 1 / 60)
    assert body.speed == 0
    assert body.heading != 0


def test_walk_and_run_speeds() -> None:
    walk, _ = run(TurtleBody(), MoveIntent(forward=1), 3)
    sprint, _ = run(TurtleBody(), MoveIntent(forward=1, run=True), 3)
    assert walk.speed == pytest.approx(WALK_SPEED) and walk.action == "walk"
    assert sprint.speed == pytest.approx(RUN_SPEED) and sprint.action == "run"


def test_stays_inside_world() -> None:
    body, _ = run(TurtleBody(), MoveIntent(forward=1, run=True), 30)
    assert math.hypot(body.x, body.z) <= WORLD_RADIUS + 1e-9


def test_wrap_angle() -> None:
    assert wrap_angle(math.pi * 3) == pytest.approx(math.pi)
    assert wrap_angle(-math.pi * 1.5) == pytest.approx(math.pi / 2)


# --------------------------------------------------------------------- starter world


def test_starter_world_is_valid_and_deterministic() -> None:
    objs = generate_starter_world(42)
    assert [o.to_wire() for o in objs] == [o.to_wire() for o in generate_starter_world(42)]
    assert len(objs) > 80
    assert len({o.id for o in objs}) == len(objs)
    for o in objs:
        assert not is_near_pond(o.x, o.z, 0.5)
        assert 3 < math.hypot(o.x, o.z) < WORLD_RADIUS


# --------------------------------------------------------------------- world


def test_clock_rolls_over_and_logs_new_day(world: World) -> None:
    world.time_of_day = 23.9
    world.time_scale = 1.0
    tick(world, 0.3)
    assert world.day == 2
    assert world.time_of_day < 1
    assert any(e.kind == "new_day" for e in world.drain_events())


def test_visit_flower_is_an_experience(world: World) -> None:
    flower = next(o for o in world.objects.values() if o.kind == "flower")
    assert world.visit(flower.id)
    tick(world, 30)
    events = world.drain_events()
    visited = [e for e in events if e.kind == "experienced"]
    assert visited and visited[0].data["object_id"] == flower.id
    assert visited[0].data["reason"] == "you asked"


def test_smelling_a_flower_brings_joy(world: World) -> None:
    flower = next(o for o in world.objects.values() if o.kind == "flower")
    world.visit(flower.id)
    joy_before = world.inner.emotions.joy
    for _ in range(600):
        world.tick(0.05)
        if world.emote:
            break
    assert world.emote is not None and world.emote.kind == "sniff"
    assert world.activity == "Smelling a flower"
    assert world.inner.emotions.joy > joy_before


def test_visit_unknown_object_fails(world: World) -> None:
    assert not world.visit("nope")
    assert world.target is None


def test_drive_overrides_target_and_times_out(world: World) -> None:
    world.set_autonomy(False)  # otherwise he'd wander off on his own once you let go
    world.walk_to(10, 10)
    world.set_drive(1, 0, False)
    world.tick(0.1)
    assert world.target is None
    assert world.activity == "Being driven by you"
    tick(world, DRIVE_TIMEOUT + 2)  # browser stopped sending input
    assert world.drive.active is False
    assert world.body.action == "idle"


def test_sleepy_at_night_when_idle(world: World) -> None:
    world.time_of_day = 1.0
    assert world.expression() == "sleepy"
    world.time_of_day = 12.0
    assert world.expression() == "content"


def test_instant_weather(world: World) -> None:
    world.set_weather("rain", instant=True)
    assert world.overcast == pytest.approx(0.85)
    assert world.auto_weather is False


def test_catch_up_advances_clock_and_logs_wake(world: World) -> None:
    world.time_of_day = 22.0
    # Away 4 real hours. At one game hour per real minute that's 240 game hours = 10 days.
    world.catch_up(4 * 60 * 60)
    assert world.day == 11
    assert world.time_of_day == pytest.approx(22.0)
    woke = [e for e in world.drain_events() if e.kind == "woke_up"]
    assert woke and woke[0].data["seconds_away"] == 14400


def test_paused_world_does_not_advance_while_away(world: World) -> None:
    world.time_scale = 0
    world.catch_up(3600)
    assert world.day == 1 and world.time_of_day == 8.0


def test_he_moves_on_after_a_visit(world: World) -> None:
    flower = next(o for o in world.objects.values() if o.kind == "flower")
    world.visit(flower.id)
    tick(world, 40)
    # Your request is done; whatever he's doing now, he chose himself.
    assert world.run is None or not world.run.by_owner
    assert any(
        e.kind == "experienced" and e.data["reason"] != "you asked" for e in world.drain_events()
    )
