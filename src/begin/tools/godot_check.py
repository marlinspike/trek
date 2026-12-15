"""Does the Godot screen read the game exactly as Python does? `python -m begin.tools.godot_check` [E].

For each seed, the Godot screen (godot/tools/feed_dump.gd, run headless) plays a quick battle through the game
in lockstep and writes the picture it rebuilt after every step. The Python client (remote/client.py) then plays
the same battle the same way, and the two pictures are compared step by step: every key, every value. Battles
are deterministic, so any difference is a fault in one screen's reading of the feed.

    python -m begin.tools.godot_check --godot /path/to/Godot --battles 120 --seconds 30

Prints one line per battle and a summary with how long Godot took to rebuild a picture (median and p95).
Every run plays in a throwaway folder (BEGIN_HOME), never in the captain's own.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from ..remote.client import launch

STEP = 0.1                 # must match feed_dump.gd
GODOT_PROJECT = Path(__file__).resolve().parents[3] / "godot"


def python_pictures(seed: int, seconds: float, env: dict[str, str]) -> list[Any]:
    """The pictures the Python client rebuilds, one per step, for the same battle feed_dump.gd plays."""
    client, proc = launch(["--quick", str(seed)], lockstep=True, env=env)
    try:
        client.call("clock.set", paused=False)
        client.call("orders.say", text="number one, you have the conn")
        out = []
        for _ in range(round(seconds / STEP)):
            client.step(STEP)
            out.append(json.loads(json.dumps(client.picture)))      # a copy, as plain JSON values
        return out
    finally:
        client.close()
        proc.wait(10)


def godot_pictures(godot: str, seed: int, seconds: float, env: dict[str, str], folder: Path
                   ) -> tuple[list[Any], list[int]]:
    out_file = folder / f"godot-{seed}.jsonl"
    run = subprocess.run([godot, "--headless", "--path", str(GODOT_PROJECT), "-s", "res://tools/feed_dump.gd", "--",
                          f"--quick={seed}", f"--seconds={seconds}", f"--python={sys.executable}",
                          f"--out={out_file}"], env=env, capture_output=True, text=True, timeout=600)
    if run.returncode != 0 or not out_file.exists():
        raise RuntimeError(f"Godot failed on seed {seed} (exit {run.returncode}):\n{run.stderr[-2000:]}")
    pictures, decode = [], []
    with out_file.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            pictures.append(row["picture"])
            decode.append(int(row["decode_us"]))
    out_file.unlink()
    return pictures, decode


def first_difference(a: Any, b: Any, path: str = "") -> str | None:
    """Where two pictures differ, or None. Numbers compare by value (Godot reads every JSON number as a float)."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}/{k}: only in {'Python' if k in a else 'Godot'}"
            d = first_difference(a[k], b[k], f"{path}/{k}")
            if d is not None:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}: {len(a)} items in Python, {len(b)} in Godot"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_difference(x, y, f"{path}[{i}]")
            if d is not None:
                return d
        return None
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return None if a == b and type(a) is type(b) else f"{path}: {a!r} in Python, {b!r} in Godot"
    return None if a == b else f"{path}: {a!r} in Python, {b!r} in Godot"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m begin.tools.godot_check", description=__doc__.split("\n")[0])
    ap.add_argument("--godot", default=os.environ.get("GODOT", "godot"), help="the Godot 4.8 binary")
    ap.add_argument("--battles", type=int, default=120)
    ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--seconds", type=float, default=30.0, help="battle seconds per battle")
    a = ap.parse_args(argv)
    exact = 0
    decode: list[int] = []
    steps = 0
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="godot-check-") as tmp:
        folder = Path(tmp)
        for seed in range(a.first_seed, a.first_seed + a.battles):
            home = folder / f"home-{seed}"
            home.mkdir()
            env = {**os.environ, "BEGIN_HOME": str(home)}
            theirs, took = godot_pictures(a.godot, seed, a.seconds, env, folder)
            ours = python_pictures(seed, a.seconds, env)
            decode += took
            steps += len(ours)
            problem = None if len(ours) == len(theirs) else f"{len(ours)} steps in Python, {len(theirs)} in Godot"
            for i, (x, y) in enumerate(zip(ours, theirs)):
                if problem is None:
                    d = first_difference(x, y)
                    problem = None if d is None else f"step {i + 1}, tick {x.get('tick')}: {d}"
            exact += problem is None
            print(f"seed {seed}: {len(ours)} steps, {'exact' if problem is None else 'DIFFERS at ' + problem}",
                  flush=True)
    p95 = sorted(decode)[int(0.95 * (len(decode) - 1))] if decode else 0
    med = statistics.median(decode) if decode else 0
    print(f"godot_check: {exact} of {a.battles} battles exact over {steps} steps; Godot rebuilt a picture in "
          f"median {med / 1000:.2f} ms, p95 {p95 / 1000:.2f} ms ({time.monotonic() - t0:.0f} s)")
    ok = exact == a.battles
    print("passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
