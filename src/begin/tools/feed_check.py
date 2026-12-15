"""Pressure test for the battle feed (src/begin/remote/): `python -m begin.tools.feed_check [--ticks N]`.

Every preset at every difficulty, flown by the officers and by an idle captain, for up to N ticks each. Each tick
it builds the side's picture, sends it as changes against the last one, and rebuilds it as a screen would: the
rebuilt picture must equal the real one exactly. It checks the picture holds no more than the side's sensors
show, validates every 25th picture against the committed schema when jsonschema is installed, and reports the
size of each tick's changes and the time to build and send them.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

from ..battle import start
from ..content import default_content
from ..difficulty import LEVELS
from ..presets import load_presets
from ..remote import feed
from ..remote.changes import apply, diff
from ..session.battle import BattleSession


@dataclass(frozen=True)
class Result:
    preset: str
    level: str
    officers: bool
    ticks: int
    full: int                   # bytes of the first, whole picture
    sizes: tuple[int, ...]      # bytes of each tick's changes
    times: tuple[float, ...]    # ms to build, encode and diff each tick
    mismatches: int
    leaks: int
    invalid: int


def _dumps(x: Any) -> str:
    return json.dumps(x, separators=(",", ":"))


def _validator() -> Any:
    try:
        import jsonschema
    except ImportError:
        return None
    from ..remote.schema import schema

    root = json.loads(_dumps(schema()))
    return jsonschema.Draft202012Validator({**root, **root["picture"]})


def run(preset: str, level: str, officers: bool, ticks: int) -> Result:
    p = next(x for x in load_presets() if x.id == preset)
    s = BattleSession(start(default_content(), p.setup(), level), hidden={}, llm={}, career={})
    s.subscribe(lambda n: None)
    s.paused = False
    if officers:
        s.say("number one, you have the conn")
    check = _validator()
    sent: Any = None
    screen: Any = None
    sizes: list[int] = []
    times: list[float] = []
    full = mismatches = leaks = invalid = n = 0
    while n < ticks and not s.obs.outcome.over:
        if not s.update(0.1, 1.0):
            continue
        n += 1
        t0 = time.perf_counter()
        pic = feed.picture(s, ["status"])
        now = feed.encode(pic)
        text = _dumps(now if sent is None else diff(sent, now))
        times.append((time.perf_counter() - t0) * 1000)
        now = json.loads(_dumps(now))
        if sent is None:
            full = len(text)
            screen = json.loads(text)
        else:
            sizes.append(len(text))
            screen = apply(screen, json.loads(text))
        sent = now
        mismatches += screen != now
        obs = s.obs
        leaks += (set(pic.contacts) != set(obs.contacts()) or any(c.view != obs.contact(i) for i, c in pic.contacts.items())
                  or any(x.side != obs.side for x in pic.own.values()))
        if check is not None and n % 25 == 1:
            invalid += not check.is_valid(now)
    return Result(preset, level, officers, n, full, tuple(sizes), tuple(times), mismatches, leaks, invalid)


def _pct(v: list[float] | list[int], q: float) -> float:
    s = sorted(v)
    return s[min(len(s) - 1, int(len(s) * q))] if s else 0.0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ticks", type=int, default=900)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    jobs = [(p.id, lv, off, a.ticks) for p in load_presets() for lv in LEVELS for off in (True, False)]
    with ProcessPoolExecutor(a.workers) as pool:
        results = list(pool.map(run, *zip(*jobs)))
    print(f"{'preset':18} {'level':8} {'flown by':8} {'ticks':>5} {'full KB':>7} {'chg med':>7} {'chg p99':>7} "
          f"{'ms med':>6} {'ms p95':>6}  exact  leaks  invalid")
    for r in results:
        print(f"{r.preset:18} {r.level:8} {'officers' if r.officers else 'captain':8} {r.ticks:5d} {r.full / 1000:7.1f} "
              f"{statistics.median(r.sizes) if r.sizes else 0:7.0f} {_pct(list(r.sizes), .99):7.0f} "
              f"{statistics.median(r.times):6.1f} {_pct(list(r.times), .95):6.1f}  {'yes' if not r.mismatches else r.mismatches:5}"
              f"  {r.leaks:5d}  {r.invalid:7d}")
    sizes = [x for r in results for x in r.sizes]
    times = [x for r in results for x in r.times]
    print(f"\n{len(results)} battles, {sum(r.ticks for r in results)} ticks: changes median {statistics.median(sizes):.0f} B, "
          f"p99 {_pct(sizes, .99):.0f} B, max {max(sizes)} B; time median {statistics.median(times):.1f} ms, "
          f"p95 {_pct(times, .95):.1f} ms; mismatches {sum(r.mismatches for r in results)}, "
          f"leaks {sum(r.leaks for r in results)}, invalid {sum(r.invalid for r in results)}")
    return 1 if any(r.mismatches or r.leaks or r.invalid for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
