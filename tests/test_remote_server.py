"""The game server (remote/server.py): framing, methods, parity with the game in-process, the journal, slow and
broken screens, several screens."""

from __future__ import annotations

import inspect
import json
import random
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from begin.remote import coverage, feed
from begin.remote import server as server_mod
from begin.remote.client import Client, Closed, ServerError
from begin.remote.framing import FrameError, Reader, frame
from begin.remote.methods import METHODS, UNSERVED, Desk
from begin.remote.server import STEP, Server, open_battle, replay
from begin.remote.schema import PROTOCOL_VERSION
from begin.session.battle import BattleSession
from begin.session.interface import ROLES

START = {"preset": "dreadnought-duel", "difficulty": "captain"}
SCRIPT: list[tuple[float, str, dict[str, Any]]] = [
    (0, "orders.say", {"text": "red alert"}),
    (0, "clock.set", {"paused": False}),
    (3, "orders.say", {"text": "number one, you have the conn"}),
    (8, "crew.counsel", {"force": True}),
    (4, "orders.fire_phasers", {"banks": None}),
    (6, "orders.say", {"text": "status report"}),
    (5, "clock.set", {"speed": 2.0}),
    (10, "orders.accept_proposal", {}),
    (10, "orders.say", {"text": "fire torpedoes"}),
]


def _fingerprint(s: BattleSession) -> tuple[Any, ...]:
    w = s.battle.world
    return tuple(
        (x.id, round(x.x, 6), round(x.y, 6), x.crew, round(x.structure, 6), x.status.value,
         tuple(sub.damage for sub in x.subsystems()), tuple(round(sh.strength, 6) for sh in x.shields))
        for x in w.ships.values()
    ) + (w.tick, len(w.torpedoes), len(w.probes))


def _words(news: list[Any]) -> list[str]:
    return [n["text"] for n in news if n["kind"] in ("Line", "Voice", "Notice")]


# ------------------------------------------------------------------ framing


def test_framing_takes_messages_in_any_pieces() -> None:
    data = frame({"a": "é"}) + frame([1, 2]) + frame(None)
    for cut in range(1, len(data)):
        r = Reader()
        got = r.feed(data[:cut]) + r.feed(data[cut:])
        assert got == [{"a": "é"}, [1, 2], None]


def test_framing_refuses_what_it_cannot_follow() -> None:
    for bad in (b"Nonsense\r\n\r\n", b"Content-Length: x\r\n\r\n", b"Content-Length: 99999999999\r\n\r\n",
                b"X" * 2000):
        with pytest.raises(FrameError):
            Reader().feed(bad)
    (got,) = Reader().feed(b"Content-Length: 3\r\n\r\n{x}")
    assert type(got).__name__ == "BadMessage"


# ------------------------------------------------------------------ the methods


def test_every_member_of_the_session_has_a_method_or_a_reason() -> None:
    members = set()
    for role in ROLES:
        members |= {n for n in vars(role) if not n.startswith("_")}
        members |= set(getattr(role, "__annotations__", {}))
    assert members - set(UNSERVED) == set(), "a session member with no method and no reason"
    assert set(UNSERVED) - members == set(), "UNSERVED names something the session no longer has"
    named = {v for v in UNSERVED.values() if v.count(".") == 1 and " " not in v}
    assert named - set(METHODS) == set()
    assert set(coverage.REQUESTS) | set(coverage.ORDERS) <= set(METHODS)


def test_every_method_says_what_it_takes() -> None:
    for name, m in METHODS.items():
        assert m.doc.startswith("{"), name
        assert inspect.signature(m.handler).parameters.keys() == {"s", "d", "p"}, name


# ------------------------------------------------------------------ a server in a thread


@contextmanager
def _served(start: dict[str, Any] = START, *, lockstep: bool = True, journal: Path | None = None,
            heartbeat: float = 3.0, screens: int = 1) -> Iterator[tuple[Server, list[Client]]]:
    session = open_battle(start)
    server = Server(session, start, lockstep=lockstep, journal=journal, heartbeat=heartbeat)
    clients = []
    for i in range(screens):
        a, b = socket.socketpair()
        server.attach(a, name=f"screen {i}")
        clients.append(Client(b))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        for c in clients:
            c.wait_hello()
        yield server, clients
    finally:
        for c in clients:
            c.close()
        t.join(5)
        assert not t.is_alive(), "the server didn't stop when its screens went"


def _in_process(start: dict[str, Any], script: list[tuple[float, str, dict[str, Any]]]
                ) -> tuple[BattleSession, list[Any]]:
    from begin.remote.news import encode

    s = open_battle(start)
    heard: list[Any] = []
    s.subscribe(lambda n: heard.append(encode(n)))
    desk = Desk(side=s.side)
    for seconds, method, params in script:
        for _ in range(round(seconds / STEP)):
            s.update(STEP)
        METHODS[method].handler(s, desk, json.loads(json.dumps(params)))
    for _ in range(round(5 / STEP)):
        s.update(STEP)
    return s, heard


def _through(client: Client, script: list[tuple[float, str, dict[str, Any]]]) -> None:
    for seconds, method, params in script:
        if seconds:
            client.step(seconds)
        client.call(method, **params)
    client.step(5)


def test_a_battle_through_the_socket_is_the_battle_in_process(tmp_path: Path) -> None:
    there, heard = _in_process(START, SCRIPT)
    with _served(journal=tmp_path / "j.jsonl") as (server, (c,)):
        _through(c, SCRIPT)
        here = server.session
        assert _fingerprint(here) == _fingerprint(there)
        assert _words(c.news) == _words(heard)
        assert c.picture == feed.encode(feed.picture(here))      # the rebuilt picture is the real one
    again = replay(tmp_path / "j.jsonl")
    assert _fingerprint(again) == _fingerprint(there)


def test_the_journal_records_what_changes_the_game(tmp_path: Path) -> None:
    with _served(journal=tmp_path / "j.jsonl") as (_, (c,)):
        _through(c, SCRIPT[:3])
        said = c.call("orders.preview", text="fire all phasers")        # a question: not journaled
        assert said["error"] is None and said["readback"]                  # the line in words, as Pygame previews it
    lines = [json.loads(x) for x in (tmp_path / "j.jsonl").read_text().splitlines()]
    assert lines[0]["journal"] == 1 and lines[0]["start"] == START
    assert [x["method"] for x in lines[1:-1] if "method" in x] == ["orders.say", "clock.set", "orders.say"]
    assert "end" in lines[-1]


def test_a_slow_screen_skips_pictures_but_ends_with_the_right_one(monkeypatch: pytest.MonkeyPatch) -> None:
    # a lower backlog limit: a calm battle (few torpedoes in flight) sends small pictures, which took 256 KB a while
    monkeypatch.setattr(server_mod, "SKIP_PICTURES", 32 * 1024)
    with _served(screens=2) as (server, (fast, slow)):
        fast.call("clock.set", paused=False)
        fast.say("number one, you have the conn")
        for _ in range(20):
            fast.step(1.0)                       # the slow screen reads nothing meanwhile
        slow.call("screen.alive")                # now it catches up on everything queued
        assert slow.pictures < fast.pictures     # it was sent fewer pictures while it fell behind
        end = time.monotonic() + 5
        while slow.picture != fast.picture and time.monotonic() < end:
            slow.pump(0.05)                      # and once caught up, the picture of now
        assert slow.picture == fast.picture == feed.encode(feed.picture(server.session))
        heard, said = _words(slow.news), _words(fast.news)
        assert len(heard) >= 5 and heard == said[len(said) - len(heard):]   # all of it but the opening lines,
        #                                                                    which only the first screen hears


def test_bad_messages_get_clean_errors_and_the_battle_goes_on() -> None:
    rng = random.Random(4)
    junk: list[Any] = [None, 1, "x", [], {}, {"jsonrpc": "1.0", "method": "x"}, {"jsonrpc": "2.0"},
                       {"jsonrpc": "2.0", "method": 5}, {"jsonrpc": "2.0", "method": "orders.say", "params": [1]}]
    with _served() as (_, (c,)):
        for m in junk:
            c.sock.sendall(frame(m))
        c.sock.sendall(b"Content-Length: 5\r\n\r\n{nope")
        for i in range(400):
            name = rng.choice([*METHODS, "clock.step", "nothing.here"])
            params: Any = rng.choice([{}, {"text": 5}, {"banks": "all"}, {"ship": None}, {"plan": 99},
                                      {"seconds": -1}, {"rows": 10**9}, {"order": {"type": "Nope"}},
                                      {"x": [1, {"y": None}]}, {"choice": True}, {"speed": 3}])
            if name in ("clock.set", "orders.say", "orders.submit") or i % 3:
                with pytest.raises(ServerError):
                    c.call(name, **params) if params else c.call(name, junk=1)
            else:
                try:
                    c.call(name, **params)
                except ServerError:
                    pass
        c.step(1)
        assert c.picture["tick"] >= 0


def test_a_screen_for_a_side_with_no_session_is_refused() -> None:
    session = open_battle(START)
    server = Server(session, START, lockstep=True)
    a, b = socket.socketpair()
    with pytest.raises(ValueError, match="no session for side"):
        server.attach(a, side=session.side + 1)
    a.close()
    b.close()


def test_clock_step_is_only_for_lockstep_and_a_silent_screen_is_let_go() -> None:
    with _served(lockstep=False, heartbeat=0.5) as (server, (c,)):
        with pytest.raises(ServerError, match="lockstep"):
            c.call("clock.step", seconds=1)
        time.sleep(1.2)
        with pytest.raises(Closed):
            for _ in range(50):
                c.pump(0.1)
    assert server.stopped is not None and "silent" in server.stopped


def test_small_lockstep_steps_add_up() -> None:
    # a screen at a quarter speed, or above 60 frames a second, asks for less than one update each frame
    with _served() as (server, (c,)):
        first = server.n
        for _ in range(8):
            c.call("clock.step", seconds=STEP / 4)
        assert server.n - first == 2
        c.call("clock.step", seconds=STEP * 3)
        assert server.n - first == 5
        c.call("clock.set", speed=0.25)            # the clock's speed is sent exactly, not to a tenth like motion
        c.call("clock.step", seconds=STEP)
        c.pump(0.2)
        assert c.picture["session"]["speed"] == 0.25


def test_broken_framing_ends_that_screen() -> None:
    with _served() as (server, (c,)):
        c.sock.sendall(b"garbage without end" * 100)
        with pytest.raises(Closed):
            for _ in range(50):
                c.pump(0.1)
    assert server.stopped is not None and "framing" in server.stopped


def test_python_m_begin_serve_calls_back_proves_itself_and_ends_with_its_screen(tmp_path: Path) -> None:
    import os

    from begin.remote.client import launch

    env = dict(os.environ, BEGIN_HOME=str(tmp_path))
    c, proc = launch(["--preset", "dreadnought-duel"], lockstep=True, env=env)
    try:
        assert c.hello["protocol"] == PROTOCOL_VERSION and c.hello["lockstep"] and c.picture["player"] is not None
        c.say("red alert")
        c.step(2)
        assert any(n["kind"] == "Line" and "Condition red" in n["text"] for n in c.news)
    finally:
        c.close()
    assert proc.wait(5) == 0
    (journal,) = (tmp_path / "logs").glob("journal-*.jsonl")
    assert '"orders.say"' in journal.read_text()


def test_serve_refuses_to_start_without_a_screen() -> None:
    from begin.remote.server import serve

    assert serve({"preset": "dreadnought-duel"}, environ={}) == 2


def test_a_battle_is_picked_up_from_the_journal_of_a_server_that_stopped(tmp_path: Path) -> None:
    from begin.remote.server import replayed, unfinished_journal

    there, _ = _in_process(START, SCRIPT)
    first = tmp_path / "logs" / "journal-1.jsonl"
    first.parent.mkdir()
    with _served(journal=first) as (_, (c,)):
        for seconds, method, params in SCRIPT[:5]:
            if seconds:
                c.step(seconds)
            c.call(method, **params)
        c.step(1.0)                                            # time since the last order is kept by the marks
    lines = first.read_text().splitlines()
    assert "end" in json.loads(lines[-1])
    first.write_text("\n".join(lines[:-1]) + "\n")          # as a server that stopped part way leaves it
    assert unfinished_journal(tmp_path) == first

    carried = replayed(first)
    server = Server(lockstep=True, heartbeat=3.0, logs=tmp_path)
    server.begin_battle(carried.session, carried.start, carried=carried)
    a, b = socket.socketpair()
    server.attach(a)
    c2 = Client(b)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        c2.wait_hello()
        assert c2.battle["resumed"] is True and c2.picture["tick"] == carried.session.obs.tick
        rest = [(0.0 if i == 0 else s, m, p) for i, (s, m, p) in enumerate(SCRIPT[5:])]
        rest[0] = (SCRIPT[5][0] - 1.0, *rest[0][1:])           # the second leg starts where the first stopped
        _through(c2, rest)
        assert _fingerprint(server.session) == _fingerprint(there)
        second = server.journal_path
    finally:
        c2.close()
        t.join(5)
    assert second is not None and second != first
    assert _fingerprint(replay(second)) == _fingerprint(there)    # and a second stop could be picked up as well


def test_pointing_reads_him_as_the_ship_under_the_mouse(tmp_path: Path) -> None:
    with _served(journal=tmp_path / "j.jsonl") as (server, (c,)):
        _through(c, SCRIPT[:3])
        sid = int(next(iter(c.picture["contacts"])))
        name = server.session.ship_name(sid)
        pointed = c.call("orders.preview", text="pursue him", pointing=sid)
        assert pointed["error"] is None and pointed["echo"] == f"pursue {name}"   # the line as the log shows it
        assert c.call("orders.preview", text="pursue him")["echo"] == "pursue him"   # no ship under the mouse
        assert c.call("orders.preview", text="raise her shields", pointing=sid)["readback"] == \
            c.call("orders.preview", text="raise her shields")["readback"]  # "her" here isn't a ship
        c.call("orders.say", text="pursue him", pointing=sid)
        c.step(1)
        there = _fingerprint(server.session)
    assert _fingerprint(replay(tmp_path / "j.jsonl")) == there              # the journal keeps the pointing


def test_the_bridge_settings_change_through_the_socket_as_on_the_pygame_screen() -> None:
    from begin.session.prefs import BridgePrefs

    p = BridgePrefs()
    assert p.setting("wheel", "off") and not p.wheel
    assert p.setting("bridge", "classic") and p.mode == "classic"
    assert not p.setting("focus", "sideways") and not p.setting("nonsense", "on")
    with _served() as (server, (c,)):
        assert c.call("display.bridge", key="wheel", value="off")["prefs"]["wheel"] is False
        assert server.session.prefs.wheel is False                       # the game's own bridge, not a copy
        read = c.call("display.bridge")
        assert read["changed"] is False and read["words"].startswith("Bridge ")
        with pytest.raises(ServerError):
            c.call("display.bridge", key="wheel", value=3)


def test_a_screen_that_hung_leaves_its_battle_to_be_picked_up(tmp_path: Path) -> None:
    from begin.remote.server import unfinished_journal

    path = tmp_path / "logs" / "journal-1.jsonl"
    path.parent.mkdir()
    with _served(lockstep=False, heartbeat=0.5, journal=path) as (server, (c,)):
        time.sleep(1.2)                                      # the screen froze longer than the heartbeat
        with pytest.raises(Closed):
            for _ in range(50):
                c.pump(0.1)
    assert server.stopped is not None and "silent" in server.stopped
    last = json.loads(path.read_text().splitlines()[-1])
    assert "end" not in last and "cut" in last              # not the battle's end: started again, it resumes
    assert unfinished_journal(tmp_path) == path
