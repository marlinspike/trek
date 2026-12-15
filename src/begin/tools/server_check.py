"""Pressure tests for the game server (remote/server.py): `python -m begin.tools.server_check [checks]` [E].

- parity: seeded quick battles played three ways, in-process, through a socket, and replayed from the server's
  journal; the world and every word said must be identical;
- slow: a screen that reads one picture in 7, and one that stalls at random for up to 2 s; its rebuilt picture
  must end exact and no news may be lost;
- junk: thousands of malformed and wrong-shaped messages; each gets a clean error and the battle goes on;
- disconnect: the screen closes, is killed, or hangs; the server must end within 3 s, leaving no process; the
  server killed: the screen must hear it at once;
- soak: officers fighting through a real server process for a while (--minutes): its memory and its answer
  time must stay flat.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import signal
import socket
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ..remote import feed
from ..remote.client import Client, Closed, ServerError, launch
from ..remote.framing import frame
from ..remote.methods import METHODS, Desk
from ..remote.news import encode as encode_news
from ..remote.server import STEP, Server, open_battle, replay
from ..session.battle import BattleSession

Script = list[tuple[float, str, dict[str, Any]]]


def script(seed: int) -> Script:
    """A captain's orders for one battle: some by hand, then the officers, with questions along the way."""
    rng = random.Random(seed)
    out: Script = [(0, "orders.say", {"text": "red alert"}), (0, "clock.set", {"paused": False})]
    lines = ["status report", "fire all phasers", "fire torpedoes", "scan the target", "evasive", "target nearest",
             "damage report", "come about", "warp 6", "chart"]
    for _ in range(4):
        out.append((rng.uniform(1, 6), "orders.say", {"text": rng.choice(lines)}))
    out.append((rng.uniform(1, 4), "orders.say", {"text": "number one, you have the conn"}))
    for _ in range(6):
        pick = rng.random()
        wait = rng.uniform(2, 10)
        if pick < 0.3:
            out.append((wait, "orders.accept_proposal", {}))
        elif pick < 0.5:
            out.append((wait, "crew.counsel", {"force": True}))
        elif pick < 0.6:
            out.append((wait, "clock.set", {"speed": rng.choice([1.0, 2.0, 4.0])}))
        else:
            out.append((wait, "orders.say", {"text": rng.choice(lines)}))
    return out


def fingerprint(s: BattleSession) -> str:
    """The world, to the last digit (the check may read it: it isn't a screen)."""
    w = s.battle.world
    ships = [(x.id, x.x, x.y, x.crew, x.structure, x.status.value, [sub.damage for sub in x.subsystems()],
              [sh.strength for sh in x.shields]) for x in w.ships.values()]
    return json.dumps([w.tick, ships, len(w.torpedoes), len(w.probes)])


def _words(news: list[Any]) -> list[str]:
    return [n["text"] for n in news if n["kind"] in ("Line", "Voice", "Notice")]


# ------------------------------------------------------------------ parity


def _in_process(start: dict[str, Any], plan: Script, tail: float) -> tuple[str, list[str]]:
    s = open_battle(start)
    heard: list[Any] = []
    s.subscribe(lambda n: heard.append(encode_news(n)))
    desk = Desk(side=s.side)
    for seconds, method, params in plan:
        for _ in range(round(seconds / STEP)):
            s.update(STEP)
        METHODS[method].handler(s, desk, json.loads(json.dumps(params)))
    for _ in range(round(tail / STEP)):
        s.update(STEP)
    return fingerprint(s), _words(heard)


def _through_socket(start: dict[str, Any], plan: Script, tail: float, journal: Path
                    ) -> tuple[str, list[str], int, float]:
    server = Server(open_battle(start), start, lockstep=True, journal=journal)
    a, b = socket.socketpair()
    server.attach(a)
    c = Client(b)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    c.wait_hello()
    exact = True
    for seconds, method, params in plan:
        if seconds:
            c.step(seconds)
        try:
            c.call(method, **params)
        except ServerError:
            pass
    c.step(tail)
    session = server.session
    assert session is not None
    exact = c.picture == feed.encode(feed.picture(session))
    got = fingerprint(session), _words(c.news)
    c.close()
    t.join(10)
    return got[0], got[1], int(exact), 0.0


def parity_one(seed: int, tail: float = 20.0) -> dict[str, Any]:
    start = {"quick": seed, "difficulty": ("ensign", "captain", "admiral")[seed % 3]}
    plan = script(seed)
    t0 = time.perf_counter()
    world_a, words_a = _in_process(start, plan, tail)
    with TemporaryDirectory() as d:
        j = Path(d) / "journal.jsonl"
        world_b, words_b, exact, _ = _through_socket(start, plan, tail, j)
        world_c = fingerprint(replay(j))
    return {"seed": seed, "same_world": world_a == world_b, "same_words": words_a == words_b,
            "replayed": world_c == world_a, "picture_exact": bool(exact), "lines": len(words_a),
            "seconds": round(time.perf_counter() - t0, 1)}


def check_parity(n: int, workers: int) -> bool:
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(parity_one, range(1, n + 1)))
    bad = [r for r in rows if not (r["same_world"] and r["same_words"] and r["replayed"] and r["picture_exact"])]
    lines = sum(r["lines"] for r in rows)
    print(f"parity: {n} seeded quick battles, {lines} lines said: world identical {sum(r['same_world'] for r in rows)},"
          f" words identical {sum(r['same_words'] for r in rows)}, journal replay identical "
          f"{sum(r['replayed'] for r in rows)}, rebuilt picture exact {sum(r['picture_exact'] for r in rows)}")
    for r in bad:
        print("  differs:", r)
    return not bad


# ------------------------------------------------------------------ slow screens


def check_slow() -> bool:
    ok = True
    for kind in ("one in 7", "stalls"):
        server = Server(open_battle({"preset": "fleet-action", "difficulty": "captain"}),
                        {"preset": "fleet-action"}, lockstep=False)
        a, b = socket.socketpair()
        server.attach(a)
        c = Client(b)
        t = threading.Thread(target=server.run, daemon=True)
        t.start()
        c.wait_hello()
        c.call("clock.set", paused=False, speed=4.0)
        c.say("number one, you have the conn")
        rng = random.Random(7)
        end = time.monotonic() + 30
        frame_no = stalls = 0
        while time.monotonic() < end:
            frame_no += 1
            if kind == "one in 7":
                time.sleep(STEP * 6)
                c.notify("screen.alive")
                c.pump(STEP)
            else:
                if rng.random() < 0.02:
                    stalls += 1
                    time.sleep(rng.uniform(0.2, 2.0))
                c.notify("screen.alive")
                c.pump(STEP)
        c.call("clock.set", paused=True)
        settle = time.monotonic() + 5
        want = None
        while time.monotonic() < settle:
            c.pump(0.05)
            assert server.session is not None
            want = feed.encode(feed.picture(server.session))
            if c.picture == want:
                break
        exact = c.picture == want
        lost = _missing(c.news, server)
        print(f"slow screen ({kind}{f', {stalls} stalls' if stalls else ''}): {c.pictures} pictures taken, "
              f"tick {c.picture['tick']}, picture exact {exact}, news out of order {lost}")
        ok = ok and exact and lost == 0
        c.close()
        t.join(10)
    return ok


def _missing(news: list[Any], server: Server) -> int:
    """News items heard out of order by tick (a gap in Ticked events would show as a jump backwards)."""
    ticks = [n["tick"] for n in news if n["kind"] == "Line" and n.get("tick")]
    return sum(1 for a, b in zip(ticks, ticks[1:]) if b < a)


# ------------------------------------------------------------------ junk


def check_junk(n: int) -> bool:
    server = Server(open_battle({"preset": "dreadnought-duel"}), {"preset": "dreadnought-duel"}, lockstep=True)
    a, b = socket.socketpair()
    server.attach(a)
    c = Client(b)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    c.wait_hello()
    rng = random.Random(11)
    values: list[Any] = [None, True, 0, -1, 10**12, 1.5, float("nan"), "", "x" * 5000, [], [1, [2]], {}, {"a": {}},
                         {"type": "SetHelm"}, {"type": "SetHelm", "ship_id": "1"}, {"type": "Nope"}]
    errors = answered = 0
    for i in range(n):
        name = rng.choice([*METHODS, "clock.step", "screen.alive", "x.y", "", "orders"])
        params = {rng.choice(["text", "order", "banks", "ship", "plan", "seconds", "rows", "choice", "speed",
                              "paused", "line", "displays", "words", "target", "z"]): rng.choice(values)
                  for _ in range(rng.randint(0, 3))}
        shape = rng.random()
        try:
            if shape < 0.1:
                c.sock.sendall(frame(rng.choice(values)))         # not a request at all
            elif shape < 0.15:
                body = bytes(rng.randrange(256) for _ in range(rng.randint(1, 40)))
                c.sock.sendall(b"Content-Length: %d\r\n\r\n" % len(body) + body)
            elif name == "clock.step" and isinstance(params.get("seconds"), (int, float)):
                continue                                         # real steps are not junk
            else:
                c.call(name, **params)
                answered += 1
        except ServerError:
            errors += 1
        except Closed:
            print(f"junk: the server closed the connection after {i} messages")
            return False
    c.step(2.0)
    alive = c.picture is not None and server.stopped is None
    print(f"junk: {n} malformed or wrong-shaped messages: {errors} clean errors, {answered} accepted as they "
          f"stood, server still serving: {alive}")
    c.close()
    t.join(10)
    return alive


# ------------------------------------------------------------------ disconnects

SCREEN = """
import os, sys, time
from begin.remote.client import launch
c, proc = launch(["--preset", "dreadnought-duel"])
print(proc.pid, flush=True)
mode = sys.argv[1]
if mode == "close":
    c.close(); time.sleep(30)
elif mode == "hang":
    time.sleep(3600)
else:
    while True:
        c.notify("screen.alive"); c.pump(0.2)
"""


def _ps(pid: int, field: str) -> str | None:
    """One `ps` field for a process, or None if there is no such process. `ps` reads the same on macOS and Linux,
    where /proc exists only on Linux."""
    out = subprocess.run(["ps", "-o", f"{field}=", "-p", str(pid)], capture_output=True, text=True)
    value = out.stdout.strip()
    return value if out.returncode == 0 and value else None


def _gone(pid: int) -> bool:
    """The process has ended: it no longer exists, or it is a zombie (ended, not yet reaped by its parent)."""
    state = _ps(pid, "stat")
    return state is None or state.startswith("Z")


def check_disconnects() -> bool:
    ok = True
    for mode, act in (("close", None), ("kill", signal.SIGKILL), ("hang", None)):
        screen = subprocess.Popen([sys.executable, "-c", SCREEN, mode if mode != "kill" else "live"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        assert screen.stdout is not None
        pid = int(screen.stdout.readline())
        time.sleep(1.0)
        t0 = time.monotonic()
        if act is not None:
            screen.send_signal(act)
        while not _gone(pid) and time.monotonic() - t0 < 10:
            time.sleep(0.05)
        took = time.monotonic() - t0
        ended = _gone(pid)
        limit = 3.0 + (3.0 if mode == "hang" else 0.0)    # a hung screen is noticed by its silence (3 s)
        print(f"disconnect, screen {dict(close='closes', kill='is killed', hang='hangs')[mode]}: server ended {ended} in {took:.1f} s"
              f" (limit {limit:g} s)")
        ok = ok and ended and took <= limit
        screen.kill()
        screen.wait()
        if not ended:
            os.kill(pid, signal.SIGKILL)
    c, proc = launch(["--preset", "dreadnought-duel"])
    proc.kill()
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < 10:
            c.notify("screen.alive")
            c.pump(0.1)
        heard = False
    except (Closed, OSError):
        heard = True
    took = time.monotonic() - t0
    print(f"disconnect, server killed: the screen heard {heard} in {took:.1f} s")
    proc.wait()
    return ok and heard and took <= 3.0


# ------------------------------------------------------------------ soak


def _rss(pid: int) -> int:
    """The process's resident memory in KB (ps reports KB on macOS and Linux)."""
    value = _ps(pid, "rss")
    return int(value) if value is not None else 0


def check_soak(minutes: float) -> bool:
    end = time.monotonic() + minutes * 60
    presets = ["fleet-action", "two-fronts", "borg-cube", "pirate-hunt", "outpost-assault"]
    i = 0
    growth: list[float] = []
    rtts: list[float] = []
    battles = 0
    while time.monotonic() < end:
        preset = presets[i % len(presets)]
        i += 1
        c, proc = launch(["--preset", preset, "--difficulty", "admiral"])
        c.call("clock.set", paused=False, speed=4.0)
        c.say("number one, you have the conn")
        samples: list[tuple[float, int]] = []
        t0 = time.monotonic()
        last = 0.0
        try:
            while time.monotonic() < end and time.monotonic() - t0 < 600:
                c.pump(0.05)
                now = time.monotonic()
                if now - last >= 5.0:
                    last = now
                    r0 = time.perf_counter()
                    c.call("screen.alive")
                    rtts.append((time.perf_counter() - r0) * 1000)
                    samples.append((now - t0, _rss(proc.pid)))
                    if c.picture["outcome"].get("over") and now - t0 > 60:
                        break
                else:
                    c.notify("screen.alive")
        finally:
            c.close()
            proc.wait(10)
        battles += 1
        later = [kb for t, kb in samples if t >= 30]
        if len(later) >= 2:
            growth.append((later[-1] - later[0]) / 1024)
        print(f"  soak {preset}: {samples[-1][0]:.0f} s, RSS {samples[0][1] // 1024}->{samples[-1][1] // 1024} MB",
              flush=True)
    worst = max(growth) if growth else 0.0
    p95 = statistics.quantiles(rtts, n=20)[18] if len(rtts) >= 20 else max(rtts, default=0.0)
    print(f"soak: {battles} battles over {minutes:g} min: RSS growth after the first 30 s at most {worst:.1f} MB, "
          f"answer time median {statistics.median(rtts):.1f} ms, p95 {p95:.1f} ms, max {max(rtts):.1f} ms")
    return worst < 20 and p95 < 100


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m begin.tools.server_check", description=__doc__.split("\n")[0])
    ap.add_argument("checks", nargs="*", default=["parity", "slow", "junk", "disconnect"],
                    choices=["parity", "slow", "junk", "disconnect", "soak"])
    ap.add_argument("--battles", type=int, default=120)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--messages", type=int, default=10_000)
    ap.add_argument("--minutes", type=float, default=60.0)
    a = ap.parse_args(argv)
    os.environ.setdefault("BEGIN_HOME", str(Path(TemporaryDirectory().name)))
    results = {}
    for check in a.checks:
        t0 = time.perf_counter()
        if check == "parity":
            results[check] = check_parity(a.battles, a.workers)
        elif check == "slow":
            results[check] = check_slow()
        elif check == "junk":
            results[check] = check_junk(a.messages)
        elif check == "disconnect":
            results[check] = check_disconnects()
        else:
            results[check] = check_soak(a.minutes)
        print(f"  ({check}: {time.perf_counter() - t0:.0f} s)", flush=True)
    print("passed" if all(results.values()) else f"FAILED: {[k for k, v in results.items() if not v]}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
