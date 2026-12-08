"""Talking to the model.

`AnthropicBrainClient` is the real one (official SDK, structured outputs). `FakeBrainClient`
answers instantly and for free; tests and dry runs use it, so nothing is spent until the owner
puts a key in server/.env.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from .pricing import Usage


class BrainError(Exception):
    """A call didn't produce a usable answer. `fatal` means stop trying (e.g. bad API key)."""

    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


@dataclass(slots=True)
class CallResult[T: BaseModel]:
    answer: T | None  # None if the model declined (refusal) or the answer didn't parse
    usage: Usage
    request_id: str | None = None
    stop_reason: str | None = None
    model: str | None = None  # the model that actually served the request


class BrainClient(Protocol):
    model: str

    async def call[T: BaseModel](
        self, system: str, user: str, schema: type[T], max_tokens: int
    ) -> CallResult[T]: ...


class AnthropicBrainClient:
    """The real brain: Claude through the official SDK."""

    def __init__(
        self, api_key: str, model: str, timeout: float = 30.0, effort: str = "low"
    ) -> None:
        import anthropic  # imported here so the server runs without the SDK when the brain is off

        self._anthropic = anthropic
        # The key is passed explicitly; the SDK never looks for one in the environment here.
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=2)
        self.model = model
        self.effort = effort

    async def call[T: BaseModel](
        self, system: str, user: str, schema: type[T], max_tokens: int
    ) -> CallResult[T]:
        a = self._anthropic
        try:
            response = await self._client.messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                # The system prompt is stable, so it's cached: later calls read it at ~10% price.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                # Small choices don't need deep thought: low effort keeps thinking tokens few.
                output_config={"effort": self.effort},
                output_format=schema,
            )
        except a.AuthenticationError as e:
            raise BrainError("the API key was rejected", fatal=True) from e
        except a.PermissionDeniedError as e:
            raise BrainError("the API key isn't allowed to use this model", fatal=True) from e
        except a.NotFoundError as e:
            raise BrainError(f"model not found: {self.model}", fatal=True) from e
        except a.BadRequestError as e:
            # Usually means the request itself is wrong, or the account is out of credit.
            raise BrainError(f"request rejected: {e.message}", fatal=True) from e
        except a.RateLimitError as e:
            raise BrainError("rate limited") from e
        except a.APIStatusError as e:
            raise BrainError(f"API error {e.status_code}") from e
        except a.APIConnectionError as e:
            raise BrainError("couldn't reach the API (offline?)") from e

        u = response.usage
        usage = Usage(
            input_tokens=u.input_tokens or 0,
            output_tokens=u.output_tokens or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        )
        answer = (
            None if response.stop_reason in ("refusal", "max_tokens") else response.parsed_output
        )
        return CallResult(answer, usage, response._request_id, response.stop_reason, response.model)


@dataclass
class FakeBrainClient:
    """A free, instant stand-in. `respond` maps (schema, user prompt) to an answer."""

    respond: Callable[[type[BaseModel], str], Any]
    model: str = "claude-haiku-5-5"
    usage: Usage = field(default_factory=lambda: Usage(400, 150, 1100, 0))
    calls: list[tuple[str, str]] = field(default_factory=list)  # (system, user) per call
    fail_with: BrainError | None = None

    async def call[T: BaseModel](
        self, system: str, user: str, schema: type[T], max_tokens: int
    ) -> CallResult[T]:
        self.calls.append((system, user))
        if self.fail_with:
            raise self.fail_with
        return CallResult(self.respond(schema, user), self.usage, "req_fake", "end_turn")
