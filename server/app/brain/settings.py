"""Brain settings, read from server/.env.

The API key is read from the .env file ONLY and handed straight to the API client. It is never
copied into the process environment, so no other program (including Claude Code, which would
otherwise bill an ANTHROPIC_API_KEY it finds to the API instead of the owner's plan) can see it.
Do not set ANTHROPIC_API_KEY as a system or user environment variable.
"""

import os
from dataclasses import dataclass
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

DEFAULT_MODEL = "claude-haiku-5-5"


def read_env_file(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE parser: comments, blank lines and optional quotes. No interpolation."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _float(v: str | None, default: float) -> float:
    try:
        return float(v) if v not in (None, "") else default
    except ValueError:
        return default


@dataclass(frozen=True, slots=True)
class BrainSettings:
    api_key: str | None
    model: str = DEFAULT_MODEL
    monthly_budget_usd: float = 5.0
    kill_switch: bool = False
    decision_seconds: float = 180.0  # at most one AI decision this often (plus notable moments)
    reflection_seconds: float = 3600.0  # reflect on his recent life this often

    @property
    def enabled(self) -> bool:
        return bool(self.api_key) and not self.kill_switch and self.monthly_budget_usd > 0

    def status(self) -> str:
        if self.kill_switch:
            return "paused (kill switch)"
        if not self.api_key:
            return "instincts only (no API key)"
        if self.monthly_budget_usd <= 0:
            return "instincts only (budget is $0)"
        return "ai"

    @classmethod
    def load(cls, path: Path | None = None) -> "BrainSettings":
        # Looked up at call time (not as a default argument) so tests can point it elsewhere.
        env = read_env_file(path or ENV_FILE)
        # The kill switch may also be thrown from the shell, for emergencies.
        kill = os.environ.get("TURTLE_KILL_SWITCH") or env.get("TURTLE_KILL_SWITCH", "0")
        return cls(
            api_key=env.get("ANTHROPIC_API_KEY") or None,
            model=env.get("TURTLE_BRAIN_MODEL") or DEFAULT_MODEL,
            monthly_budget_usd=_float(env.get("TURTLE_MONTHLY_BUDGET_USD"), 5.0),
            kill_switch=kill.strip() in ("1", "true", "yes", "on"),
            decision_seconds=_float(env.get("TURTLE_DECISION_SECONDS"), 180.0),
            reflection_seconds=_float(env.get("TURTLE_REFLECTION_SECONDS"), 3600.0),
        )

    @classmethod
    def disabled(cls) -> "BrainSettings":
        return cls(api_key=None)
