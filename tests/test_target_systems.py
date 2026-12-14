"""Seeing what you are aiming at: her systems as our scans and hits show them, picked from her schematic.

The picture comes only from what our side has seen (a scan, and the systems our hits were seen to damage) and
estimates her repairs since. The map says when she is hobbled, the hits flare where the system sits, and the
tactical officer calls the moment her engines or weapons go.
"""

from __future__ import annotations

import math
import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
pygame = pytest.importorskip("pygame")

from begin.sim.condition import layout, picture  # noqa: E402
from begin.sim.ship import Kind  # noqa: E402
from begin.sim.systems.damage import Aim, DamageKind, apply_damage  # noqa: E402
from begin.sim.systems.sensors import perform_scan  # noqa: E402
from begin.sim.world import World  # noqa: E402


def _pair(content, seed: int = 4):  # type: ignore[no-untyped-def]
    w = World(content, seed=seed)
    fed = w.add_ship("federation.dn", 0, 0, 0, name="Enterprise")
    kl = w.add_ship("klingon.bc", 1, 0, 600, name="Votek")
    w.run(1.0)
    for sh in kl.shields:
        sh.up = False
    return w, fed, kl


def _look(w, me):  # type: ignore[no-untyped-def]
    """What our side sees after a tick has passed (the observation is taken once a tick)."""
    w.step()
    return w.observe(me.side)


def _hobble(w, fed, kl, group: str = "propulsion", volleys: int = 40) -> None:  # type: ignore[no-untyped-def]
    kinds = {"propulsion": (Kind.DRIVE,), "weapons": (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER)}[group]
    for _ in range(volleys):
        if all(s.destroyed for s in kl.subsystems() if s.kind in kinds):
            return
        apply_damage(w, kl, 14, fed.x, fed.y, DamageKind.PHASER, fed.id, Aim(group, 0.9))


def test_a_ship_never_scanned_or_hit_is_all_unknown(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    obs = _look(w, fed)
    pic = picture(obs, obs.contact(kl.id))
    assert pic is not None
    assert all(not s.known for s in pic.systems)
    assert {g.state for g in pic.groups if g.key != "crew"} == {"unknown"}
    assert pic.badges() == [] and not pic.dead_in_water


def test_the_layout_is_the_ship_as_built(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    built = {s.sid: (s.kind, s.pos) for s in kl.subsystems()}
    assert {lay.sid: (lay.kind, lay.pos) for lay in layout(kl.cls)} == built


def test_our_aimed_hits_show_her_engines_going_and_a_scan_tells_the_rest(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    _hobble(w, fed, kl)
    assert all(d.destroyed for d in kl.drives)
    obs = _look(w, fed)
    pic = picture(obs, obs.contact(kl.id))
    assert pic is not None and pic.engines_out
    assert ("ENGINES OUT", "alert") in pic.badges()
    drives = [s for s in pic.systems if s.kind == Kind.DRIVE]
    assert all(s.known and s.aimed for s in drives)
    eng = pic.group("propulsion")
    assert eng is not None and eng.back_in is not None and eng.back_in > 60    # aimed hits: slow for her to mend
    assert pic.group("sensors") is not None and pic.group("sensors").state == "unknown"   # type: ignore[union-attr]
    perform_scan(w, fed, kl)
    obs = _look(w, fed)
    pic = picture(obs, obs.contact(kl.id))
    assert pic is not None and pic.group("sensors").state in ("whole", "seen")   # type: ignore[union-attr]


def test_the_picture_is_what_we_saw_not_what_she_is(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    perform_scan(w, fed, kl)
    for d in kl.drives:
        d.damage = 100              # out of our sight: nothing told us
    obs = _look(w, fed)
    pic = picture(obs, obs.contact(kl.id))
    assert pic is not None and not pic.engines_out


def test_the_estimate_counts_down_her_repairs(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    _hobble(w, fed, kl)
    obs = _look(w, fed)
    first = picture(obs, obs.contact(kl.id))
    w.run(20.0)
    obs = w.observe(fed.side)
    later = picture(obs, obs.contact(kl.id))
    assert first is not None and later is not None
    a, b = first.group("propulsion"), later.group("propulsion")
    assert a is not None and b is not None and a.back_in is not None and b.back_in is not None
    assert b.back_in == pytest.approx(a.back_in - 20.0, abs=1.0)


def test_dead_in_the_water_when_she_can_neither_run_nor_fight(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    _hobble(w, fed, kl)
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            s.damage = 100
    perform_scan(w, fed, kl)
    obs = _look(w, fed)
    pic = picture(obs, obs.contact(kl.id))
    assert pic is not None and pic.weapons_out and pic.dead_in_water
    assert pic.badges() == [("DEAD IN THE WATER", "alert")]


def _scene(content, size=(1600, 900)):  # type: ignore[no-untyped-def]
    from begin.battle import build_battle
    from begin.presets import load_presets
    from begin.ui.battle_scene import BattleScene

    pygame.init()
    surf = pygame.display.set_mode(size)
    presets = {p.id: p for p in load_presets()}
    sc = BattleScene(build_battle(content, presets["dreadnought-duel"].setup()), size, lambda: None)
    sc.overlay = None
    enemy = next(s for s in sc.session.world.ships.values() if s.side != sc.player.side)
    enemy.x, enemy.y = sc.player.x + 900, sc.player.y + 1200
    sc.paused = False
    sc.update(0.2)
    sc.run_console(f"target #{enemy.id}")
    sc.update(0.2)
    sc.paused = True
    return sc, surf, enemy


def _spot(sc, starts: str):  # type: ignore[no-untyped-def]
    return next(h for h in sc.ui.hotspots if h.tooltip.startswith(starts))


def test_click_a_system_row_to_aim_and_again_for_the_hull(content) -> None:  # type: ignore[no-untyped-def]
    sc, surf, enemy = _scene(content)
    sc.draw(surf)
    row = _spot(sc, "Her warp drives")
    row.action()
    sc.update(0.0)
    assert sc.player.target_subsystem == "propulsion"
    sc.draw(surf)
    _spot(sc, "Her warp drives").action()
    sc.update(0.0)
    assert sc.player.target_subsystem is None and sc.player.target == enemy.id


def test_click_a_system_on_her_schematic_aims_at_it(content) -> None:  # type: ignore[no-untyped-def]
    sc, surf, enemy = _scene(content)
    sc.draw(surf)
    dot = next(h for h in sc.ui.hotspots if h.tooltip.startswith("Sensors:") and "Click to aim" in h.tooltip)
    dot.action()
    sc.update(0.0)
    assert sc.player.target_subsystem == "sensors"


def test_the_panel_fits_every_window_and_shows_her_hobbled(content) -> None:  # type: ignore[no-untyped-def]
    from begin.ui import theme

    for size in ((1024, 640), (1280, 800), (1600, 900), (1920, 1080)):
        sc, surf, enemy = _scene(content, size)
        for _ in range(40):
            for sh in enemy.shields:
                sh.up = False
            apply_damage(sc.session.world, enemy, 14, sc.player.x, sc.player.y, DamageKind.PHASER, sc.player.id,
                         Aim("propulsion", 0.9))
        sc.session.world.step()                       # a fresh look: the observation is taken once a tick
        sc.session.obs = sc.session.world.observe(sc.session.side)
        from begin.ui.hud import TargetPanel

        if not any(isinstance(p, TargetPanel) for p in sc.column_panels(sc.col_rect.height)):
            sc.side_tabs.show(TargetPanel)
        with theme.watching() as inks:
            sc.draw(surf)
        words = " ".join(i.text for i in inks)
        assert "Engines" in words and "back in" in words, size
        col = sc.col_rect
        assert all(i.rect.right <= col.right + 1 for i in inks if i.rect.left >= col.left), size


def test_the_map_names_her_hobbled(content) -> None:  # type: ignore[no-untyped-def]
    from begin.ui.tactical import crippled_tag

    w, fed, kl = _pair(content)
    _hobble(w, fed, kl)
    obs = _look(w, fed)
    tag = crippled_tag(obs, obs.contact(kl.id))
    assert tag is not None and tag[0] == "ENGINES OUT"


def test_a_wrecked_system_flares_where_it_sits(content) -> None:  # type: ignore[no-untyped-def]
    sc, surf, enemy = _scene(content)
    sc.draw(surf)
    obs = sc.session.obs
    nose = sc.view._spot(obs, enemy.id, "sensors")
    tail = sc.view._spot(obs, enemy.id, "impulse")
    assert nose is not None and tail is not None
    centre = (enemy.x, enemy.y)
    # her sensors sit forward of her impulse engine along her heading
    a = math.radians(enemy.course)
    ahead = lambda p: (p[0] - centre[0]) * math.sin(a) + (p[1] - centre[1]) * math.cos(a)  # noqa: E731
    assert ahead(nose) > ahead(tail)


def test_the_tactical_officer_calls_her_engines_out_once(content) -> None:  # type: ignore[no-untyped-def]
    sc, surf, enemy = _scene(content)
    w = sc.session.world
    for _ in range(40):
        for sh in enemy.shields:
            sh.up = False
        apply_damage(w, enemy, 14, sc.player.x, sc.player.y, DamageKind.PHASER, sc.player.id, Aim("propulsion", 0.9))
        if all(d.destroyed for d in enemy.drives):
            break
    bridge = sc.session.bridge
    assert bridge is not None
    from begin.help.coach import HelpContext

    w.step()                                          # a fresh look: the observation is taken once a tick
    obs = w.observe(sc.session.side)
    ctx = HelpContext(content, obs, sc.player)
    said = [u.text for u in bridge.react([], ctx)]
    assert any("engines are down" in t for t in said), said
    assert not any("engines are down" in t for t in (u.text for u in bridge.react([], ctx)))   # once


# ------------------------------------------------------------------ close range


def test_the_map_closes_in_on_a_knife_fight_and_steps_back_out() -> None:
    from begin.ui.closeup import CloseUp

    cu = CloseUp()
    z = 0.05
    for _ in range(120):                     # an enemy 600 units off: the map eases in
        z = cu.step(z, 1 / 30, 500, 300, (0.0, 0.0), [(600.0, 0.0)])
    assert cu.active and z > 0.2
    for _ in range(240):                     # she is 9,000 off again: back to the captain's own zoom
        z = cu.step(z, 1 / 30, 500, 300, (0.0, 0.0), [(9000.0, 0.0)])
    assert not cu.active and z == pytest.approx(0.05)


def test_the_captain_zooming_takes_the_camera_back() -> None:
    from begin.ui.closeup import CloseUp

    cu = CloseUp()
    z = 0.05
    for _ in range(30):
        z = cu.step(z, 1 / 30, 500, 300, (0.0, 0.0), [(600.0, 0.0)])
    cu.captain_zoomed(0.08)
    assert cu.step(0.08, 1 / 30, 500, 300, (0.0, 0.0), [(600.0, 0.0)]) == 0.08     # left alone for this fight
    for _ in range(3):
        cu.step(0.08, 1 / 30, 500, 300, (0.0, 0.0), [(9000.0, 0.0)])         # it opens out
    assert cu.step(0.08, 1 / 30, 500, 300, (0.0, 0.0), [(600.0, 0.0)]) > 0.08   # the next one closes in again


def test_close_up_can_be_turned_off() -> None:
    from begin.ui.closeup import CloseUp

    cu = CloseUp(enabled=False)
    assert cu.step(0.05, 1 / 30, 500, 300, (0.0, 0.0), [(600.0, 0.0)]) == 0.05


def test_a_captains_volley_too_close_to_arm_is_refused_with_the_range_to_open(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.commands import Authority, FireTorpedoes
    from begin.sim.ship import LoadedTorpedo

    w = World(content, seed=3)
    fed = w.add_ship("federation.dn", 0, 0, 0, name="Enterprise")
    kl = w.add_ship("klingon.bc", 1, 0, 500, name="Votek")
    for t in fed.tubes:
        t.loaded = LoadedTorpedo(ordnance="mk7", prox=200.0)
    w.step()
    err = w.execute(FireTorpedoes(ship_id=fed.id, target=kl.id))
    assert err is not None and "Too close for torpedoes" in err and "1,200" in err
    assert all(t.loaded is not None for t in fed.tubes)                  # nothing wasted
    assert w.execute(FireTorpedoes(ship_id=fed.id, target=kl.id, issuer=Authority.OFFICER)) is None  # officers judge it
    for t in fed.tubes:
        t.loaded = LoadedTorpedo(ordnance="mk7", prox=200.0)
    kl.y = 2500
    w.step()
    assert w.execute(FireTorpedoes(ship_id=fed.id, target=kl.id)) is None
