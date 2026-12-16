"""Headless UI checks (pygame dummy video driver)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pygame = pytest.importorskip("pygame")

from begin.battle import build_battle  # noqa: E402
from begin.presets import load_presets  # noqa: E402
from begin.ui.battle_scene import BattleScene  # noqa: E402


@pytest.fixture()
def scene(content):  # type: ignore[no-untyped-def]
    pygame.init()
    from begin.ui import theme

    theme.font.cache_clear()  # fonts must belong to the live pygame session
    theme._fallback.cache_clear()
    surf = pygame.display.set_mode((1400, 860))
    b = build_battle(content, load_presets()[0].setup())
    sc = BattleScene(b, surf.get_size(), lambda: None)
    return sc, surf


def test_range_command_sets_display_range(scene) -> None:  # type: ignore[no-untyped-def]
    sc, surf = scene
    sc.run_console("range 5000")
    assert abs(sc.display_range() - 5000) < 1
    sc.run_console("range 40000")
    assert abs(sc.display_range() - 40000) < 1
    sc.draw(surf)  # renders at the new scale


def test_console_orders_reach_the_ship(scene) -> None:  # type: ignore[no-untyped-def]
    sc, surf = scene
    sc.run_console("helm 90 warp 4")
    assert sc.player is not None and sc.player.desired_course == 90 and sc.player.desired_warp == 4
    sc.paused = False
    for _ in range(30):
        sc.update(1 / 60)
    sc.draw(surf)
    assert sc.session.world.tick > 0


def test_text_never_raises_on_unrenderable_strings(scene):
    _, surf = scene
    from begin.ui import theme

    for s in ("", "Orders also work while paused.", "​", "▶ Run ❚❚"):
        r = theme.text(surf, s, (10, 10), theme.TEXT_FAINT, 11)
        assert r.height >= 0


def test_bundled_fonts_render():
    import pygame
    from begin.ui import theme

    pygame.font.init()
    theme.font.cache_clear()
    for (family, weight) in theme._FONT_FILES:
        assert (theme.FONT_DIR / theme._FONT_FILES[(family, weight)]).exists()
        assert theme.text_width("Orders also work while paused.", 11, family, weight) > 0


def test_console_displays_chart_keys_and_quit(scene):  # type: ignore[no-untyped-def]
    sc, surf = scene
    sc.run_console("status banks")
    assert sc.printout is not None and sc.printout[0] == "BANK STATUS:"
    sc.run_console("chart by distance")
    assert sc.printout is not None and "WARP COURSE" in sc.printout[0]
    sc.run_console("key F5 fire all phasers 10; status tubes")
    assert sc.keys["F5"] == "fire all phasers 10; status tubes"
    assert sc.run_key("F5")
    assert sc.printout is not None and sc.printout[0] == "TUBE STATUS:"
    sc.draw(surf)  # the printout renders
    sc.run_console("quit")
    assert sc.session.world.outcome.over and sc.overlay == "debrief"


def test_hit_report_sums_up_a_volley() -> None:
    from begin.sim.events import HullHit, ShieldHit, SubsystemDamaged
    from begin.session.hit_report import HitReport

    r = HitReport(1)
    r.ingest([ShieldHit(10, 7, 0, 50.0, 0.0, False, 1, 87.0), ShieldHit(10, 7, 0, 50.0, 0.0, False, 1, 76.0),
              ShieldHit(10, 9, 0, 50.0, 0.0, False, 2, 50.0)], 10)
    assert r.due(12, 10, {7: "Wraith"}) == []
    assert r.due(20, 10, {7: "Wraith"}) == []                 # [E] routine hits wait for the fire to stop
    assert r.due(40, 10, {7: "Wraith"}) == ["Hits on Wraith: 2, all absorbed (shield 1 now 76%)."]
    r.ingest([ShieldHit(30, 7, 1, 20.0, 30.0, True, 1, 0.0), HullHit(30, 7, 30.0, 0, 1),
              SubsystemDamaged(30, 7, "phaser2", "Phaser 2", 40, False, False)], 30)
    assert r.due(40, 10, {}) == ["Hits on #7: 1, shield 2 now 0%; shield 2 collapsed; 30 damage to the hull; Phaser 2 hit."]


def test_steady_fire_is_summed_up_every_few_cycles_not_every_volley() -> None:
    from begin.sim.events import ShieldHit
    from begin.session.hit_report import SPAN_CYCLES, HitReport

    r = HitReport(1)
    lines: list[str] = []
    for c in range(12):                         # a volley every cycle, for twelve cycles
        r.ingest([ShieldHit(c * 10, 7, 0, 10.0, 0.0, False, 1, 90.0 - c)], c * 10)
        lines += r.due(c * 10 + 5, 10, {7: "Wraith"})
    assert 1 <= len(lines) <= 12 // SPAN_CYCLES + 1


def test_coach_warns_when_proximity_is_wider_than_the_blast(content) -> None:  # type: ignore[no-untyped-def]
    from begin.help.coach import HelpContext, tips
    from begin.sim.commands import ConfigureAutoload, SelectTarget
    from begin.sim.world import World

    w = World(content, seed=1)
    me = w.add_ship("federation.dn", 0, 0, 0)
    dr = w.add_ship("klingon.dr", 1, 0, 6000)
    w.execute(ConfigureAutoload(ship_id=me.id, weapon="tube", prox=800))
    w.execute(SelectTarget(ship_id=me.id, target=dr.id))
    w.step()
    t = next(t for t in tips(HelpContext(content, w.observe(0), me)) if t.title == "Proximity fuse")
    from begin.sim.systems.ordnance import suggested_prox

    want = suggested_prox(content.torpedoes["mk7"], dr.cls.max_warp, w.rules)
    assert t.priority == 1 and "barely scratch" in t.text and t.commands == [f"autoload tor prox {want:.0f}"]


def test_single_key_controls(scene) -> None:  # type: ignore[no-untyped-def]
    """Every one-key control does what the controls list says, with and without Shift."""
    scene, _ = scene
    from begin.sim.ship import PDDoctrine
    from begin.console.hud_words import PD_CYCLE

    def press(key: int, mod: int = 0) -> None:
        scene.handle(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode=""))

    scene.overlay = None
    p = scene.player
    paused = scene.paused
    press(pygame.K_SPACE)
    assert scene.paused is not paused
    scene.speed = 1.0
    press(pygame.K_RIGHTBRACKET)
    press(pygame.K_PERIOD)
    assert scene.speed == 4.0
    press(pygame.K_COMMA)
    assert scene.speed == 2.0
    zoom = scene.cam.zoom
    press(pygame.K_EQUALS)
    assert scene.cam.zoom > zoom
    press(pygame.K_q)
    assert scene.view.show_arcs
    press(pygame.K_F9)
    assert scene.omniscient
    course = p.desired_course
    press(pygame.K_d)
    press(pygame.K_a, pygame.KMOD_SHIFT)
    scene.session.world.step()
    assert round((p.desired_course - course) % 360) == 10
    warp = p.desired_warp
    press(pygame.K_w)
    scene.session.world.step()
    assert p.desired_warp == min(p.cls.max_warp, int(warp) + 1)
    doctrine = p.pd_doctrine
    press(pygame.K_v)
    scene.session.world.step()
    assert p.pd_doctrine == PD_CYCLE[(PD_CYCLE.index(doctrine) + 1) % len(PD_CYCLE)] and isinstance(p.pd_doctrine, PDDoctrine)
    press(pygame.K_ESCAPE)
    assert scene.overlay == "menu"
    press(pygame.K_ESCAPE)
    assert scene.overlay is None
    press(pygame.K_RETURN)
    assert scene.console_focus


def test_cards_at_the_foot_of_the_map_keep_off_the_printout(scene):  # type: ignore[no-untyped-def]
    sc, surf = scene
    assert sc.printout_rect() is None and sc.low_area(sc.map_rect) == sc.map_rect
    sc.run_console("status")                     # a wide printout: no room for a card beside it
    pr = sc.printout_rect()
    assert pr is not None
    low = sc.low_area(sc.map_rect)
    assert not low.colliderect(pr) and low.bottom <= pr.top - 8
    sc.printout = ["BANK STATUS:"]               # a narrow one: the card goes beside it
    pr = sc.printout_rect()
    low = sc.low_area(sc.map_rect)
    assert pr is not None and not low.colliderect(pr) and low.left >= pr.right and low.bottom == sc.map_rect.bottom
    sc.run_console("status")
    sc.draw(surf)
    assert sc.view.scale_floor == sc.printout_rect().top     # the scale bar stands above it
    pr = sc.printout_rect()
    cards = [c for c in sc.stage.cards if c is not None and c != pr]     # the printout is a card itself
    assert all(not c.colliderect(pr) for c in cards)
    sc.stock_open = True                         # taking stock has the foot of the map: the printout steps aside
    assert sc.printout_rect() is None
