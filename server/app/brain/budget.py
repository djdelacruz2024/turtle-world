"""The spending ledger and the rules that keep him within budget.

Every API call is recorded with its real cost (from the usage the API reports). Before a call,
its worst-case cost must fit within both today's allowance (monthly cap / 30) and what's left of
the month. When either is spent, he lives on instincts until the next day (or month).
"""

import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime

from .pricing import Usage, cost_usd

SCHEMA = """
CREATE TABLE IF NOT EXISTS brain_usage (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    at            REAL NOT NULL,      -- wall clock, unix seconds
    day           TEXT NOT NULL,      -- local date, YYYY-MM-DD
    month         TEXT NOT NULL,      -- local month, YYYY-MM
    kind          TEXT NOT NULL,      -- decide | reflect | phrase
    model         TEXT NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cache_read    INTEGER NOT NULL,
    cache_write   INTEGER NOT NULL,
    cost_usd      REAL NOT NULL,
    request_id    TEXT
);
CREATE INDEX IF NOT EXISTS brain_usage_day ON brain_usage(day);
CREATE INDEX IF NOT EXISTS brain_usage_month ON brain_usage(month);
"""


def _stamp(at: float) -> tuple[str, str]:
    d = datetime.fromtimestamp(at)
    return d.strftime("%Y-%m-%d"), d.strftime("%Y-%m")


@dataclass(frozen=True, slots=True)
class Spend:
    today: float
    month: float
    daily_allowance: float
    monthly_cap: float
    calls_today: int


class Budget:
    def __init__(self, conn: sqlite3.Connection, monthly_cap_usd: float) -> None:
        self.conn = conn
        self.monthly_cap = monthly_cap_usd
        self.conn.executescript(SCHEMA)

    @property
    def daily_allowance(self) -> float:
        return self.monthly_cap / 30

    def record(
        self,
        kind: str,
        model: str,
        usage: Usage,
        request_id: str | None = None,
        at: float | None = None,
    ) -> float:
        at = at if at is not None else time.time()
        day, month = _stamp(at)
        cost = cost_usd(model, usage)
        with self.conn:
            self.conn.execute(
                "INSERT INTO brain_usage(at, day, month, kind, model, input_tokens, output_tokens,"
                " cache_read, cache_write, cost_usd, request_id)"
                " VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    at,
                    day,
                    month,
                    kind,
                    model,
                    usage.input_tokens,
                    usage.output_tokens,
                    usage.cache_read_tokens,
                    usage.cache_write_tokens,
                    cost,
                    request_id,
                ),
            )
        return cost

    def spend(self, at: float | None = None) -> Spend:
        day, month = _stamp(at if at is not None else time.time())
        today, calls = self.conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0), COUNT(*) FROM brain_usage WHERE day = ?", (day,)
        ).fetchone()
        (month_total,) = self.conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM brain_usage WHERE month = ?", (month,)
        ).fetchone()
        return Spend(today, month_total, self.daily_allowance, self.monthly_cap, calls)

    def allows(self, worst_case_usd: float, at: float | None = None) -> tuple[bool, str]:
        """Can a call that might cost up to `worst_case_usd` run now? Returns (ok, reason)."""
        if self.monthly_cap <= 0:
            return False, "budget is $0"
        s = self.spend(at)
        if s.month + worst_case_usd > self.monthly_cap:
            return False, "this month's budget is spent"
        if s.today + worst_case_usd > self.daily_allowance:
            return False, "today's budget is spent"
        return True, "ok"
