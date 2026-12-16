"""Nebula phase 2 [E]: sensor probes that stop and listen, the orders that send them, hiding, silent running,
crew glimpses in the gas and the officers' counsel there (sim/probing.py, sim/terrain.py)."""

from __future__ import annotations

import math

import pytest

from begin.console.parser import ParseContext, parse
from begin.crew.counsel import moves
from begin.crew.situation import build
from begin.sim.commands import Hide, LaunchProbe, RunSilent, SetHelm
from begin.sim.probing import FAN_SPACING, LEAD, PICKET_ABEAM, deep_point, fan_points, picket_point
from begin.sim.systems.sensors import glimpse_chance
from begin.sim.terrain import (
    GLIMPSE_RANGE, PROBE_LISTEN, PROBE_NOTICE, PROBE_SIGHT, SILENT_SIGHT, SILENT_WARP, Blob, CloudDef, Terrain,
)
from begin.sim.world import World

# one round cloud, 60,000 across, centred 40,000 east of the origin: its edge is at x = 10,000, its core from 15,000
ROUND = CloudDef(name="Test nebula", blobs=(Blob(40000.0, 0.0, 30000.0),))


def _world(content, seed: int = 4):  # type: ignore[no-untyped-def]
    w = World(content, seed=seed)
    w.terrain = Terrain.of([ROUND])
    fed = w.add_ship("federation.dn", 0, 0.0, 0.0, name="Enterprise")
    kl = w.add_ship("klingon.bc", 1, 6000.0, 0.0, name="Votek")
    return w, fed, kl


def _hold(*ships) -> None:  # type: ignore[no-untyped-def]
    for s in ships:
        s.desired_warp = s.warp = 0.0


def _cmds(w, me, text):  # type: ignore[no-untyped-def]
    res = parse(text, ParseContext(me.id, w.observe(0)))
    assert res.error is None, f"{text!r}: {res.error}"
    return res.commands


def _lose_in_gas(w, kl, x: float = 30000.0) -> None:  # type: ignore[no-untyped-def]
    """Let us see her, then put her deep in the gas so we lose her there."""
    w.run(1.0)
    assert w.is_visible(0, kl.id)
    kl.x, kl.y = x, 2000.0
    _hold(kl)
    w.run(1.0)
    c = w.intel[0].contacts[kl.id]
    c.x, c.y = kl.x, kl.y          # her last fix: where she went in (as if we had watched her dive)
    assert not w.is_visible(0, kl.id)


# ----------------------------------------------------------------------------- where probes go


def test_a_fan_searches_the_nearest_thick_gas_spaced_apart() -> None:
    t = Terrain.of([ROUND])
    pts = fan_points(t, [], 0.0, 0.0)
    assert len(pts) == 3
    assert all(t.gas(*p) >= 0.5 for p in pts)
    assert all(math.dist(a, b) >= FAN_SPACING - 1 for i, a in enumerate(pts) for b in pts[i + 1:])
    assert max(math.dist(p, (0.0, 0.0)) for p in pts) < 50000      # the near side of the cloud, not the far


def test_a_fan_goes_first_to_ships_lost_in_the_gas() -> None:
    from types import SimpleNamespace

    t = Terrain.of([ROUND])
    lost = SimpleNamespace(x=52000.0, y=9000.0, vx=0.0, vy=300.0, age=8.0, visible=False)
    seen = SimpleNamespace(x=30000.0, y=0.0, vx=0.0, vy=0.0, age=0.0, visible=True)
    pts = fan_points(t, [seen, lost], 0.0, 0.0)
    assert pts[0] == pytest.approx((52000.0, 9000.0 + 300.0 * (8.0 + LEAD)))   # where she should be by the time
    assert pts[1][1] == pytest.approx(pts[0][1]) and abs(pts[1][0] - 52000.0) == pytest.approx(FAN_SPACING)


def test_no_cloud_no_fan_and_no_cover() -> None:
    assert fan_points(Terrain(), [], 0.0, 0.0) == []
    assert deep_point(Terrain(), 0.0, 0.0) is None


def test_cover_is_the_nearest_deep_gas_or_here() -> None:
    t = Terrain.of([ROUND])
    x, y = deep_point(t, 0.0, 0.0)  # type: ignore[misc]
    assert t.gas(x, y) == 1.0 and 15000 < x < 25000 and abs(y) < 1
    assert deep_point(t, 40000.0, 5000.0) == (40000.0, 5000.0)


def test_a_picket_parks_off_the_beam() -> None:
    x, y = picket_point(0.0, 0.0, 0.0)
    assert math.hypot(x, y) == pytest.approx(PICKET_ABEAM)
    assert x < 0 and abs(y) < 1                               # heading north, port is west


# ----------------------------------------------------------------------------- the orders, every way they are said


@pytest.mark.parametrize("text", ["probe neb", "probe the nebula", "probe nebula", "send probes into the nebula",
                                  "launch a probe into the cloud", "search the nebula with probes"])
def test_probe_the_nebula_sends_three_sensor_probes(content, text: str) -> None:  # type: ignore[no-untyped-def]
    w, fed, _ = _world(content)
    w.run(1.0)
    probes = [c for c in _cmds(w, fed, text) if isinstance(c, LaunchProbe)]
    assert len(probes) == 1 and probes[0].sensor and len(probes[0].points) == 3


@pytest.mark.parametrize("text", ["picket", "drop a picket", "launch a picket probe", "post a sentry"])
def test_picket_words(content, text: str) -> None:  # type: ignore[no-untyped-def]
    w, fed, _ = _world(content)
    (cmd,) = _cmds(w, fed, text)
    assert isinstance(cmd, LaunchProbe) and len(cmd.points) == 1


@pytest.mark.parametrize("text,on", [("silent", True), ("run silent", True), ("rig for silent running", True),
                                     ("silent running", True), ("go dark", True), ("silent off", False),
                                     ("end silent running", False)])
def test_silent_words(content, text: str, on: bool) -> None:  # type: ignore[no-untyped-def]
    w, fed, _ = _world(content)
    (cmd,) = _cmds(w, fed, text)
    assert isinstance(cmd, RunSilent) and cmd.on is on


@pytest.mark.parametrize("text", ["hide", "hide in the nebula", "take us into the nebula", "into the nebula",
                                  "duck into the cloud"])
def test_hide_words(content, text: str) -> None:  # type: ignore[no-untyped-def]
    w, fed, _ = _world(content)
    assert [type(c) for c in _cmds(w, fed, text)] == [Hide]


def test_probe_a_point_and_a_ship_lost_in_the_gas(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    (pt,) = _cmds(w, fed, "probe 90 12000")
    assert pt.points[0] == pytest.approx((12000.0, 0.0), abs=1e-6)
    _lose_in_gas(w, kl)
    (cmd,) = _cmds(w, fed, "probe votek")
    assert cmd.sensor and cmd.points == ((kl.x, kl.y),) and cmd.target == kl.id
    (old,) = _cmds(w, fed, "probe 1 course 80")                   # the old forms still fire the launchers
    assert not old.sensor and not old.points and old.course == 80


# ----------------------------------------------------------------------------- probes in flight


def test_sensor_probes_stop_listen_and_go_dark(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    _hold(fed, kl)
    w.run(3.0)                                                   # the launchers load
    w.submit(LaunchProbe(ship_id=fed.id, points=((20000.0, 0.0),), sensor=True))
    w.run(15.0)
    (p,) = [p for p in w.probes if p.owner == fed.id]
    assert p.listening and math.hypot(p.x - 20000.0, p.y) < 1.0
    w.run(PROBE_LISTEN + 5.0)
    assert not [p for p in w.probes if p.owner == fed.id]          # gone dark, quietly


def test_a_coasting_probe_stops_where_it_hears_a_hidden_ship(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    _lose_in_gas(w, kl, 25000.0)
    _hold(fed)
    w.run(2.0)
    w.submit(LaunchProbe(ship_id=fed.id, points=((45000.0, 2000.0),), sensor=True))
    for _ in range(30):
        w.run(1.0)
        if any(p.listening for p in w.probes):
            break
    (p,) = [p for p in w.probes if p.owner == fed.id]
    assert p.listening and p.x < 25000.0 and w.is_visible(0, kl.id)   # stopped short of its point, on her


def test_probe_the_nebula_finds_a_ship_hidden_in_it(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    _lose_in_gas(w, kl, 33000.0)
    _hold(fed)
    for cmd in _cmds(w, fed, "probe neb"):
        w.submit(cmd)
    for _ in range(60):
        w.run(1.0)
        if w.is_visible(0, kl.id):
            break
    assert w.is_visible(0, kl.id)


def test_a_stopped_probe_is_seen_only_close(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    _hold(fed, kl)
    w.run(3.0)
    w.submit(LaunchProbe(ship_id=fed.id, points=((6000.0, PROBE_NOTICE + 900.0),), sensor=True))
    w.run(4.0)
    (p,) = [p for p in w.probes if p.owner == fed.id]
    assert p.listening and p.id not in w.intel[1].visible_ordnance
    kl.y = p.y - PROBE_NOTICE * 0.5
    w.run(0.2)
    assert p.id in w.intel[1].visible_ordnance


def test_silent_running_holds_warp_1_and_shrinks_a_probe_s_sight(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    w.submit(RunSilent(ship_id=fed.id))
    w.submit(SetHelm(ship_id=fed.id, warp=0.5))
    w.run(2.0)
    assert fed.silent and fed.warp <= SILENT_WARP
    w.submit(SetHelm(ship_id=fed.id, warp=6.0))                    # faster than warp 1 ends it
    w.run(0.2)
    assert not fed.silent
    assert SILENT_SIGHT < PROBE_SIGHT


def test_hide_runs_for_deep_gas_then_slows(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    kl.x = -20000.0                                              # out of the way
    _hold(kl)
    w.submit(Hide(ship_id=fed.id))
    w.run(1.0)
    assert fed.hide_at is not None and 3 < fed.desired_warp <= fed.cls.cruise_warp   # cruise: the drives hold
    for _ in range(120):
        w.run(1.0)
        if fed.hide_at is None:
            break
    assert fed.hide_at is None and w.gas(fed.x, fed.y) == 1.0 and fed.desired_warp <= SILENT_WARP
    assert all(d.health > 0.9 for d in fed.drives)                # she got there with her drives whole


def test_silent_running_shows_under_our_name(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.map_lines import own_ship_lines

    w, fed, kl = _world(content)
    w.submit(RunSilent(ship_id=fed.id))
    w.run(0.2)
    assert "SILENT" in [n.words for n in own_ship_lines(w.observe(0), fed, True, None, {})]


def test_hunting_a_ship_lost_in_the_gas_sends_probes(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.objectives import Planner, plan_hunt
    from begin.sim.objectives import Objective

    w, fed, kl = _world(content)
    _lose_in_gas(w, kl)
    out = plan_hunt(Planner("seven", "Science"), w.observe(0), fed,
                    Objective(goal="hunt", group="hunt", targets=(kl.id,)), None)
    probes = [c for c in out if isinstance(c, LaunchProbe)]
    assert probes and probes[0].points[0] == (kl.x, kl.y)


# ----------------------------------------------------------------------------- glimpses


def test_glimpses_need_a_close_crew_and_a_ship_that_moves(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    fed.warp = kl.warp = 3.0
    close = glimpse_chance(fed, kl, 2000.0)
    assert close > glimpse_chance(fed, kl, 6000.0) > 0.0
    assert glimpse_chance(fed, kl, GLIMPSE_RANGE + 1) == 0.0
    assert 0.0 < glimpse_chance(kl, fed, 2000.0) < close          # a Klingon crew's sensors are rougher than ours
    kl.warp = 0.0
    assert glimpse_chance(fed, kl, 2000.0) < close
    kl.warp, kl.silent = 3.0, True
    assert glimpse_chance(fed, kl, 2000.0) < close * 0.1          # silent: next to impossible
    assert glimpse_chance(kl, fed, 2000.0) == 0.0                 # and a silent ship's own scans are off


def test_a_glimpse_shows_her_hazy_for_a_moment(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    _lose_in_gas(w, kl, 20000.0)
    kl.glimpse, kl.glimpse_side = 3.0, 0
    w.run(0.2)
    c = w.intel[0].contacts[kl.id]
    assert c.visible and c.haze > 0 and c.uncertainty > 0          # a rough fix, not her exact position
    w.run(4.0)
    assert not w.is_visible(0, kl.id)


# ----------------------------------------------------------------------------- the counsel


def test_seven_proposes_probing_for_a_ship_lost_in_the_gas(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    _lose_in_gas(w, kl)
    keys = {m.key: m for m in moves(build(w.observe(0), fed))}
    assert "probe-nebula" in keys and keys["probe-nebula"].steps[0].line == "probe nebula"


def test_outgunned_near_a_nebula_the_helm_proposes_cover(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _world(content)
    for i in range(3):
        w.add_ship("klingon.bc", 1, -4000.0 - 2000 * i, 3000.0)
    fed.x = 2000.0
    w.run(1.0)
    s = build(w.observe(0), fed)
    assert s.outgunned and 0 < s.cover < 25000
    keys = {m.key for m in moves(s)}
    assert "nebula" in keys


def test_running_silent_rejects_active_scans(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.commands import Rejected, Scan

    w, fed, kl = _world(content)
    w.run(1.0)
    fed.silent = True
    with pytest.raises(Rejected):
        Scan(ship_id=fed.id, target=kl.id).validate(w, fed)
