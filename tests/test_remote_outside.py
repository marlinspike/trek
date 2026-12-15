"""Outside the battle through the game server (remote/outside.py): menus, settings, battles begun and left, and a
tour of duty flown through the socket exactly as in-process."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from begin.content import default_content
from begin.remote.client import Client, ServerError
from begin.remote.methods import METHODS, Desk
from begin.remote.outside import OUTSIDE, RENDERERS, Outside, session_start
from begin.remote.server import STEP, Server, open_battle
from begin.settings import Settings
from begin.tour.desk import TourDesk, tours_dir

PLAN: list[tuple[float, str, dict[str, Any]]] = [
    (0, "clock.set", {"paused": False}),
    (2, "orders.say", {"text": "red alert"}),
    (5, "orders.say", {"text": "number one, you have the conn"}),
    (30, "orders.accept_proposal", {}),
    (60, "clock.set", {"speed": 4.0}),
]
SEED = 4242


@contextmanager
def _served() -> Iterator[tuple[Server, Client]]:
    outside = Outside(default_content(), Settings(), Path(tours_dir()).parent)
    server = Server(lockstep=True, outside=outside)
    a, b = socket.socketpair()
    server.attach(a)
    c = Client(b)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        c.wait_hello()
        yield server, c
    finally:
        c.close()
        t.join(5)
        assert not t.is_alive()


def _state(tour: str) -> Any:
    data = json.loads((tours_dir() / f"{tour}.json").read_text())
    return data


def test_the_renderers_are_the_pygame_screens() -> None:
    from begin.ui.present import RENDERERS as PYGAME

    assert RENDERERS == PYGAME


def test_the_menu_and_settings() -> None:
    with _served() as (server, c):
        assert c.hello["battle"] is False and c.hello["outside"] is True
        menu = c.call("game.menu")
        assert any(p["id"] == "dreadnought-duel" for p in menu["presets"]) and len(menu["levels"]) == 3
        st = c.call("settings.get")
        assert st["difficulty"] == "captain" and "career" in st
        st = c.call("settings.set", values={"difficulty": "admiral", "volume": 0.3, "bridge": {"mode": "quiet"}})
        assert st["difficulty"] == "admiral" and st["volume"] == 0.3
        assert json.loads(Settings.path().read_text())["difficulty"] == "admiral"     # saved in the project folder
        for bad in ({"difficulty": "god"}, {"volume": 2}, {"career": {}}, {"window": [1, 2]}, {"speed": 3},
                    {"llm": {"key": {"x": 1}}}):
            with pytest.raises(ServerError, match="Invalid|must|may"):
                c.call("settings.set", values=bad)
        assert c.call("settings.get")["difficulty"] == "admiral"            # nothing half-applied
        with pytest.raises(ServerError, match="needs a battle"):
            c.call("orders.say", text="red alert")


def test_a_battle_begins_and_is_left_from_the_menu() -> None:
    with _served() as (server, c):
        c.call("battle.start", preset="dreadnought-duel", difficulty="ensign")
        started = c.wait_battle()
        assert started["start"]["preset"] == "dreadnought-duel" and started["catalogue"]["classes"]
        assert any(n["kind"] == "Line" for n in c.news)                     # the opening lines
        c.say("red alert")
        c.step(2)
        assert c.call("battle.leave") == {"tour": None}
        c.pump(0.2)
        assert c.ended and server.session is None
        with pytest.raises(ServerError, match="needs a battle"):
            c.step(1)
        c.call("battle.start", quick=3)
        c.wait_battle()                                                     # and another after it
        with pytest.raises(ServerError):
            c.call("battle.start", quick=3, preset="x")


def _fly_in_process() -> Any:
    content = default_content()
    settings = Settings()
    desk = TourDesk(content, settings)
    run = desk.commission(desk.find("shakedown"), [], SEED)  # type: ignore[arg-type]
    fight = run.launch()
    start = session_start({"tour": "shakedown", "stop": run.state.stop, "difficulty": run.difficulty}, settings)
    s = open_battle(start, settings=settings, setup=fight.setup)
    s.subscribe(lambda n: None)
    s.join_tour(run)
    d = Desk(side=s.side)
    for seconds, method, params in PLAN:
        for _ in range(round(seconds / STEP)):
            s.update(STEP)
        METHODS[method].handler(s, d, dict(params))
    s.finish_tour(run)
    s.close()
    desk.after_battle(run)
    return _state("shakedown"), settings.career


def _fly_through_socket() -> Any:
    with _served() as (server, c):
        tours = c.call("tours.list")
        assert any(t["id"] == "shakedown" for t in tours["tours"])
        ready = c.call("tours.commission", tour="shakedown", seed=SEED)
        assert ready["can_launch"] and ready["next"]["briefing"] and ready["officers"]
        c.call("tours.launch")
        c.wait_battle()
        assert c.picture["session"]["lesson"] is not None                   # the Shakedown teaches
        for seconds, method, params in PLAN:
            if seconds:
                c.step(seconds)
            c.call(method, **params)
        assert c.call("battle.leave") == {"tour": "shakedown"}
        log = c.call("tours.log")
        assert log["entries"] and log["entries"][-1]["captain"]
        assert c.call("tours.edit", entry=len(log["entries"]) - 1, text="We learned.") is True
        assert server.outside is not None
        return server.outside.settings.career


def test_a_tour_stop_through_the_socket_is_the_stop_in_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch
                                                                ) -> None:
    monkeypatch.setenv("BEGIN_HOME", str(tmp_path / "a"))
    here, career_here = _fly_in_process()
    monkeypatch.setenv("BEGIN_HOME", str(tmp_path / "b"))
    career_there = _fly_through_socket()
    there = _state("shakedown")
    last = there["log"][-1]
    assert last["captain"] == "We learned." and last["edited"]
    last["captain"], last["edited"] = here["log"][-1]["captain"], here["log"][-1]["edited"]
    assert there == here                                                    # the same tour record, to the letter
    assert career_there == career_here


def test_tours_need_a_tour_in_hand_and_say_why() -> None:
    with _served() as (_, c):
        for name in ("tours.ready", "tours.launch", "tours.log", "tours.reinforce"):
            with pytest.raises(ServerError, match="no tour is in hand"):
                c.call(name)
        with pytest.raises(ServerError, match="no tour called"):
            c.call("tours.commission", tour="nowhere")
        with pytest.raises(ServerError, match="no battle"):
            c.call("battle.leave")


def test_outside_and_battle_methods_do_not_share_names() -> None:
    assert not set(OUTSIDE) & set(METHODS)
    assert all(s.doc.startswith("{") for s in OUTSIDE.values())


def test_every_service_the_coverage_names_exists() -> None:
    from begin.remote.coverage import READS

    named = {v.split(":", 1)[1] for v in READS.values() if v.startswith("service:")}
    assert named and named <= set(OUTSIDE)


def test_the_committed_method_reference_is_the_code_s() -> None:
    from begin.remote.reference import methods_md

    committed = (Path(__file__).resolve().parents[1] / "docs" / "protocol" / "methods.md").read_text(encoding="utf-8")
    assert committed == methods_md(), "regenerate: python -m begin.remote.reference > docs/protocol/methods.md"
