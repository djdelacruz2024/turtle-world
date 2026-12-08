"""shared/parity.json must match the Python formulas; the client test checks TS against it."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server" / "scripts"))

import gen_parity  # noqa: E402


def test_parity_file_is_current() -> None:
    # Within 1e-9, not exactly: sin/cos differ in the last bits between operating systems
    # (Windows vs the Linux CI runner), but a real formula change is far bigger than that.
    on_disk = json.loads(gen_parity.PARITY_FILE.read_text())
    fresh = gen_parity.build()
    assert on_disk.keys() == fresh.keys()
    for key in fresh:
        a, b = flatten(on_disk[key]), flatten(fresh[key])
        assert len(a) == len(b), f"{key}: sample count changed: run python scripts/gen_parity.py"
        worst = max(abs(x - y) for x, y in zip(a, b, strict=True))
        assert worst < 1e-9, f"{key} changed by {worst:g}: run python scripts/gen_parity.py"


def flatten(v) -> list[float]:
    return [x for item in v for x in (flatten(item) if isinstance(item, list) else [item])]


def test_mulberry32_matches_js() -> None:
    # First outputs of the JS implementation for seed 42 (computed in node).
    from app.sim.mathutil import mulberry32

    rand = mulberry32(42)
    assert [round(rand(), 12) for _ in range(3)] == [
        0.60110375192,
        0.448290558998,
        0.85246579349,
    ]
