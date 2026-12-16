"""The game as a server: screens in other programs watch and command it over a socket [E].

`python -m begin --serve` runs the game with no window: from its main menu, or straight into one battle
(`--preset`, `--quick`, `--patrol`). A screen (the Godot screen, or the text screen in tools/screen.py) starts it
with two things in its environment: `BEGIN_SCREEN`, the host:port where the screen listens, and `BEGIN_TOKEN`, a
one-time password. The server connects back and its first message, `server.hello`, carries the password, so the
screen knows it is talking to the server it started. When the last screen closes its end, or its process dies,
the server ends.

The conversation (each message framed as in remote/framing.py, and JSON-RPC 2.0 inside):

- server → screen `server.hello`: the password, protocol and game versions, lockstep or not, whether a battle
  is under way and whether the menu services (remote/outside.py) are offered;
- server → screen `battle.started` {start, content, side, catalogue} when a battle begins, and `battle.ended`
  {why} when the screens leave it;
- server → screen `battle.picture` {full} once, then {tick, changes} as the battle moves (remote/changes.py);
- server → screen `battle.news` {items}: the officers' words, sounds, printouts, each tick's events;
- screen → server: the menu services in remote/outside.py, the battle methods in remote/methods.py, and
  `clock.step` (lockstep only) and `screen.alive`.

docs/protocol/README.md walks through it for someone writing a screen; docs/protocol/methods.md lists every
method (remote/reference.py writes it).

Several screens may be attached at once, each bound to a side; each gets its own picture and changes, so a
second screen (a second monitor now, a second player later) costs one more picture a tick. Nothing here assumes
the screen is on the same machine; the address comes from the screen.

The server keeps the battle's clock. In real time it steps the session in fixed slices of `STEP` seconds, so a
battle is a pure function of its start and of which orders arrived in which slice: the journal records exactly
that (config/logs/journal-*.jsonl) and `replay` plays it again. In lockstep the screen says how far to go
(`clock.step`), which is how tests and video capture get the same battle every time.

A screen that falls behind skips pictures, never news: its next changes are against the last picture it was
sent, so nothing is lost. A screen silent for `HEARTBEAT` seconds in real time is taken to have hung.
"""

from __future__ import annotations

import contextlib
import json
import os
import selectors
import socket
import sys
import time
import traceback
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

from .. import __version__
from ..battle import BattleSetup
from ..session.battle import BattleSession
from ..settings import Settings
from ..session.news import News
from . import catalogue as cat
from . import feed
from . import news as wire_news
from .changes import diff
from .framing import BadMessage, FrameError, Reader, frame
from .methods import METHODS, Desk, ParamError
from .outside import OUTSIDE, NotNow, Outside, session_start
from .voice import VOICE, VoiceDesk
from .schema import PROTOCOL_VERSION, digest
from .values import JSON

STEP = 1 / 60                  # [E] seconds of battle per session update: the Pygame screen updates at 60 frames
MAX_CATCH_UP = 12              # [E] updates in one go after a stall, before the clock gives up the lost time
HEARTBEAT = 3.0                # [E] seconds a screen may say nothing in real time before it is taken to have hung
SKIP_PICTURES = 256 * 1024     # [E] bytes still unsent to a screen above which it gets no new picture this tick
DROP = 32 * 1024 * 1024        # [E] bytes unsent above which a screen is dropped as hopelessly behind
IDLE_PICTURE = 0.25            # [E] seconds between pictures while paused, for words that arrive in a pause

PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603
NOT_NOW = -32001               # the method exists but can't be used now (clock.step in real time)

Start = dict[str, Any]
MARK_EVERY = 60                  # updates between the journal's time marks (one second)


# ------------------------------------------------------------------ one screen


@dataclass(eq=False)
class Screen:
    sock: socket.socket
    desk: Desk
    name: str = "screen"
    reader: Reader = field(default_factory=Reader)
    out: bytearray = field(default_factory=bytearray)
    heard: float = field(default_factory=time.monotonic)
    gone: str | None = None              # why it was let go, once it was

    def queue(self, message: JSON) -> None:
        self.out += frame(message)


# ------------------------------------------------------------------ the server


class Server:
    """Any number of screens; a battle when one is under way, the menus and tours when not."""

    def __init__(self, session: BattleSession | None = None, start: Start | None = None, *,
                 lockstep: bool = False, journal: Path | None = None, heartbeat: float = HEARTBEAT,
                 outside: Outside | None = None, logs: Path | None = None) -> None:
        self.lockstep = lockstep
        self.heartbeat = heartbeat
        self.outside = outside
        self.logs = logs                 # where a battle begun later keeps its journal (None: no journal)
        self.screens: list[Screen] = []
        self.sel = selectors.DefaultSelector()
        self.session: BattleSession | None = None
        self.start: Start = {}
        self.n = 0                       # session updates this battle: the journal's clock
        self.carry = 0.0                 # lockstep: seconds asked for but not yet a whole STEP
        self.ticks_sent = -1
        self.news: list[News] = []
        self.catalogue: JSON = None
        self.content_digest = ""
        self._journal: IO[str] | None = None
        self.journal_path: Path | None = None
        self._clock = time.monotonic()
        self._idle = 0.0
        self._dirty = False              # an order changed the game since the last pictures went
        self._proposal_age: float | None = None   # the age of the officer's question in the last pictures sent
        self.stopped: str | None = None
        # the captain's spoken orders and the officers' voices, with the game's settings (defaults, voices off,
        # when there is no menu service to keep them)
        self.voice = VoiceDesk(outside.settings, outside.save_settings) if outside is not None else \
            VoiceDesk(Settings())
        if session is not None:
            self.begin_battle(session, start or {}, journal=journal)

    # -------------------------------------------------------------- the battle

    def begin_battle(self, session: BattleSession, start: Start, journal: Path | None = None,
                     carried: Replayed | None = None) -> None:
        """A battle begins: every screen hears `battle.started` with its catalogue, then its whole picture.
        `carried` is a battle picked up from the journal of a server that stopped part way (`--resume`): its
        journal goes on in a new file, from the old one's lines, so a second stop can be picked up too."""
        if self.session is not None:
            self.end_battle("another battle began")
        self.session, self.start = session, start
        self.carry = 0.0
        self.n, self.ticks_sent, self._dirty = carried.n if carried else 0, -1, False
        self.news = []
        session.subscribe(self.news.append)
        obs = session.obs
        self.catalogue = cat.encode(cat.catalogue(obs.content, obs.rules))
        self.content_digest = digest(self.catalogue)
        if journal is None and self.logs is not None:
            journal = journal_path(self.logs)
        self.journal_path = journal
        if journal is not None:
            journal.parent.mkdir(parents=True, exist_ok=True)
            self._journal = journal.open("w", encoding="utf-8")
            if carried is not None:
                for line in carried.lines:
                    self._write(line)
                self._write({"resumed": self.n, "from": carried.path.name})
            else:
                # the start says whether decisive moments slow the battle: they change how many ticks each update
                # runs, so a replay must slow for the same ones
                head = dict(start, moments=True) if session.moments.enabled else dict(start)
                self._write({"journal": 1, "protocol": PROTOCOL_VERSION, "game": __version__, "start": head})
        if self.screens:                 # else the opening lines wait for the first screen to attach
            held = self._held()
            for s in self.screens:
                self._welcome(s, held)
        self._clock = time.monotonic()

    def _welcome(self, screen: Screen, held: list[News]) -> None:
        assert self.session is not None
        screen.desk.side = self.session.side
        screen.desk.sent = None
        screen.queue(_notice("battle.started", {
            "start": self.start, "content": self.content_digest, "side": self.session.side,
            "catalogue": self.catalogue, "resumed": self.n > 0}))
        self._send_news(screen, held)
        self._picture(screen, whole=True)
        self._flush(screen)

    def end_battle(self, why: str, finished: bool = True) -> None:
        """The battle is over for the screens (they left it): close it and its journal, tell them. A battle not
        `finished` (its last screen hung or dropped) keeps its journal open-ended, so `--resume` picks it up."""
        session = self.session
        if session is None:
            return
        self._broadcast()
        if finished:
            self._write({"end": self.n, "tick": session.obs.tick, "why": why})
        else:
            self._write({"n": self.n, "cut": why})       # a mark: the battle resumes from here
        if self._journal is not None:
            self._journal.close()
            self._journal = None
        self.session = None
        session.close()
        for s in list(self.screens):
            s.desk.sent = None
            s.queue(_notice("battle.ended", {"why": why}))
            self._flush(s)

    # -------------------------------------------------------------- screens

    def attach(self, sock: socket.socket, side: int | None = None, token: str | None = None,
               name: str = "screen") -> Screen:
        """Take on a connected screen, bound to `side` (the battle's own side if None): greet it, and if a battle
        is under way, send it the battle. A side with no session here is refused: one battle is one side's
        session for now."""
        if self.session is not None:
            side = self.session.side if side is None else side
            if side != self.session.side:
                raise ValueError(f"this battle has no session for side {side}")
        sock.setblocking(False)
        screen = Screen(sock, Desk(side=side if side is not None else 0), name=name)
        self.screens.append(screen)
        self.sel.register(sock, selectors.EVENT_READ, screen)
        screen.queue(_notice("server.hello", {
            "token": token, "protocol": PROTOCOL_VERSION, "game": __version__, "lockstep": self.lockstep,
            "step": STEP, "battle": self.session is not None, "outside": self.outside is not None}))
        if self.session is not None:
            self._welcome(screen, self._held() if len(self.screens) == 1 else [])
        self._flush(screen)
        return screen

    def _held(self) -> list[News]:
        """News from before the first screen came (the session's opening lines). A later screen starts from the
        picture alone."""
        held, self.news[:] = list(self.news), []
        return held

    def detach(self, screen: Screen, why: str, hung: bool = False) -> None:
        """Let `screen` go. One that `hung` (silent, or too far behind) didn't leave the battle: if it was the last,
        the battle's journal stays open-ended, so the screen, started again, picks the battle up (`--resume`)."""
        if screen.gone is not None:
            return
        screen.gone = why
        with contextlib.suppress(KeyError, ValueError):
            self.sel.unregister(screen.sock)
        with contextlib.suppress(OSError):
            screen.sock.close()
        self.screens.remove(screen)
        if not self.screens:
            self.stop(f"the last screen went ({why})", finished=not hung)

    # -------------------------------------------------------------- the loop

    def run(self, should_stop: Callable[[], str | None] = lambda: None) -> str:
        """Serve until there are no screens, or `should_stop` gives a reason. Returns why it stopped."""
        while self.stopped is None:
            why = should_stop()
            if why:
                self.stop(why)
                break
            self.poll(STEP)
        return self.stopped or "stopped"

    def poll(self, timeout: float) -> None:
        """Hear the screens for up to `timeout` seconds, then move the battle on in real time and tell them."""
        self._hear(timeout)
        if self.stopped is not None:
            return
        if not self.lockstep:
            now = time.monotonic()
            due = int((now - self._clock) / STEP)
            if due > MAX_CATCH_UP:
                self._clock = now - MAX_CATCH_UP * STEP     # a stall: the battle doesn't race to catch up
                due = MAX_CATCH_UP
            for _ in range(due):
                self._update()
            self._clock += due * STEP
            for s in list(self.screens):
                if self.heartbeat and now - s.heard > self.heartbeat:
                    self.detach(s, f"silent for {self.heartbeat:g} seconds", hung=True)
        self._broadcast()

    def _update(self) -> None:
        if self.session is not None:
            self.session.update(STEP)
            self.n += 1
            if self.n % MARK_EVERY == 0:
                self._write({"n": self.n})   # a mark: a server that stops loses at most this much of the battle

    def _hear(self, timeout: float) -> None:
        wanted = {s.sock: s for s in self.screens}
        for s in self.screens:
            events = selectors.EVENT_READ | (selectors.EVENT_WRITE if s.out else 0)
            with contextlib.suppress(KeyError, ValueError):
                self.sel.modify(s.sock, events, s)
        if not wanted:
            return
        for key, mask in self.sel.select(timeout):
            screen: Screen = key.data
            if screen.gone is not None:
                continue
            if mask & selectors.EVENT_WRITE:
                self._flush(screen)
            if mask & selectors.EVENT_READ and screen.gone is None:
                self._read(screen)

    def _read(self, screen: Screen) -> None:
        try:
            data = screen.sock.recv(65536)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as e:
            self.detach(screen, f"read failed: {e}")
            return
        if not data:
            self.detach(screen, "it closed the connection")
            return
        screen.heard = time.monotonic()
        try:
            messages = screen.reader.feed(data)
        except FrameError as e:
            screen.queue(_error(None, PARSE_ERROR, f"Not a framed message: {e}"))
            self._flush(screen)
            self.detach(screen, f"broken framing: {e}")
            return
        for m in messages:
            if screen.gone is not None:
                return
            self._handle(screen, m)
        self._flush(screen)

    # -------------------------------------------------------------- messages

    def _handle(self, screen: Screen, m: Any) -> None:
        if isinstance(m, BadMessage):
            screen.queue(_error(None, PARSE_ERROR, f"Not JSON: {m.why}"))
            return
        if not isinstance(m, dict) or m.get("jsonrpc") != "2.0" or not isinstance(m.get("method"), str):
            rid = m.get("id") if isinstance(m, dict) and _is_id(m.get("id")) else None
            screen.queue(_error(rid, INVALID_REQUEST, "Not a JSON-RPC 2.0 request or notice."))
            return
        rid = m.get("id")
        if "id" in m and not _is_id(rid):
            screen.queue(_error(None, INVALID_REQUEST, "An id must be text or a whole number."))
            return
        params = m.get("params", {})
        if params is None:
            params = {}
        if not isinstance(params, dict):
            if "id" in m:
                screen.queue(_error(rid, INVALID_PARAMS, "params must be an object"))
            return
        name: str = m["method"]
        try:
            result = self._call(screen, name, params)
        except ParamError as e:
            if "id" in m:
                screen.queue(_error(rid, INVALID_PARAMS, f"{name}: {e}"))
            return
        except _NoMethod:
            if "id" in m:
                screen.queue(_error(rid, NO_METHOD, f"No method called {name!r}."))
            return
        except _NotNow as e:
            if "id" in m:
                screen.queue(_error(rid, NOT_NOW, str(e)))
            return
        except Exception as e:  # noqa: BLE001 - a fault in the game answers this request; the battle goes on
            traceback.print_exc(file=sys.stderr)
            if "id" in m:
                screen.queue(_error(rid, INTERNAL, f"{name} failed: {type(e).__name__}: {e}"))
            return
        if "id" in m:
            screen.queue({"jsonrpc": "2.0", "id": rid, "result": result})

    def _call(self, screen: Screen, name: str, params: dict[str, Any]) -> JSON:
        if name == "screen.alive":
            return None
        if name in VOICE:
            return VOICE[name].handler(self.voice, self.session, params)
        if self.outside is not None and name in OUTSIDE:
            return OUTSIDE[name].handler(self.outside, self, screen.desk, params)
        method = METHODS.get(name)
        if name != "clock.step" and method is None:
            raise _NoMethod(name)
        session = self.session
        if session is None:
            raise _NotNow(f"{name} needs a battle, and none is under way")
        if name == "clock.step":
            if not self.lockstep:
                raise _NotNow("clock.step is only for a server started in lockstep")
            seconds = params.get("seconds")
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 < seconds <= 60:
                raise ParamError("'seconds' must be a number from 0 to 60")
            # a screen at 60 frames asks for STEP each frame, but a slower or faster one asks for less or more:
            # what doesn't make a whole update is carried to the next call, or small steps would never move
            self.carry += seconds
            due = int(self.carry / STEP + 1e-9)
            self.carry = max(0.0, self.carry - due * STEP)
            for _ in range(due):
                self._update()
                self._broadcast()
            return {"tick": session.obs.tick if self.session is not None else None, "n": self.n}
        assert method is not None
        result = method.handler(session, screen.desk, params)
        if method.changes:
            self._dirty = True
            self._write({"n": self.n, "tick": session.obs.tick, "side": screen.desk.side,
                         "method": name, "params": params})
        return result

    # -------------------------------------------------------------- telling the screens

    def _broadcast(self) -> None:
        if self.session is not None:
            for item in self.news:
                self.voice.news(item)
            self.voice.proposal(self.session.proposal)
            self._send_battle()
        said = self.voice.take()            # after the news, so the answer to `speak on` follows the order's echo
        for s in list(self.screens):
            for name, params in said:
                s.queue(_notice(name, params))
            if said:
                self._flush(s)

    def _send_battle(self) -> None:
        assert self.session is not None
        news, self.news[:] = list(self.news), []
        tick = self.session.obs.tick
        now = time.monotonic()
        # an officer's question counts down in wall-clock time, not ticks: a new age is a new picture
        age = self.session.proposal.age if self.session.proposal is not None else None
        moved = tick != self.ticks_sent or self._dirty or age != self._proposal_age
        self._proposal_age = age
        idle = not moved and now - self._idle >= IDLE_PICTURE
        self._dirty = False
        for s in list(self.screens):
            self._send_news(s, news)
            if moved or idle or news or s.desk.behind:
                self._picture(s)
            self._flush(s)
        if moved or idle or news:
            self._idle = now
        self.ticks_sent = tick

    def _send_news(self, screen: Screen, news: list[News]) -> None:
        if news:
            screen.queue(_notice("battle.news", {"items": [wire_news.encode(n) for n in news]}))

    def _picture(self, screen: Screen, whole: bool = False) -> None:
        if self.session is None:
            return
        if not whole and len(screen.out) > SKIP_PICTURES:
            screen.desk.behind = True  # skip this picture: the next changes, once it catches up, cover it
            return
        screen.desk.behind = False
        now = feed.encode(feed.picture(self.session, screen.desk.watching))   # lists and text keys, as sent
        if whole or screen.desk.sent is None:
            screen.queue(_notice("battle.picture", {"tick": now["tick"], "full": now}))
        else:
            changes = diff(screen.desk.sent, now)
            if changes == {}:
                return
            screen.queue(_notice("battle.picture", {"tick": now["tick"], "changes": changes}))
        screen.desk.sent = now

    def _flush(self, screen: Screen) -> None:
        while screen.out and screen.gone is None:
            try:
                sent = screen.sock.send(screen.out)
            except (BlockingIOError, InterruptedError):
                break
            except OSError as e:
                self.detach(screen, f"write failed: {e}")
                return
            del screen.out[:sent]
        if len(screen.out) > DROP:
            self.detach(screen, "too far behind", hung=True)

    # -------------------------------------------------------------- the end

    def stop(self, why: str, finished: bool = True) -> None:
        if self.stopped is not None:
            return
        self.stopped = why
        self.end_battle(why, finished)
        self.voice.close()
        for s in list(self.screens):
            s.queue(_notice("server.bye", {"why": why}))
            with contextlib.suppress(OSError):
                s.sock.setblocking(True)
                s.sock.settimeout(1.0)
                s.sock.sendall(s.out)
            self.detach(s, why)

    def _write(self, entry: JSON) -> None:
        if self._journal is not None:
            self._journal.write(json.dumps(entry, separators=(",", ":")) + "\n")
            self._journal.flush()


class _NoMethod(Exception):
    pass


_NotNow = NotNow


def _is_id(v: object) -> bool:
    return isinstance(v, str) or (isinstance(v, int) and not isinstance(v, bool))


def _notice(method: str, params: JSON) -> JSON:
    return {"jsonrpc": "2.0", "method": method, "params": params}


def _error(rid: object, code: int, message: str) -> JSON:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


# ------------------------------------------------------------------ starting a battle


def open_battle(start: Start, config: Path | None = None, settings: Settings | None = None,
                setup: BattleSetup | None = None) -> BattleSession:
    """The session `start` describes: {"preset": id} or {"quick": seed} or {"patrol": seed, "situation": ...},
    with "difficulty" and the session's own settings ("chatter", "bridge", "career", "hidden", "moments"); or the battle
    `setup` gives (a tour's stop). The same start always gives the same battle, which is what lets a journal
    replay it. With `settings`, the session keeps the captain's career and rapport in them as it goes, as the
    Pygame screen's does; without, it works on copies of the start's."""
    from ..battle import patrol_battle, quick_battle, start as begin_battle
    from ..content import default_content
    from ..presets import load_presets
    from ..session.prefs import BridgePrefs

    content = default_content()
    if setup is not None:
        pass
    elif "preset" in start:
        match = [p for p in load_presets() if p.id == start["preset"]]
        if not match:
            raise ValueError(f"Unknown preset '{start['preset']}'.")
        setup = match[0].setup()
    elif "quick" in start:
        setup = quick_battle(content, int(start["quick"]))
    elif "patrol" in start:
        setup = patrol_battle(content, int(start["patrol"]), situation=start.get("situation"))
    else:
        raise ValueError("A battle starts from a preset, a quick battle's seed or a patrol's seed.")
    battle = begin_battle(content, setup, start.get("difficulty"))
    if settings is not None:
        return BattleSession(battle, hidden=settings.hidden, llm=settings.llm, chatter=settings.chatter,
                             prefs=BridgePrefs.from_dict(settings.bridge), career=settings.career, config=config,
                             moments=settings.moments)
    return BattleSession(battle, hidden=dict(start.get("hidden") or {}), llm=dict(start.get("llm") or {}),
                         chatter=bool(start.get("chatter", False)),
                         prefs=BridgePrefs.from_dict(start.get("bridge") or {}),
                         career=dict(start.get("career") or {}), config=config, moments=bool(start.get("moments", False)))


def journal_path(folder: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return folder / "logs" / f"journal-{stamp}-{os.getpid()}.jsonl"


@dataclass
class Replayed:
    """A battle played again from its journal: the session where the journal left it, after `n` updates."""
    session: BattleSession
    start: Start
    n: int
    lines: list[JSON]
    path: Path


def replay(path: Path, config: Path | None = None) -> BattleSession:
    """The battle a journal recorded, played again: the same updates, the same orders in the same ones. Exact
    when no language model answered (their answers aren't journaled yet)."""
    return replayed(path, config).session


def replayed(path: Path, config: Path | None = None) -> Replayed:
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not lines or lines[0].get("journal") != 1:
        raise ValueError(f"{path} is not a journal this game can play")
    head, entries = lines[0], lines[1:]
    start = dict(head["start"])
    if "tour" in start:
        raise ValueError("a tour stop's battle is built from the tour's saved state, which a journal doesn't keep")
    start.pop("llm", None)
    session = open_battle(start, config=config)
    session.subscribe(lambda n: None)
    desk = Desk(side=session.side)
    n = 0
    for e in entries:
        until = e["end"] if "end" in e else e.get("n", n)
        while n < until:
            session.update(STEP)
            n += 1
        if "method" in e:
            METHODS[e["method"]].handler(session, desk, e["params"])
    return Replayed(session, dict(head["start"]), n, lines, path)


def unfinished_journal(folder: Path) -> Path | None:
    """The newest journal in `folder`/logs whose battle never ended: the one a server that stopped was writing."""
    found = sorted((folder / "logs").glob("journal-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in found[:20]:
        try:
            last = path.read_text(encoding="utf-8").rstrip().rsplit("\n", 1)[-1]
            if "end" not in json.loads(last):
                return path
        except (OSError, ValueError):
            continue
    return None


# ------------------------------------------------------------------ python -m begin --serve


def serve(start: Start | None, *, lockstep: bool = False, config: Path | None = None,
          environ: dict[str, str] | None = None, resume: str | None = None) -> int:
    """Connect back to the screen named in the environment and serve it: the battle `start` names, or the menus
    (and every battle begun from them) when it is None. Returns an exit code."""
    env = os.environ if environ is None else environ
    where, token = env.get("BEGIN_SCREEN"), env.get("BEGIN_TOKEN")
    if not where or not token:
        print("--serve is started by a screen: it needs BEGIN_SCREEN (host:port) and BEGIN_TOKEN.",
              file=sys.stderr)
        return 2
    host, _, port = where.rpartition(":")
    try:
        sock = socket.create_connection((host.strip("[]") or "127.0.0.1", int(port)), timeout=10)
    except (OSError, ValueError) as e:
        print(f"Couldn't reach the screen at {where}: {e}", file=sys.stderr)
        return 1
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    from ..content import default_content
    from ..paths import config_dir
    from ..settings import Settings as LoadedSettings

    folder = config if config is not None else config_dir()
    settings = LoadedSettings.load()
    outside = Outside(default_content(), settings, folder)
    server = Server(lockstep=lockstep, outside=outside, logs=folder)
    if resume is not None:
        # the screen's last server stopped part way through a battle: pick it up where its journal left it
        path = unfinished_journal(folder) if resume == "latest" else Path(resume)
        try:
            if path is None:
                raise ValueError("there is no unfinished battle to pick up")
            carried = replayed(path, config=folder)
        except (OSError, ValueError, KeyError) as e:
            sock.sendall(frame(_notice("server.bye", {"why": f"the battle couldn't be picked up: {e}"})))
            sock.close()
            print(e, file=sys.stderr)
            return 2
        server.begin_battle(carried.session, carried.start, carried=carried)
    elif start is not None:
        start = session_start(start, settings)
        try:
            session = open_battle(start, config=folder, settings=settings)
        except ValueError as e:
            sock.sendall(frame(_notice("server.bye", {"why": str(e)})))
            sock.close()
            print(e, file=sys.stderr)
            return 2
        server.begin_battle(session, start)
    server.attach(sock, token=token)
    parent = os.getppid()
    last_check = [time.monotonic()]

    def orphaned() -> str | None:
        now = time.monotonic()
        if now - last_check[0] < 1.0:
            return None
        last_check[0] = now
        return "the screen's process ended" if os.getppid() != parent else None

    why = server.run(orphaned)
    print(f"server stopped: {why}", file=sys.stderr)
    return 0


@contextlib.contextmanager
def listening(host: str = "127.0.0.1") -> Iterator[tuple[socket.socket, str]]:
    """A screen's side of the start: a listening socket on a free port, and a one-time password."""
    import secrets

    lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    lsock.bind((host, 0))
    lsock.listen(1)
    try:
        yield lsock, secrets.token_hex(16)
    finally:
        lsock.close()


__all__ = ["HEARTBEAT", "STEP", "Screen", "Server", "journal_path", "listening", "open_battle", "replay", "serve"]
