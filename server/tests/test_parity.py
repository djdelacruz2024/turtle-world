"""shared/parity.json must match the Python formulas; the client test checks TS against it."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server" / "scripts"))

import gen_parity  # noqa: E402


def test_parity_file_is_current() -> None:
    on_disk = json.loads(gen_parity.PARITY_FILE.read_text())
    assert on_disk == gen_parity.build(), "terrain changed: run python scripts/gen_parity.py"


def test_mulberry32_matches_js() -> None:
    # First outputs of the JS implementation for seed 42 (computed in node).
    from app.sim.mathutil import mulberry32

    rand = mulberry32(42)
    assert [round(rand(), 12) for _ in range(3)] == [
        0.60110375192,
        0.448290558998,
        0.85246579349,
    ]
