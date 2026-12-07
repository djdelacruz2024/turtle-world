"""What each call costs, from the usage the API reports.

List prices (USD per million tokens), Anthropic first-party API, as of 2026-11-03. Haiku 5.5's
price applies to prompts up to 100K tokens; ours are ~3K. Cache writes (5-minute TTL) cost
1.25x input; cache reads are listed per model.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Price:
    input: float
    output: float
    cache_read: float

    @property
    def cache_write(self) -> float:
        return self.input * 1.25


PRICES: dict[str, Price] = {
    "claude-haiku-5-5": Price(input=0.10, output=0.50, cache_read=0.01),
    "claude-sonnet-5-5": Price(input=2.00, output=10.00, cache_read=0.10),
    "claude-opus-5-5": Price(input=4.00, output=20.00, cache_read=0.20),
}


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int = 0  # uncached input
    output_tokens: int = 0  # includes thinking
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


def price_for(model: str) -> Price:
    if model not in PRICES:
        raise ValueError(f"no price on file for {model}; add it to app/brain/pricing.py")
    return PRICES[model]


def cost_usd(model: str, u: Usage) -> float:
    p = price_for(model)
    return (
        u.input_tokens * p.input
        + u.output_tokens * p.output
        + u.cache_read_tokens * p.cache_read
        + u.cache_write_tokens * p.cache_write
    ) / 1_000_000


def worst_case_usd(model: str, prompt_tokens: int, max_output_tokens: int) -> float:
    """The most a call could cost: whole prompt uncached and written to cache, max output."""
    p = price_for(model)
    return (prompt_tokens * p.cache_write + max_output_tokens * p.output) / 1_000_000
