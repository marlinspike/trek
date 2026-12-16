"""Taking stock (Space): the fight read on the map, and the officers' tactics to choose from [E]."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pygame = pytest.importorskip("pygame")

from begin.battle import build_battle  # noqa: E402
from begin.crew.counsel import Plan, Step  # noqa: E402
from begin.crew.stock import Mark, headline, plan_marks, take_stock  # noqa: E402
from begin.presets import load_presets  # noqa: E402
from begin.session.battle import BattleSession  # noqa: E402


def _session(content, preset: str = "fleet-action", seconds: float = 30.0) -> BattleSession:  # type: ignore[no-untyped-def]
    b = build_battle(content, next(p for p in load_presets() if p.id == preset).setup())
    s = BattleSession(b, hidden={}, llm={}, career={}, chatter=False)
    s.paused = False
    s.run_console("delegate all")
    while b.world.time < seconds and not b.world.outcome.over:
        s.update(0.25, 1.0)
    return s


def test_the_read_counts_the_last_half_minute_and_names_what_each_enemy_does(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    dealt, taken = s.momentum()
    assert dealt > 0 and taken >= 0                       # the fight is on: both sides have been hitting
    st = s.stock()
    assert st is not None and st.headline and st.tone in ("good", "caution", "alert", "dim")
    assert "last 30 s" in st.detail and " against " in st.detail
    assert 1 <= len(st.tactics) <= 3 and len(st.previews) == len(st.tactics)
    hostile = {c.id for c in s.obs.hostile_contacts()}
    assert st.notes and all(n.ship_id in hostile and n.words and n.level in ("high", "mid", "low") for n in st.notes)
    assert sum(n.level == "high" for n in st.notes if not n.words.startswith("lining up")) <= 2


def test_the_headline_follows_the_damage(content) -> None:  # type: ignore[no-untyped-def]
    sit = _session(content, seconds=10.0).situation()
    assert sit is not None
    from dataclasses import replace

    even = replace(sit, ours=100.0, theirs=100.0, hull=1.0)
    assert headline(even, 800.0, 100.0) == ("Winning", "good")
    assert headline(even, 500.0, 500.0) == ("Holding our own", "caution")
    assert headline(even, 100.0, 800.0) == ("Losing ground", "alert")
    assert headline(replace(even, ours=40.0), 500.0, 500.0)[0] == "Holding, outgunned"
    assert headline(replace(even, hull=0.2), 800.0, 100.0) == ("Badly hurt: get clear", "alert")


def test_a_tactic_is_previewed_from_the_lines_it_would_run(content) -> None:  # type: ignore[no-untyped-def]
    sit = _session(content, seconds=10.0).situation()
    assert sit is not None and sit.enemies and sit.allies
    foe, mate = sit.enemies[0], sit.allies[0]
    plan = Plan("tactical", "worf", "Worf", "The sword", "Hit her", "Because.",
                (Step(f"target {foe.handle}", ""), Step(f"tell {mate.name.lower()} attack {foe.handle}", ""),
                 Step(f"tell {mate.name.lower()} withdraw", ""), Step("evasive", "")))
    assert plan_marks(plan, sit) == (Mark(None, foe.id, "attack"), Mark(mate.id, foe.id, "attack"),
                                     Mark(mate.id, None, "away"))
    st = take_stock(sit, 0.0, 0.0, [plan])
    assert st.previews == (plan_marks(plan, sit),) and st.share is None


@pytest.fixture()
def scene(content):  # type: ignore[no-untyped-def]
    pygame.init()
    from begin.ui import theme
    from begin.ui.battle_scene import BattleScene

    theme.font.cache_clear()
    theme._fallback.cache_clear()
    surf = pygame.display.set_mode((1600, 900))
    b = build_battle(content, next(p for p in load_presets() if p.id == "fleet-action").setup())
    sc = BattleScene(b, surf.get_size(), lambda: None)
    sc.overlay = None
    return sc, surf


def test_space_takes_stock_of_a_running_fight_and_a_tactic_runs_it(scene) -> None:  # type: ignore[no-untyped-def]
    sc, surf = scene

    def press(key: int) -> None:
        sc.handle(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))

    assert sc.paused                                      # every battle starts paused: Space runs it
    press(pygame.K_SPACE)
    assert not sc.paused and not sc.stock_open
    for _ in range(25 * 30):
        sc.overlay = None
        sc.update(1 / 30)
    view = (sc.cam.cx, sc.cam.cy, sc.cam.zoom, sc.cam.follow)
    press(pygame.K_SPACE)                                 # running: Space stops it and takes stock
    assert sc.stock_open and sc.paused
    for _ in range(30):
        sc.update(1 / 30)
    sc.draw(surf)
    assert sc.cam.zoom <= view[2]                         # the map never closes in to take stock
    assert all(sc.cam.visible(x.x, x.y, 0.0) for x in sc.obs.own_ships())    # and shows every ship of ours
    press(pygame.K_SPACE)                                 # and back, with nothing changed
    assert not sc.stock_open and not sc.paused
    assert (sc.cam.cx, sc.cam.cy, sc.cam.zoom, sc.cam.follow) == view
    press(pygame.K_SPACE)
    st = sc.stock()
    assert st is not None and st.tactics
    press(pygame.K_1)                                     # a tactic: it runs, and the fight goes on
    assert not sc.stock_open and not sc.paused
    assert any(f"{st.tactics[0].name}'s counsel" in ln.text for ln in sc.log)
