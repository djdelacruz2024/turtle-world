"""Writes shared/parity.json: sample values the TypeScript client must reproduce exactly.

The server decides where the turtle stands; the client draws the hills he stands on.
If the two terrain formulas drift apart, he floats or sinks. Run after changing terrain:

    python scripts/gen_parity.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))

from app.sim.mathutil import mulberry32  # noqa: E402
from app.sim.terrain import ground_y, height_at  # noqa: E402
from app.sim.weather import sun_elevation  # noqa: E402

PARITY_FILE = ROOT / "shared" / "parity.json"


def build() -> dict:
    points = [(x * 1.7 - 30, z * 2.3 - 30) for x in range(36) for z in range(27)]
    rand = mulberry32(42)
    return {
        "terrain": [[x, z, height_at(x, z), ground_y(x, z)] for x, z in points],
        "sun": [[t / 4, sun_elevation(t / 4)] for t in range(96)],
        "mulberry32_seed42": [rand() for _ in range(20)],
    }


if __name__ == "__main__":
    PARITY_FILE.write_text(json.dumps(build()) + "\n")
    print(f"wrote {PARITY_FILE}")
