"""A text-only screen that plays a battle through the game server: `python -m begin.tools.screen` [E].

It is the reference for a screen in another program (the Godot screen follows it): it starts the server the way
any screen must (remote/client.py `launch`), rebuilds the picture from its changes, prints what is said, and
sends what the captain types. Nothing here touches the game in-process.

    python -m begin.tools.screen --preset dreadnought-duel
    python -m begin.tools.screen --quick 7 --script "red alert; @5; fire all phasers; @10"
    python -m begin.tools.screen --menu --script '/call tours.commission {"tour": "shakedown"}; /call tours.launch'

Typed lines go to the console as orders. Lines that start with "/" are the screen's own: /run, /pause,
/speed N, /ship (our ship from the picture), /call METHOD {params as JSON} (any method in
docs/protocol/methods.md, printing its reply), /quit. In a script, "@N" lets N seconds of battle pass (the server
runs in lockstep, so a script plays the same battle every time). A script plays in a throwaway folder, so it never
touches your settings, tours or career; --keep-saves plays it on your real ones.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shutil
import tempfile
import sys
import threading
import time
from typing import Any, TextIO

from ..remote.client import Client, Closed, ServerError, launch

SHOWN = ("Line", "Voice", "Notice", "Printout")
ALIVE_EVERY = 1.0          # seconds between `screen.alive` notices (the server's HEARTBEAT is 3)


def describe(item: dict[str, Any]) -> str | None:
    """A piece of news as one or more lines of text, or None for what a text screen doesn't show."""
    kind = item.get("kind")
    if kind == "Line":
        return str(item["text"])
    if kind == "Voice":
        return None                     # the log carries the same words as a Line
    if kind == "Notice":
        return f"! {item['text']}"
    if kind == "Printout":
        return "\n".join(f"  {x}" for x in item["lines"])
    return None


def ship_line(picture: dict[str, Any] | None) -> str:
    if picture is None:
        return "No battle under way."
    sid = picture.get("player")
    me = picture.get("own", {}).get(str(sid)) if sid is not None else None
    if me is None:
        return "No ship under command."
    return (f"{me['name']}: course {me['course']:.0f}, warp {me['warp']:.1f}, "
            f"hull {me['structure']:.0f}/{me['structure_max']:.0f}, crew {me['crew']}  (tick {picture['tick']})")


class TextScreen:
    def __init__(self, client: Client, out: TextIO = sys.stdout) -> None:
        self.client = client
        self.out = out
        self.seen = 0
        self.battle: dict[str, Any] | None = None

    def show_news(self) -> None:
        if self.client.battle is not self.battle:
            self.battle = self.client.battle
            if self.battle is not None:
                print(f"* Battle begins: {json.dumps(self.battle['start'].get('preset') or self.battle['start'])}",
                      file=self.out, flush=True)
        for item in self.client.news[self.seen:]:
            text = describe(item)
            if text:
                print(text, file=self.out, flush=True)
        self.seen = len(self.client.news)

    def command(self, line: str) -> bool:
        """Do what the captain typed. False to quit."""
        line = line.strip()
        if not line:
            return True
        c = self.client
        try:
            if line == "/quit":
                return False
            if line == "/run":
                c.call("clock.set", paused=False)
            elif line == "/pause":
                c.call("clock.set", paused=True)
            elif line.startswith("/speed"):
                c.call("clock.set", speed=float(line.split()[1]))
            elif line == "/ship":
                print(ship_line(c.picture if c.battle is not None else None), file=self.out, flush=True)
            elif line.startswith("@"):
                c.step(float(line[1:]))
            elif line.startswith("/call"):
                _, method, *rest = line.split(maxsplit=2)
                params = json.loads(rest[0]) if rest else {}
                if not isinstance(params, dict):
                    raise ValueError("params must be a JSON object")
                reply = c.call(method, **params)
                print(json.dumps(reply, indent=1)[:4000], file=self.out, flush=True)
                if method in ("battle.start", "tours.launch"):
                    c.wait_battle()
            else:
                c.say(line)
        except (ServerError, ValueError, IndexError) as e:
            print(f"! {e}", file=self.out, flush=True)
        self.show_news()
        return True


def _keyboard(lines: queue.Queue[str | None]) -> None:
    for line in sys.stdin:
        lines.put(line)
    lines.put(None)


def play(args: argparse.Namespace) -> int:
    battle = ([] if args.menu else ["--preset", args.preset] if args.preset
              else ["--quick", str(args.quick)] if args.quick is not None else ["--quick", "1"])
    if args.difficulty:
        battle += ["--difficulty", args.difficulty]
    script = [x.strip() for x in (args.script or "").split(";") if x.strip()]
    env = None
    scratch: str | None = None
    if script and not args.keep_saves:
        scratch = tempfile.mkdtemp(prefix="begin-screen-")
        env = {**os.environ, "BEGIN_HOME": scratch}         # a test run never writes the captain's saves
    client, proc = launch(battle, lockstep=bool(script), env=env)
    screen = TextScreen(client)
    screen.show_news()
    try:
        if script:
            for line in script:
                if not screen.command(line):
                    break
            print(ship_line(client.picture if client.battle is not None else None), flush=True)
            return 0
        lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=_keyboard, args=(lines,), daemon=True).start()
        print("Type orders; /run to start the battle, /quit to leave.", flush=True)
        alive = 0.0
        while True:
            client.pump(0.05)
            screen.show_news()
            now = time.monotonic()
            if now - alive >= ALIVE_EVERY:
                client.notify("screen.alive")
                alive = now
            try:
                line = lines.get_nowait()
            except queue.Empty:
                continue
            if line is None or not screen.command(line):
                return 0
    except Closed as e:
        print(f"The server has gone: {e}", flush=True)
        return 1
    finally:
        client.close()
        try:
            proc.wait(5)
        except Exception:  # noqa: BLE001 - it must not outlive its screen
            proc.kill()
        if scratch is not None:
            shutil.rmtree(scratch, ignore_errors=True)          # the throwaway saves go with the run


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m begin.tools.screen", description=__doc__.split("\n")[0])
    ap.add_argument("--preset")
    ap.add_argument("--quick", type=int)
    ap.add_argument("--menu", action="store_true", help="start at the menu, with no battle (use /call)")
    ap.add_argument("--difficulty", choices=("ensign", "captain", "admiral"))
    ap.add_argument("--script", help="orders separated by ';' ('@5' lets 5 seconds pass); runs in lockstep, in a "
                    "throwaway folder")
    ap.add_argument("--keep-saves", action="store_true", help="let a --script run use your real settings and tours")
    return play(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
