"""The brain: when he thinks, what he's asked, and what happens with the answer.

- Deciding: when his instincts are about to pick his next activity, and it's been long enough
  since he last thought (or something notable just happened), the world pauses for a moment and
  asks the brain to choose from a shortlist. If the brain can't answer in time, is over budget,
  or errors, his instincts choose instead. He never waits on the brain for long.
- Reflecting: about once an hour he looks back on what happened, updates what he believes about
  himself, and (the first time) chooses his own name.
- Phrasing: when he asks for something, the brain puts the request in his own words.

All calls run as background tasks on the server's event loop, so the world keeps ticking.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any

from . import prompts
from .budget import Budget
from .client import AnthropicBrainClient, BrainClient, BrainError
from .pricing import worst_case_usd
from .settings import BrainSettings

if TYPE_CHECKING:
    from ..sim.world import World
    from ..store import Store

log = logging.getLogger("turtle.brain")

DECIDE_MAX_TOKENS = 1024
REFLECT_MAX_TOKENS = 1500
PHRASE_MAX_TOKENS = 600
ERROR_BACKOFF_SECONDS = 120.0
# Notable moments can prompt a thought early, but never closer together than this.
NOTABLE_MIN_GAP_SECONDS = 60.0
MEMORY_WINDOW = 400  # recent events considered when recalling


def estimate_tokens(text: str) -> int:
    """Conservative: real tokenizers average ~4 chars/token in English; assume 3."""
    return len(text) // 3 + 50


class Brain:
    def __init__(
        self,
        settings: BrainSettings,
        store: Store,
        client: BrainClient | None = None,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.settings = settings
        self.store = store
        self.budget = Budget(store.conn, settings.monthly_budget_usd)
        if client is None and settings.enabled and settings.api_key:
            client = AnthropicBrainClient(settings.api_key, settings.model)
        self.client = client
        self.monotonic = monotonic
        self.wall = wall
        self.tasks: set[asyncio.Task[None]] = set()
        self.busy: set[str] = set()  # "decide" | "reflect" | "phrase"
        self.last_decision = -math.inf
        self.backoff_until = -math.inf
        self.fatal: str | None = None
        self.last_error: str | None = None
        self.sent_token: int | None = None

    # ------------------------------------------------------------------ status

    @property
    def model(self) -> str:
        return self.client.model if self.client else self.settings.model

    def _available(self) -> tuple[bool, str]:
        if self.settings.kill_switch:
            return False, "paused (kill switch)"
        if self.client is None:
            return False, self.settings.status()
        if self.fatal:
            return False, f"stopped: {self.fatal}"
        if self.monotonic() < self.backoff_until:
            return False, f"resting after an error ({self.last_error})"
        return True, "ai"

    def status(self) -> str:
        ok, why = self._available()
        if not ok:
            return why
        allowed, reason = self.budget.allows(self._worst("decide", 4000), self.wall())
        return "ai" if allowed else f"instincts only ({reason})"

    def view(self) -> dict[str, Any]:
        s = self.budget.spend(self.wall())
        return {
            "status": self.status(),
            "model": self.model,
            "spentToday": round(s.today, 4),
            "spentMonth": round(s.month, 4),
            "dailyAllowance": round(s.daily_allowance, 4),
            "monthlyCap": s.monthly_cap,
            "callsToday": s.calls_today,
        }

    def _worst(self, kind: str, prompt_tokens: int) -> float:
        max_out = {
            "decide": DECIDE_MAX_TOKENS,
            "reflect": REFLECT_MAX_TOKENS,
            "phrase": PHRASE_MAX_TOKENS,
        }[kind]
        return worst_case_usd(self.model, prompt_tokens, max_out)

    # ------------------------------------------------------------------ wiring

    def attach(self, world: World) -> None:
        world.brain_gate = self.gate

    def gate(self, world: World) -> bool:
        """Should he think this decision over (instead of going on instinct)?"""
        if not self._available()[0] or "decide" in self.busy:
            return False
        since = self.monotonic() - self.last_decision
        wait = NOTABLE_MIN_GAP_SECONDS if world.notable else self.settings.decision_seconds
        if since < wait:
            return False
        return self.budget.allows(self._worst("decide", 4000), self.wall())[0]

    def step(self, world: World) -> None:
        """Called after every world tick: start whatever thinking is due."""
        if not self._available()[0]:
            return
        a = world.awaiting
        if a is not None and a.token != self.sent_token and "decide" not in self.busy:
            self.sent_token = a.token
            self._spawn("decide", self._decide(world, a.token, a.options))
        if (
            "reflect" not in self.busy
            and self.wall() - world.last_reflection_wall >= self.settings.reflection_seconds
        ):
            self._spawn("reflect", self._reflect(world))
        req = world.open_request()
        if req and not req.phrased and "phrase" not in self.busy:
            self._spawn("phrase", self._phrase(world, req.id, req.thing, req.text))

    def _spawn(self, kind: str, coro: Coroutine[Any, Any, None]) -> None:
        self.busy.add(kind)
        task = asyncio.get_running_loop().create_task(coro, name=f"brain-{kind}")
        self.tasks.add(task)

        def done(t: asyncio.Task[None]) -> None:
            self.tasks.discard(t)
            self.busy.discard(kind)

        task.add_done_callback(done)

    async def stop(self) -> None:
        for t in list(self.tasks):
            t.cancel()
        for t in list(self.tasks):
            try:
                await t
            except BaseException:  # noqa: BLE001 - cancelled or failed; either way, we're stopping
                pass

    # ------------------------------------------------------------------ calls

    async def _call(self, kind: str, system: str, user: str, schema: type, max_tokens: int) -> Any:
        """One budgeted call. Returns the parsed answer, or None if it can't/shouldn't be used."""
        assert self.client is not None
        allowed, reason = self.budget.allows(
            self._worst(kind, estimate_tokens(system + user)), self.wall()
        )
        if not allowed:
            log.info("skipping %s: %s", kind, reason)
            return None
        try:
            result = await self.client.call(system, user, schema, max_tokens)
        except BrainError as e:
            self.last_error = str(e)
            if e.fatal:
                self.fatal = str(e)
                log.error("brain stopped: %s", e)
            else:
                self.backoff_until = self.monotonic() + ERROR_BACKOFF_SECONDS
                log.warning("brain call failed (%s); resting %ss", e, ERROR_BACKOFF_SECONDS)
            return None
        cost = self.budget.record(kind, self.model, result.usage, result.request_id, self.wall())
        log.info(
            "%s: $%.5f (in %d, cached %d, out %d) %s",
            kind,
            cost,
            result.usage.input_tokens,
            result.usage.cache_read_tokens,
            result.usage.output_tokens,
            result.stop_reason,
        )
        return result.answer

    def _memories(self, world: World, k: int) -> list[str]:
        events = self.store.recent_events(MEMORY_WINDOW)
        return prompts.recall(events, world.day, world.time_of_day, k)

    async def _decide(self, world: World, token: int, shortlist: list) -> None:
        try:
            options = prompts.options_for(world, shortlist)
            system = prompts.system_prompt(world.name, world.inner.personality)
            user = prompts.decision_prompt(world, options, self._memories(world, 10))
            answer = await self._call("decide", system, user, prompts.Decision, DECIDE_MAX_TOKENS)
            if answer is not None and 1 <= answer.choice <= len(options):
                world.accept_choice(token, answer.choice - 1, prompts.clean_thought(answer.thought))
            else:
                world.instinct_choice(token)
        except Exception:
            log.exception("decide failed")
            world.instinct_choice(token)
        finally:
            self.last_decision = self.monotonic()

    async def _reflect(self, world: World) -> None:
        try:
            system = prompts.system_prompt(world.name, world.inner.personality)
            user = prompts.reflection_prompt(world, self._memories(world, 20))
            answer = await self._call(
                "reflect", system, user, prompts.Reflection, REFLECT_MAX_TOKENS
            )
            # Even a skipped or failed reflection waits a full interval before trying again.
            world.last_reflection_wall = self.wall()
            if answer is not None:
                world.reflect(
                    summary=prompts.clean_thought(answer.summary),
                    beliefs=prompts.clean_beliefs(answer.beliefs),
                    name=prompts.clean_name(answer.name) if not world.name else None,
                )
        except Exception:
            log.exception("reflect failed")
            world.last_reflection_wall = self.wall()

    async def _phrase(self, world: World, request_id: str, thing: str, reason: str) -> None:
        try:
            system = prompts.system_prompt(world.name, world.inner.personality)
            user = prompts.phrasing_prompt(world, thing, reason)
            answer = await self._call("phrase", system, user, prompts.Phrasing, PHRASE_MAX_TOKENS)
            text = prompts.clean_thought(answer.text) if answer is not None else None
            world.rephrase_request(request_id, text)
        except Exception:
            log.exception("phrase failed")
            world.rephrase_request(request_id, None)
