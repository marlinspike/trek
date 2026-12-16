"""Nebulae: impulse only in the gas, ship sensors blind to it, probes and tachyon bursts see in [E] (sim/terrain.py)."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from begin.presets import load_presets
from begin.sim.events import Message
from begin.sim.ordnance import Probe
from begin.sim.systems.ordnance import reveal_burst
from begin.sim.terrain import GAS_WARP, HIDDEN_AT, PROBE_SIGHT, Blob, Cloud, CloudDef, Terrain, lay_out

from .conftest import make_world

# one round cloud, 60,000 across, centred 40,000 east of the origin: its edge is at x = 10,000
ROUND = CloudDef(name="Test nebula", blobs=(Blob(40000.0, 0.0, 30000.0),))


def _world(content, clouds=(ROUND,), seed: int = 5):  # type: ignore[no-untyped-def]
    w = make_world(content, seed=seed)
    w.terrain = Terrain.of(clouds)
    return w


def _probe(w, side: int, x: float, y: float) -> Probe:  # type: ignore[no-untyped-def]
    spec = w.content.probes["pxd2"]
    p = Probe(id=w.new_id(), owner=-1, side=side, spec=spec, code="P", x=x, y=y, course=0.0, prox=spec.max_prox,
              arm=99.0, fuse=99.0)
    w.probes.append(p)
    return p


# ----------------------------------------------------------------------------- the shape


def test_density_rises_across_the_fringe_to_the_core() -> None:
    c = ROUND.build()
    assert c.density(0.0, 0.0) == 0.0                         # open space
    assert c.density(10000.0, 0.0) == 0.0                     # the very edge
    assert 0.0 < c.density(12500.0, 0.0) < 1.0                # the fringe
    assert c.density(15001.0, 0.0) == pytest.approx(1.0)      # 5,000 in: the core
    assert c.density(40000.0, 0.0) == 1.0


def test_lobes_melt_together_without_notches() -> None:
    c = Cloud("two", "dust", (Blob(0.0, 0.0, 20000.0), Blob(30000.0, 0.0, 20000.0)))
    # the waist between two overlapping lobes is still thick gas, not a gap
    assert c.density(15000.0, 0.0) == pytest.approx(1.0)
    assert c.density(15000.0, 16000.0) < c.density(15000.0, 8000.0)


def test_a_laid_out_cloud_is_the_same_every_time_and_about_the_size_asked() -> None:
    a = lay_out((0.0, 0.0), 90000.0, 7)
    assert a == lay_out((0.0, 0.0), 90000.0, 7)
    assert a != lay_out((0.0, 0.0), 90000.0, 8)
    c = CloudDef(size=90000.0, seed=7).build()
    x0, y0, x1, y1 = c.bounds
    assert 60000.0 < x1 - x0 < 110000.0 and 60000.0 < y1 - y0 < 110000.0
    assert c.density(0.0, 0.0) == 1.0


def test_unknown_kind_is_refused() -> None:
    with pytest.raises(ValueError):
        CloudDef(kind="plasma")


def test_gas_on_a_sensor_line_blocks_it() -> None:
    t = Terrain.of([ROUND])
    assert t.opacity(-20000.0, 0.0, 0.0, 0.0) == 0.0              # open space
    assert t.opacity(-20000.0, 0.0, 100000.0, 0.0) == 1.0         # straight through the cloud
    assert 0.0 < t.opacity(13000.0, 0.0, 0.0, 0.0) < 1.0          # just in from the fringe: a little gas


# ----------------------------------------------------------------------------- impulse only


def test_a_ship_slows_to_impulse_in_the_core_while_one_outside_keeps_her_speed(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    dn = w.add_ship("federation.dn", 0, 0.0, 0.0, course=90.0, warp=9.0)
    twin = w.add_ship("federation.dn", 0, 0.0, -40000.0, course=270.0, warp=9.0)
    dn.desired_warp = twin.desired_warp = 9.0
    w.run(22)
    assert w.gas(dn.x, dn.y) == 1.0 and w.gas(twin.x, twin.y) == 0.0
    assert dn.warp == pytest.approx(GAS_WARP, abs=0.05)
    assert twin.warp == pytest.approx(9.0)
    assert w.terrain.speed_cap(12500.0, 0.0, 9.5) == pytest.approx(9.5 + (GAS_WARP - 9.5) * w.gas(12500.0, 0.0))


def test_no_one_leaves_the_battle_from_inside_a_cloud(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content, clouds=(CloudDef(blobs=(Blob(0.0, 0.0, 150000.0),)),))
    a = w.add_ship("federation.dn", 0, 0.0, 0.0)
    b = w.add_ship("klingon.bc", 1, 0.0, 90000.0)                 # far beyond the escape distance
    w.run(w.rules.escape_cycles + 5)
    assert a.alive and b.alive


# ----------------------------------------------------------------------------- sensors


def _seen(w, side: int, ship) -> bool:  # type: ignore[no-untyped-def]
    c = w.observe(side).contact(ship.id)
    return c is not None and c.visible


def test_ship_sensors_see_nothing_of_a_ship_deep_in_the_gas(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    dn = w.add_ship("federation.dn", 0, 30000.0, 0.0)             # inside too: even point-blank she sees nothing
    bc = w.add_ship("klingon.bc", 1, 31500.0, 0.0)
    out = w.add_ship("federation.hc", 0, -5000.0, 0.0)            # outside, well within sensor range
    w.run(1)
    assert not _seen(w, 0, bc)
    assert not _seen(w, 1, dn) and not _seen(w, 1, out)            # and she sees nothing out of the gas either
    assert out.sensor_range() > math.hypot(bc.x - out.x, bc.y - out.y)


def test_the_thin_fringe_gives_a_hazy_unidentified_return(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    w.add_ship("federation.dn", 0, -10000.0, 0.0)
    bc = w.add_ship("klingon.bc", 1, 11000.0, 0.0)                 # 1,000 into a 5,000 fringe
    w.run(1)
    c = w.observe(0).contact(bc.id)
    assert c is not None and c.visible and not c.identified and c.haze > 0


def test_a_ship_behind_the_cloud_is_hidden_by_it(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    w.add_ship("federation.dn", 0, 0.0, 0.0)
    bc = w.add_ship("klingon.bc", 1, 75000.0, 0.0)                 # open space beyond the far edge
    w.rules = w.rules                                              # (sensors reach 50,000 × 1.5 haze)
    w.run(1)
    assert not _seen(w, 0, bc)


def test_losing_her_in_the_gas_says_so(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    w.add_ship("federation.dn", 0, 0.0, 0.0)
    bc = w.add_ship("klingon.bc", 1, 9000.0, 0.0)
    w.run(1)
    assert _seen(w, 0, bc)
    w.take_events()
    bc.x = 30000.0
    w.run(1)
    said = [e.text for e in w.take_events() if isinstance(e, Message)]
    assert any("lost in the Test nebula" in t for t in said), said


def test_a_sensor_probe_sees_into_the_gas_close_by(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    w.add_ship("federation.dn", 0, -20000.0, 0.0)
    bc = w.add_ship("klingon.bc", 1, 30000.0, 0.0)
    p = _probe(w, 0, 30000.0 - PROBE_SIGHT - 500.0, 0.0)
    w.run(0.2)
    assert not _seen(w, 0, bc)                                     # just out of the probe's sight
    p.x += 1000.0
    w.run(0.2)
    c = w.observe(0).contact(bc.id)
    assert c is not None and c.visible and c.identified and c.haze == 0.0


def test_a_tachyon_burst_lights_ships_in_the_gas_for_a_while(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    dn = w.add_ship("federation.dn", 0, -10000.0, 0.0)
    bc = w.add_ship("klingon.bc", 1, 30000.0, 0.0)
    w.run(0.5)
    assert not _seen(w, 0, bc)
    spec = w.content.torpedoes["tachyon"]
    reveal_burst(w, SimpleNamespace(x=31000.0, y=0.0, spec=spec, owner=dn.id, side=0))   # type: ignore[arg-type]
    said = [e.text for e in w.take_events() if isinstance(e, Message)]
    assert any("1 hidden ship lit up" in t for t in said), said
    w.run(1)
    assert _seen(w, 0, bc)
    w.run(spec.reveal_cycles + 1)
    assert not _seen(w, 0, bc)


def test_a_torpedo_deep_in_the_gas_shows_only_to_a_probe(content) -> None:  # type: ignore[no-untyped-def]
    w = _world(content)
    w.add_ship("federation.dn", 0, 0.0, 0.0)
    w.add_ship("klingon.bc", 1, 60000.0, 0.0)
    w.run(0.2)
    rnd = SimpleNamespace(id=w.new_id(), side=1, x=30000.0, y=0.0)
    w.torpedoes.append(rnd)   # type: ignore[arg-type]
    try:
        from begin.sim.systems import sensors
        sensors.update_sensors(w)
        assert rnd.id not in w.intel[0].visible_ordnance
        _probe(w, 0, 31000.0, 0.0)
        sensors.update_sensors(w)
        assert rnd.id in w.intel[0].visible_ordnance
    finally:
        w.torpedoes.remove(rnd)   # type: ignore[arg-type]


def test_the_shroud_preset_carries_a_cloud(content) -> None:  # type: ignore[no-untyped-def]
    from begin.battle import build_battle

    shroud = next(p for p in load_presets() if p.id == "the-shroud")
    b = build_battle(content, shroud.setup())
    t = b.world.terrain
    assert t and t.clouds[0].name == "Devron nebula"
    me = b.world.ships[b.player_ship_id]
    assert t.gas(me.x, me.y) == 0.0                                 # she starts in open space, the gas in reach
    assert any(t.gas(s.x, s.y) < HIDDEN_AT for s in b.world.ships.values() if s.side == 1)


def test_a_data_probe_fired_into_the_gas_finds_her_and_flies_on(content) -> None:  # type: ignore[no-untyped-def]
    from begin.console.parser import ParseContext, parse

    w = _world(content)
    me = w.add_ship("federation.dn", 0, -5000.0, 0.0, course=90.0)
    bc = w.add_ship("klingon.bc", 1, 22000.0, 500.0)
    bc.desired_warp = 0.0

    def order(text: str) -> None:
        r = parse(text, ParseContext(me.id, w.observe(0)))
        assert r.error is None, r.error
        for cmd in r.commands:
            w.execute(cmd)

    order("unload all launchers")
    order("load launchers pxd2")
    w.run(10)
    order("fire probes 1 course 90")
    seen = False
    for _ in range(16):
        w.run(1)
        c = w.observe(0).contact(bc.id)
        seen = seen or bool(c is not None and c.visible and c.identified)
    assert seen
    assert w.probes, "a probe with no warhead doesn't spend itself on the first ship it passes"


def test_hidden_in_the_gas_her_crews_repair_as_if_out_of_battle(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.systems.repair import in_battle

    w = _world(content)
    dn = w.add_ship("federation.dn", 0, 30000.0, 0.0)
    w.add_ship("klingon.bc", 1, 22000.0, 0.0)                     # close, but in the gas too: blind
    w.run(1)
    assert not in_battle(w, dn)
    dn.x = 5000.0                                                  # in open space, 17,000 off: still out of range
    w.add_ship("klingon.bc", 1, 0.0, 0.0)                         # one she can be seen by, close
    w.run(0.2)
    assert in_battle(w, dn)


# ----------------------------------------------------------------------------- the map


def test_the_map_draws_the_cloud_and_rescales_only_when_it_must() -> None:
    import pygame

    from begin.ui.camera import Camera
    from begin.ui.nebula import SETTLE_FRAMES, NebulaLayer, name_position

    pygame.init()
    t = Terrain.of([ROUND])
    layer = NebulaLayer()
    cam = Camera(pygame.Rect(0, 0, 800, 450), cx=20000.0, cy=0.0, zoom=0.01)
    surf = pygame.Surface((800, 450))
    layer.draw(surf, cam, t)
    assert layer.builds == 1
    inside = surf.get_at(cam.to_screen(40000.0, 0.0))[:3]
    outside = surf.get_at(cam.to_screen(-15000.0, 0.0))[:3]
    assert sum(inside) > 30 and sum(outside) == 0                 # the gas glows; open space is left alone
    for _ in range(10):                                            # a slow pan stays inside the margin
        cam.cx += 300.0
        layer.draw(surf, cam, t)
    assert layer.builds == 1
    for z in (0.012, 0.015, 0.02):                                  # a zoom under way stretches the last picture
        cam.zoom = z
        surf.fill((0, 0, 0))
        layer.draw(surf, cam, t)
        assert layer.builds == 1 and sum(surf.get_at(cam.to_screen(40000.0, 0.0))[:3]) > 30
    for _ in range(SETTLE_FRAMES):                                  # once it holds, it is rescaled, once
        layer.draw(surf, cam, t)
    assert layer.builds == 2
    x, y = name_position(ROUND.build())
    assert ROUND.build().density(x, y) < 1.0 and y > 0             # the name sits at the top edge


def test_gas_that_hides_a_ship_is_always_drawn_as_gas() -> None:
    """The ragged edge of the art may wander out past the gas, never in past where a ship starts to hide."""
    import pygame

    from begin.ui.nebula import HIDE_DEPTH, UNITS, paint

    pygame.init()
    cloud = ROUND.build()
    t = HIDE_DEPTH
    assert t * t * (3 - 2 * t) == pytest.approx(HIDDEN_AT)
    art, x0, y1 = paint(cloud)
    dim = []
    for i in range(0, art.get_width(), 2):
        for j in range(0, art.get_height(), 2):
            if cloud.density(x0 + i * UNITS, y1 - j * UNITS) >= HIDDEN_AT:
                dim.append(sum(art.get_at((i, j))[:3]))
    dim.sort()
    assert dim and dim[len(dim) // 100] >= 40           # open space is 0: even a dark lane of dust reads as gas


def test_our_ship_in_the_gas_says_what_it_does_to_her() -> None:
    from begin.core.map_words import nebula_words, own_lines

    assert nebula_words("Devron nebula", 0.0, HIDDEN_AT) == ""
    assert nebula_words("Devron nebula", 0.2, HIDDEN_AT) == "Devron nebula: slowing to impulse"
    assert nebula_words("Devron nebula", 1.0, HIDDEN_AT) == "Devron nebula: impulse only, sensors blind"
    lines = own_lines(player=True, warp=3.0, cloaked=False, leaking=False, gas="Devron nebula: impulse only, sensors blind")
    assert any(n.words.endswith("sensors blind") for n in lines)


def test_a_retina_screen_stretches_the_cloud_mid_zoom_where_it_belongs() -> None:
    import pygame

    from begin.ui import gfx
    from begin.ui.camera import Camera
    from begin.ui.nebula import NebulaLayer

    pygame.init()
    t = Terrain.of([ROUND])
    gfx.set_scale(2.0)
    try:
        layer = NebulaLayer()
        cam = Camera(pygame.Rect(0, 0, 800, 450), cx=20000.0, cy=0.0, zoom=0.01)
        surf = gfx.Canvas((800, 450), 0, 2.0)
        layer.draw(surf, cam, t)
        cam.zoom = 0.014
        surf.fill((0, 0, 0))
        layer.draw(surf, cam, t)
        assert layer.builds == 1                                     # stretched, not rescaled
        assert sum(surf.get_at(cam.to_screen(40000.0, 0.0))[:3]) > 30
        assert sum(surf.get_at(cam.to_screen(-8000.0, 0.0))[:3]) == 0
    finally:
        gfx.set_scale(1.0)


def test_the_clouds_can_be_painted_before_the_first_frame() -> None:
    from begin.ui.nebula import NebulaLayer

    layer = NebulaLayer()
    t = Terrain.of([ROUND])
    layer.prepare(t)
    assert layer._for is t and len(layer._art) == 1 and layer.builds == 0      # painted, nothing scaled yet


def test_close_in_the_gas_dims_and_puffs_of_it_drift_at_two_depths() -> None:
    import pygame

    from begin.ui.camera import Camera
    from begin.ui.nebula import CLOSE_LIGHT, MOTE_ZOOM, NebulaLayer, close_light

    pygame.init()
    assert close_light(0.005) == 1.0 and close_light(1.0) == pytest.approx(CLOSE_LIGHT)
    t = Terrain.of([ROUND])
    layer = NebulaLayer()
    surf = pygame.Surface((800, 450))
    far = Camera(pygame.Rect(0, 0, 800, 450), cx=40000.0, cy=0.0, zoom=MOTE_ZOOM[0] * 0.9)
    layer._motes(surf, far, t)
    assert not any(pygame.transform.average_color(surf)[:3])                         # from afar: no puffs
    near = Camera(pygame.Rect(0, 0, 800, 450), cx=40000.0, cy=0.0, zoom=MOTE_ZOOM[1])
    layer._motes(surf, near, t)
    assert any(pygame.transform.average_color(surf)[:3])                         # close in the gas: puffs
    empty = pygame.Surface((800, 450))
    layer._motes(empty, Camera(pygame.Rect(0, 0, 800, 450), cx=-60000.0, cy=0.0, zoom=MOTE_ZOOM[1]), t)
    assert not any(pygame.transform.average_color(empty)[:3])                        # in open space: none
