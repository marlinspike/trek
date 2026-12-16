"""Patient Romulans: they wait under the cloak for an opening, and a tachyon spread finds them [E]."""

from __future__ import annotations

import dataclasses
import math

from begin.ai.captain import AICaptain
from begin.battle import build_battle
from begin.crew.counsel import counsel
from begin.presets import load_presets
from begin.session.battle import BattleSession
from begin.sim.projects import SPREAD_STEP, spread_points


def _session(content, seconds: float = 0.0) -> BattleSession:  # type: ignore[no-untyped-def]
    b = build_battle(content, next(p for p in load_presets() if p.id == "romulan-ambush").setup())
    s = BattleSession(b, hidden={}, llm={}, career={}, chatter=False)
    s.paused = False
    s.run_console("delegate all")
    while b.world.time < seconds and not b.world.outcome.over:
        s.update(0.25, 1.0)
    return s


def test_a_spread_overlaps_and_fans_across_her_track() -> None:
    pts = spread_points(0.0, 10000.0, 90.0, 3, 6000.0)                  # heading east
    assert pts[0] == (0.0, 10000.0)
    assert all(abs(x) < 1e-6 for x, _ in pts)                            # across her track: north and south of her
    gap = math.dist(pts[0], pts[1])
    assert abs(gap - 6000.0 * SPREAD_STEP) < 1e-6 and gap < 2 * 6000.0     # neighbouring bursts overlap


def test_a_stalkers_spread_runs_down_the_corridor_to_us_first() -> None:
    pts = spread_points(0.0, 12000.0, 90.0, 3, 6000.0, toward=(0.0, 0.0))   # she vanished due north of us
    assert pts[0] == (0.0, 12000.0)
    assert abs(pts[1][0]) < 1e-6 and 3000.0 - 1e-6 <= pts[1][1] < 12000.0      # nearer us, not closer than half a burst
    assert abs(pts[2][1] - 12000.0) < 1e-6 and abs(pts[2][0]) > 1000.0        # then to one side of her


def test_a_patient_captain_waits_for_an_opening_and_takes_one(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    rom = next(x for x in w.ships.values() if x.side != me.side and x.cls.can_cloak)
    cap = next(c for c in w.controllers if isinstance(c, AICaptain) and c.ship_id == rom.id)
    assert cap.personality.doctrine.patience > 0
    rom.x, rom.y = me.x, me.y + 9000.0
    w.step()
    obs = w.observe(rom.side)
    c = obs.contact(me.id)
    assert c is not None
    cap.cloaked_at = obs.tick
    calm = dataclasses.replace(c, warp=0.0)
    assert cap._strike_now(obs, rom, calm, 9000.0, 20000.0) is None        # nothing tempting yet: she waits
    hurt = dataclasses.replace(c, scan=dataclasses.replace(c.scan, structure_frac=0.4) if c.scan else None,
                               assessed=None)
    if hurt.scan is not None:
        assert cap._strike_now(obs, rom, hurt, 9000.0, 20000.0) == "she is hurt"
    leaving = dataclasses.replace(c, warp=6.0, course=0.0)                  # we head straight away from her (north)
    rom.y = me.y - 9000.0
    assert cap._opening(leaving, rom) == "she is running"
    still = dataclasses.replace(c, warp=0.0, scan=None, assessed=None)
    assert cap._strike_now(obs, rom, still, rom.cls.banks_range, 20000.0) == "close in"
    cap.cloaked_at = obs.tick - int(cap.personality.doctrine.patience * obs.rules.ticks_per_cycle) - 1
    assert cap._strike_now(obs, rom, still, 9000.0, 20000.0) == "done waiting"


def test_tachyon_spread_fires_every_detector_around_her_track(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    rom = next(x for x in w.ships.values() if x.side != me.side and x.cls.can_cloak)
    rom.x, rom.y = me.x, me.y + 12000.0
    w.step()
    s.obs = w.observe(s.side)
    s.run_console("design tachyon")
    while not any(t.loaded is not None and t.loaded.ordnance == "tachyon" for t in me.tubes) and w.time < 60:
        s.update(0.25, 1.0)
    held = sum(1 for t in me.tubes if t.loaded is not None and t.loaded.ordnance == "tachyon")
    assert held == 3
    s.run_console(f"tachyon spread #{rom.id}")
    for _ in range(4):
        w.step()
    flying = [o for o in w.observe(s.side).ordnance() if o.friendly and o.owner == me.id]
    assert not any(t.loaded is not None and t.loaded.ordnance == "tachyon" for t in me.tubes)   # all three went
    assert len(flying) >= 3


def test_spock_offers_to_draw_a_cloaked_romulan_out(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, seconds=4.0)
    sit = s.situation()
    assert sit is not None
    e = next(x for x in sit.enemies if x.patient)
    dark = dataclasses.replace(sit, enemies=tuple(dataclasses.replace(x, visible=False, cloaked_hint=True, range=12000.0)
                                                  if x.id == e.id else dataclasses.replace(x, range=math.inf)
                                                  for x in sit.enemies))
    plans = counsel(dark, s.officers(), s.dry_run)
    lure = next((p for p in plans if p.title.startswith("Draw ")), None)
    assert lure is not None and lure.steps[0].line.startswith("helm ")


def test_the_science_officer_builds_detectors_once_a_romulan_is_identified(content) -> None:  # type: ignore[no-untyped-def]
    from begin.battle import quick_battle, start

    b = start(content, quick_battle(content, 0, enemy_faction="romulan", enemies=1), "captain")
    s = BattleSession(b, hidden={}, llm={}, career={}, chatter=False)
    s.paused = False
    s.run_console("delegate all")
    me = s.world.ships[s.player_id]  # type: ignore[index]
    built = False
    while s.world.time < 30.0 and not built:
        s.update(0.25, 1.0)
        built = "tachyon" in me.projects or any(t.loaded is not None and t.loaded.ordnance == "tachyon"
                                                for t in me.tubes)
    assert built                    # before she has had the chance to vanish for long, not twenty seconds after
