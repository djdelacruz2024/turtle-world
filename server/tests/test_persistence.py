import random
from pathlib import Path

from app.runtime import Runtime
from app.sim.objects import WorldObject, generate_starter_world
from app.sim.world import World
from app.store import Store


def test_world_round_trips(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    world = World(generate_starter_world(), rng=random.Random(0))
    world.walk_to(5, 5)
    for _ in range(20):
        world.tick(0.1)
    world.set_weather("cloudy")

    store = Store(db)
    store.save_world(world, saved_at=1000.0)
    store.close()

    loaded, saved_at = Store(db).load_world()  # type: ignore[misc]
    assert saved_at == 1000.0
    assert loaded.to_dict() == world.to_dict()
    assert {o.id for o in loaded.objects.values()} == set(world.objects)


def test_restart_mid_walk_resumes_the_walk(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    rt = Runtime(Store(db))
    rt.world.walk_to(6, 6)
    for _ in range(20):
        rt.world.tick(0.1)
    pos = (rt.world.body.x, rt.world.body.z)
    rt.save()
    rt.store.close()

    rt2 = Runtime(Store(db))
    assert (rt2.world.body.x, rt2.world.body.z) == pos
    assert rt2.world.target is not None  # still heading there
    kinds = [e["kind"] for e in rt2.store.recent_events()]
    assert kinds[0] == "woke_up"
    assert "born" in kinds


def test_new_objects_persist(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    rt = Runtime(Store(db))
    rt.world.objects["pond-garden"] = WorldObject(
        "pond-garden", "flower", 1.0, 1.0, 0.0, 1.0, 2, created_by="turtle"
    )
    rt.world.objects_version += 1
    rt.save()
    rt.store.close()

    rt2 = Runtime(Store(db))
    assert rt2.world.objects["pond-garden"].created_by == "turtle"


def test_events_are_logged(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.db")
    rt = Runtime(store)
    flower = next(o for o in rt.world.objects.values() if o.kind == "flower")
    rt.world.visit(flower.id)
    for _ in range(300):
        rt.world.tick(0.1)
    store.append_events(rt.world.drain_events())
    events = store.recent_events()
    visits = [e for e in events if e["kind"] == "experienced" and e["data"].get("object_id")]
    assert visits[-1]["data"]["object_id"] == flower.id  # oldest first visit was the one you asked
    assert visits[-1]["data"]["reason"] == "you asked"
    assert all(1 <= e["importance"] <= 10 for e in events)
