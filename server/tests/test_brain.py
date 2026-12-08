"""His AI brain, tested with a free fake client. Nothing here calls the real API."""

import asyncio
import os
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.brain import prompts
from app.brain.brain import Brain
from app.brain.budget import Budget
from app.brain.client import BrainError, FakeBrainClient
from app.brain.pricing import Usage, cost_usd, worst_case_usd
from app.brain.settings import BrainSettings, read_env_file
from app.inner import wishes
from app.main import create_app
from app.sim.objects import generate_starter_world
from app.sim.world import BRAIN_TIMEOUT, World
from app.store import Store

WALL0 = 1_765_000_000.0  # a fixed "now" so day/month bookkeeping is stable


def answer(schema, user):
    if schema is prompts.Decision:
        return prompts.Decision(choice=2, thought="  I wonder what the frog is up to today.  ")
    if schema is prompts.Reflection:
        return prompts.Reflection(
            summary="A gentle day of flowers and pond-paddling.",
            beliefs=["I love the pond in the morning.", "The frog is my friend."],
            name="Pebble",
        )
    return prompts.Phrasing(text="Could I please have a party hat? Some days feel like a party.")


class Rig:
    """A world, a store, and a brain with a controllable clock."""

    def __init__(self, tmp_path: Path, respond=answer, **settings) -> None:
        self.store = Store(tmp_path / "t.db")
        self.world = World(generate_starter_world(), rng=random.Random(3))
        self.client = FakeBrainClient(respond)
        self.t = 1000.0
        self.brain = Brain(
            BrainSettings(api_key="test-key", **settings),
            self.store,
            self.client,
            monotonic=lambda: self.t,
            wall=lambda: WALL0 + self.t,
        )
        self.brain.attach(self.world)
        self.world.last_reflection_wall = WALL0 + self.t  # no reflection unless a test wants one

    async def run(self, ticks: int, dt: float = 0.25) -> None:
        for _ in range(ticks):
            self.world.tick(dt)
            self.t += dt
            self.store.append_events(self.world.drain_events())
            self.brain.step(self.world)
            if self.brain.tasks:
                await asyncio.gather(*list(self.brain.tasks), return_exceptions=True)
        self.flush()

    async def until(self, cond, ticks: int = 4000) -> None:
        for _ in range(ticks):
            await self.run(1)
            if cond():
                self.flush()
                return
        raise AssertionError("condition never became true")

    def flush(self) -> None:
        self.store.append_events(self.world.drain_events())


def events(rig: Rig, kind: str) -> list[dict]:
    return [e for e in rig.store.recent_events(500) if e["kind"] == kind]


# ---------------------------------------------------------------- settings & safety


def test_env_file_parsing(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "# comment\nANTHROPIC_API_KEY='sk-ant-test'\nTURTLE_MONTHLY_BUDGET_USD = 3\n\nBAD LINE\n"
    )
    assert read_env_file(env) == {
        "ANTHROPIC_API_KEY": "sk-ant-test",
        "TURTLE_MONTHLY_BUDGET_USD": "3",
    }
    s = BrainSettings.load(env)
    assert s.api_key == "sk-ant-test" and s.monthly_budget_usd == 3 and s.enabled


def test_key_never_enters_the_environment(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=sk-ant-secret\n")
    before = os.environ.get("ANTHROPIC_API_KEY")
    BrainSettings.load(env)
    assert os.environ.get("ANTHROPIC_API_KEY") == before  # Claude Code can't pick it up


def test_tests_never_see_the_real_env_file() -> None:
    assert BrainSettings.load().api_key is None  # conftest points at a nonexistent file


def test_kill_switch_from_the_shell(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=sk-ant-test\n")
    monkeypatch.setenv("TURTLE_KILL_SWITCH", "1")
    s = BrainSettings.load(env)
    assert not s.enabled and s.status() == "paused (kill switch)"


def test_no_key_means_instincts(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.db")
    brain = Brain(BrainSettings.disabled(), store)
    assert brain.client is None
    assert brain.status() == "instincts only (no API key)"
    world = World(generate_starter_world(), rng=random.Random(1))
    brain.attach(world)
    assert brain.gate(world) is False


# ---------------------------------------------------------------- pricing & budget


def test_costs_follow_haiku_prices() -> None:
    u = Usage(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_tokens=1_000_000)
    assert cost_usd("claude-haiku-5-5", u) == pytest.approx(0.10 + 0.50 + 0.01)
    assert worst_case_usd("claude-haiku-5-5", 4000, 1024) == pytest.approx(
        (4000 * 0.125 + 1024 * 0.5) / 1e6
    )


def test_budget_tracks_spend_and_stops_at_the_daily_allowance(tmp_path: Path) -> None:
    b = Budget(Store(tmp_path / "t.db").conn, monthly_cap_usd=3.0)  # $0.10/day
    assert b.allows(0.01, WALL0)[0]
    b.record("decide", "claude-haiku-5-5", Usage(output_tokens=190_000), at=WALL0)  # $0.095
    s = b.spend(WALL0)
    assert s.today == pytest.approx(0.095) and s.calls_today == 1
    ok, why = b.allows(0.01, WALL0)
    assert not ok and "today" in why
    assert b.allows(0.01, WALL0 + 86_400)[0]  # tomorrow is a fresh allowance


def test_budget_respects_the_monthly_cap(tmp_path: Path) -> None:
    b = Budget(Store(tmp_path / "t.db").conn, monthly_cap_usd=1.0)
    for d in range(30):
        b.record("decide", "claude-haiku-5-5", Usage(output_tokens=66_000), at=WALL0 + d * 3600)
    ok, why = b.allows(0.01, WALL0)
    assert not ok


def test_zero_budget_means_no_calls(tmp_path: Path) -> None:
    assert Budget(Store(tmp_path / "t.db").conn, 0).allows(0.0001)[0] is False


# ---------------------------------------------------------------- prompts


def test_system_prompt_is_stable_and_cacheable() -> None:
    w = World(generate_starter_world(), rng=random.Random(1))
    a = prompts.system_prompt(None, w.inner.personality)
    w.tick(30)
    b = prompts.system_prompt(None, w.inner.personality)
    assert a == b  # nothing time-varying, so the cache prefix stays valid
    assert len(a) > 2400  # comfortably over Haiku 5.5's 512-token caching minimum


def test_decision_prompt_lists_options_in_words(tmp_path: Path) -> None:
    w = World(generate_starter_world(), rng=random.Random(1))
    from app.inner import activities as act

    options = prompts.options_for(w, act.shortlist(w))
    text = prompts.decision_prompt(w, options, ["day 1 08:10: I saw a shooting star!"])
    assert "1. " in text and "[pull: strong]" in text
    assert "He feels:" in text and "shooting star" in text
    assert "0." not in text.split("WHAT HE COULD DO NEXT")[0]  # feelings in words, not numbers


def test_recall_prefers_vivid_memories_in_order() -> None:
    evs = [
        {
            "id": i,
            "kind": "experienced",
            "day": 1,
            "timeOfDay": 8 + i * 0.1,
            "importance": 1,
            "data": {"activity": "visit_rock", "joy": 0.1, "expected": 0.1},
        }
        for i in range(20)
    ]
    evs.append(
        {
            "id": 50,
            "kind": "saw_shooting_star",
            "day": 1,
            "timeOfDay": 9.0,
            "importance": 8,
            "data": {},
        }
    )
    evs.append(
        {
            "id": 51,
            "kind": "owner_message",
            "day": 1,
            "timeOfDay": 9.5,
            "importance": 6,
            "data": {"text": "Proud of you!"},
        }
    )
    got = prompts.recall(evs, day=1, t=10.0, k=3)
    assert len(got) == 3
    assert any("shooting star" in m for m in got) and any("Proud of you" in m for m in got)


def test_options_are_all_different_kinds() -> None:
    from app.inner import activities as act

    w = World(generate_starter_world(), rng=random.Random(1))
    kinds = [c.kind for c in act.shortlist(w)]
    assert len(kinds) == len(set(kinds)) >= 4


def test_feelings_read_naturally() -> None:
    w = World(generate_starter_world(), rng=random.Random(1))
    w.inner.emotions.add(joy=0.9, sadness=0.5)
    feels = next(line for line in prompts.situation(w) if line.startswith("He feels"))
    assert "very joyful" in feels and "quite sad" in feels


def test_storms_are_named_as_storms() -> None:
    w = World(generate_starter_world(), rng=random.Random(1))
    w.set_weather("rain", instant=True)  # overcast 0.85: a storm
    assert "there's a storm" in prompts.situation(w)[0]
    w.overcast = 0.65
    assert "it's raining" in prompts.situation(w)[0]


def test_cleaning_answers() -> None:
    assert prompts.clean_name("  pebble!! the turtle ") == "Pebble"
    assert prompts.clean_name("x") is None
    assert len(prompts.clean_thought("word " * 200)) <= prompts.THOUGHT_MAX
    assert prompts.clean_beliefs(["a", " ", "b"] * 5) == [
        "a",
        "b",
        "a",
        "b",
        "a",
    ]  # blanks dropped, max 5


# ---------------------------------------------------------------- deciding


def test_he_thinks_it_over_and_does_what_he_chose(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    asyncio.run(rig.until(lambda: rig.world.thought is not None))
    w = rig.world
    assert w.thought == "I wonder what the frog is up to today."
    assert w.run is not None and w.run.plan.reason == "thought it over"
    [decided] = events(rig, "decided")
    assert decided["data"]["thought"] == w.thought
    assert rig.brain.budget.spend(WALL0 + rig.t).calls_today == 1
    assert "WHAT HE COULD DO NEXT" in rig.client.calls[0][1]


def test_he_thinks_at_most_every_few_minutes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("app.sim.world.NOTABLE_EVENTS", set())  # just the regular rhythm
    rig = Rig(tmp_path, decision_seconds=180)
    asyncio.run(rig.run(int(170 / 0.25)))  # ~3 minutes of real time
    assert len(rig.client.calls) == 1
    asyncio.run(rig.run(int(200 / 0.25)))
    assert len(rig.client.calls) == 2


def test_notable_moments_never_crowd_together(tmp_path: Path) -> None:
    rig = Rig(tmp_path, decision_seconds=180)
    times: list[float] = []
    real_call = rig.client.call

    async def timed(*args, **kwargs):
        times.append(rig.t)
        return await real_call(*args, **kwargs)

    rig.client.call = timed  # type: ignore[method-assign]
    for _ in range(40):  # a flurry of firsts and friendships
        rig.world.log_event("skill_up", hobby="painting", level=1, importance=7)
        asyncio.run(rig.run(int(10 / 0.25)))
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert gaps and min(gaps) >= 60


def test_notable_moments_get_thought_about_sooner(tmp_path: Path) -> None:
    rig = Rig(tmp_path, decision_seconds=10_000)
    asyncio.run(rig.until(lambda: len(rig.client.calls) == 1))
    rig.world.log_event(
        "friendship", companion="frog-1", species="frog", level="friend", importance=8
    )
    asyncio.run(rig.until(lambda: len(rig.client.calls) == 2))


def test_nonsense_choice_falls_back_to_instinct(tmp_path: Path) -> None:
    rig = Rig(tmp_path, respond=lambda s, u: prompts.Decision(choice=99, thought="hmm"))
    asyncio.run(rig.until(lambda: rig.world.run is not None))
    assert rig.world.thought is None
    assert rig.world.run.plan.reason != "thought it over"


def test_errors_fall_back_and_rest(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    rig.client.fail_with = BrainError("API error 529")
    asyncio.run(rig.until(lambda: rig.world.run is not None))
    assert rig.brain.status().startswith("resting after an error")
    assert rig.brain.gate(rig.world) is False
    rig.t += 200
    assert rig.brain.gate(rig.world) is True  # back after the rest


def test_a_rejected_key_stops_the_brain_for_good(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    rig.client.fail_with = BrainError("the API key was rejected", fatal=True)
    asyncio.run(rig.until(lambda: rig.world.run is not None))
    assert rig.brain.status() == "stopped: the API key was rejected"
    rig.t += 10_000
    assert rig.brain.gate(rig.world) is False


def test_he_never_waits_long_for_a_brain_that_doesnt_answer(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    rig.brain.step = lambda world: None  # the brain never picks up the question
    asyncio.run(rig.until(lambda: rig.world.awaiting is not None))
    asyncio.run(rig.run(int((BRAIN_TIMEOUT + 1) / 0.25)))
    assert rig.world.awaiting is None and rig.world.run is not None


def test_out_of_budget_means_instincts_and_no_calls(tmp_path: Path) -> None:
    rig = Rig(tmp_path, monthly_budget_usd=0.3)  # $0.01/day
    rig.brain.budget.record(
        "decide", "claude-haiku-5-5", Usage(output_tokens=20_000), at=WALL0 + rig.t
    )
    asyncio.run(rig.run(2000))
    assert rig.client.calls == []
    assert "today's budget is spent" in rig.brain.status()
    assert rig.world.run is not None or rig.world.target is not None or events(rig, "experienced")


def test_moving_him_cancels_a_pending_thought(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    rig.brain.step = lambda world: None
    asyncio.run(rig.until(lambda: rig.world.awaiting is not None))
    token = rig.world.awaiting.token
    rig.world.walk_to(5, 5)
    assert rig.world.awaiting is None
    assert rig.world.accept_choice(token, 0, "too late") is False


# ---------------------------------------------------------------- reflecting & phrasing


def test_first_reflection_names_him(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    rig.world.last_reflection_wall = 0
    asyncio.run(rig.run(1))
    w = rig.world
    assert w.name == "Pebble"
    assert w.beliefs == ["I love the pond in the morning.", "The frog is my friend."]
    assert "chose his name" in w.milestones
    assert events(rig, "reflected")
    assert "Pebble" in prompts.system_prompt(w.name, w.inner.personality)


def test_he_keeps_his_name(tmp_path: Path) -> None:
    rig = Rig(
        tmp_path, respond=lambda s, u: prompts.Reflection(summary="ok", beliefs=[], name="Other")
    )
    rig.world.name = "Pebble"
    rig.world.last_reflection_wall = 0
    asyncio.run(rig.run(1))
    assert rig.world.name == "Pebble"


def test_reflection_happens_about_hourly(tmp_path: Path) -> None:
    rig = Rig(tmp_path, decision_seconds=1e9)
    rig.world.last_reflection_wall = 0
    asyncio.run(rig.run(1))
    asyncio.run(rig.run(int(1800 / 0.25)))
    assert len(events(rig, "reflected")) == 1
    asyncio.run(rig.run(int(1900 / 0.25)))
    assert len(events(rig, "reflected")) == 2


def test_requests_get_his_own_words(tmp_path: Path) -> None:
    rig = Rig(tmp_path, decision_seconds=1e9)
    w = rig.world
    w.counts["dress_up"] = 8
    for item in w.wardrobe:
        for _ in range(6):
            w.inner.familiarity.bump(f"wear:{item}", w.game_hours)
    req = wishes.maybe_ask(w)
    w.requests.append(req)
    template = req.text
    asyncio.run(rig.run(1))
    assert req.phrased and req.text.startswith("Could I please have a party hat")
    assert req.template == template
    asyncio.run(rig.run(5))
    assert sum("Phrase the request" in u for _, u in rig.client.calls) == 1  # asked once


# ---------------------------------------------------------------- app


def test_mind_endpoint_and_snapshot(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        mind = client.get("/api/mind").json()
        assert mind["status"] == "instincts only (no API key)"
        assert mind["recentCalls"] == []
        state = client.get("/api/state").json()["state"]
        assert "name" in state and "thought" in state


def test_app_with_a_fake_brain_thinks(tmp_path: Path) -> None:
    fake = FakeBrainClient(answer)
    app = create_app(
        tmp_path / "t.db", brain_settings=BrainSettings(api_key="test-key"), brain_client=fake
    )
    with TestClient(app) as client:
        for _ in range(100):
            if fake.calls:
                break
            client.get("/api/health")
            import time

            time.sleep(0.1)
        assert fake.calls, "the brain was never asked anything"
        assert client.get("/api/mind").json()["status"] == "ai"


def test_options_dont_repeat_novelty_in_words() -> None:
    from app.inner import activities as act

    w = World(generate_starter_world(), rng=random.Random(1))
    text = "\n".join(o.text for o in prompts.options_for(w, act.shortlist(w)))
    assert "in a while" not in text and "a lot lately" not in text  # novelty lives in the pull
