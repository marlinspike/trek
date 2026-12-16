"""Nebula phase 3 [E]: enemy captains and the gas (ai/nebula.py). Each navy hunts a ship lost in the gas its own way
(in after her, or off the edge with probes and the odd blind salvo), the hive never enters it, a beaten captain may
hide there, and a patient one may lie in wait in its fringe."""

from __future__ import annotations

import math

from begin.ai.nebula import BLIND_MAX, EDGE_STANDOFF, edge_point, lurk_point
from begin.battle import BattleSetup, FleetSpec, ShipSpec, build_battle
from begin.console.parser import ParseContext, parse
from begin.sim.commands import FireAtPoint, FireTorpedoes, LaunchProbe
from begin.sim.terrain import HIDDEN_AT, Blob, CloudDef, Terrain, cloud_defs

ROUND = CloudDef(name="Test nebula", blobs=(Blob(40000.0, 0.0, 30000.0),))     # edge x = 10,000, core from 15,000
DEVRON = cloud_defs([{"name": "Devron nebula", "kind": "dust", "center": [60000, 0], "size": 95000, "seed": 4}])


def _battle(content, foe: str, seed: int, clouds=DEVRON, me_at=(0.0, -12000.0), foe_at=(0.0, 12000.0)):  # type: ignore[no-untyped-def]
    fl = [FleetSpec(0, [ShipSpec("federation.dn", x=me_at[0], y=me_at[1])], player=True),
          FleetSpec(1, [ShipSpec(foe, x=foe_at[0], y=foe_at[1])])]
    b = build_battle(content, BattleSetup(fl, seed=seed, clouds=clouds))
    me = b.world.ships[b.player_ship_id]
    them = next(s for s in b.world.ships.values() if s.side == 1)
    return b, b.world, me, them, b.captains[them.id]


def _order(w, me, text: str) -> None:  # type: ignore[no-untyped-def]
    res = parse(text, ParseContext(me.id, w.observe(0)))
    assert res.error is None, res.error
    for c in res.commands:
        w.execute(c)


def _hide_and_watch(w, me, them, seconds: float, each=None):  # type: ignore[no-untyped-def]
    """The Enterprise dives into the gas; run, and return the deepest gas `them` reached before their side had a fix on
    her again, and every command their captain gave."""
    _order(w, me, "hide")
    hidden = False
    deepest = 0.0
    found = False
    for _ in range(int(seconds * w.rules.ticks_per_cycle)):
        if each is not None:
            each()
        w.step()
        if not hidden and w.gas(me.x, me.y) >= HIDDEN_AT and not w.is_visible(1, me.id):
            hidden = True
        if hidden and not found:
            if w.is_visible(1, me.id):
                found = True
            else:
                deepest = max(deepest, w.gas(them.x, them.y))
    assert hidden
    return deepest, found


# ----------------------------------------------------------------------------- geometry


def test_the_edge_post_is_outside_the_gas_on_our_side_of_her_fix() -> None:
    t = Terrain.of([ROUND])
    ex, ey = edge_point(t, 0.0, 0.0, 30000.0, 0.0)
    assert t.gas(ex, ey) == 0.0
    assert 10000.0 - EDGE_STANDOFF - 300 < ex < 10000.0 - EDGE_STANDOFF + 300   # just outside the edge, toward us
    assert edge_point(t, 25000.0, 0.0, 30000.0, 0.0) == (25000.0, 0.0)          # the gas never ends on that line


def test_a_lurk_point_is_hidden_gas_near_her_and_none_when_she_is_in_the_gas() -> None:
    t = Terrain.of([ROUND])
    p = lurk_point(t, 20000.0, 20000.0, 0.0, 0.0)
    assert p is not None and t.gas(*p) >= HIDDEN_AT
    assert p[0] < 20000.0                                  # the near fringe, not the core
    assert lurk_point(t, 20000.0, 20000.0, 30000.0, 0.0) is None
    assert lurk_point(t, 200000.0, 0.0, 0.0, 0.0) is None   # too far for him to get there


def test_doctrines_carry_each_navys_way_with_the_gas(content) -> None:  # type: ignore[no-untyped-def]
    d = {k: content.factions[k].doctrine for k in ("federation", "klingon", "romulan", "orion", "borg")}
    assert d["klingon"].follow == 0.0 and d["klingon"].rage > 0          # holds the edge; goaded, charges in
    assert d["federation"].follow > 0.5                                  # Starfleet goes in after her
    assert d["romulan"].ambush > 0 and d["romulan"].cover > 0.5
    assert d["orion"].cover == 1.0
    assert d["borg"].follow < 0                                         # the hive never enters


# ----------------------------------------------------------------------------- hunting her


def test_a_klingon_holds_off_the_edge_and_probes_until_he_has_a_fix(content) -> None:  # type: ignore[no-untyped-def]
    b, w, me, kl, cap = _battle(content, "klingon.bc", seed=9301)
    launched: list[LaunchProbe] = []
    real = w.execute

    def spy(c):  # type: ignore[no-untyped-def]
        if isinstance(c, LaunchProbe) and c.ship_id == kl.id:
            launched.append(c)
        return real(c)

    w.execute = spy  # type: ignore[method-assign]
    deepest, found = _hide_and_watch(w, me, kl, 90.0)
    assert deepest == 0.0                                    # never a foot into the gas without a fix
    assert launched and all(c.sensor and c.points for c in launched)
    assert found                                             # and his probes find her
    assert any("going in" in t for _, t in cap.trace.entries)   # a fix: now he goes in after her


def test_a_goaded_klingon_charges_into_the_gas_after_her(content) -> None:  # type: ignore[no-untyped-def]
    b, w, me, kl, cap = _battle(content, "klingon.bc", seed=9301)
    kl.launchers = []                                        # no probes: only his blood takes him in

    def goad() -> None:
        kl.mood.anger, kl.mood.nemesis = 1.0, me.id

    deepest, _found = _hide_and_watch(w, me, kl, 120.0, each=goad)
    assert deepest > 0.0                                     # into the gas before any fix (the unprovoked one: never)
    assert any("blood up: going in" in t for _, t in cap.trace.entries)


def test_no_aimed_shot_at_a_stale_fix_and_only_a_few_blind_ones(content) -> None:  # type: ignore[no-untyped-def]
    b, w, me, kl, cap = _battle(content, "klingon.bc", seed=9305)
    kl.launchers = []
    shots: list[tuple[float, object]] = []
    real = w.execute

    def spy(c):  # type: ignore[no-untyped-def]
        if c.ship_id == kl.id and isinstance(c, (FireTorpedoes, FireAtPoint)):
            shots.append((w.time, c))
        return real(c)

    w.execute = spy  # type: ignore[method-assign]
    _hide_and_watch(w, me, kl, 240.0)
    lost_at = next(t / w.rules.ticks_per_cycle for t, txt in cap.trace.entries if "lost in the gas" in txt)
    later = [c for t, c in shots if t > lost_at + 1.0 and not w.is_visible(1, me.id)]
    assert not any(isinstance(c, FireTorpedoes) for c in later)
    blind = [c for c in later if isinstance(c, FireAtPoint)]
    assert 1 <= len(blind) <= BLIND_MAX


def test_the_hive_never_enters_the_gas(content) -> None:  # type: ignore[no-untyped-def]
    b, w, me, sp, cap = _battle(content, "borg.sp", seed=9301)
    deepest = 0.0
    _order(w, me, "hide")
    for _ in range(int(240 * w.rules.ticks_per_cycle)):
        w.step()
        deepest = max(deepest, w.gas(sp.x, sp.y))
        if w.outcome.over:
            break
    assert deepest == 0.0


# ----------------------------------------------------------------------------- hiding and waiting


def test_a_hurt_raider_runs_for_the_gas_goes_silent_and_holds_fire(content) -> None:  # type: ignore[no-untyped-def]
    gas = cloud_defs([{"name": "Gas", "kind": "dust", "center": [30000, 6000], "size": 30000, "seed": 2}])
    b, w, me, ra, cap = _battle(content, "orion.ra", seed=9301, clouds=gas, me_at=(0.0, -6000.0), foe_at=(0.0, 6000.0))
    ra.structure = ra.structure_max * 0.45
    w.run(60.0)
    assert any("running for the gas" in t for _, t in cap.trace.entries)
    assert w.gas(ra.x, ra.y) >= HIDDEN_AT and ra.silent
    assert cap.hidden_in_cover(w.observe(1), ra)


def test_a_romulan_may_lie_in_wait_in_the_fringe_and_strike_from_it(content) -> None:  # type: ignore[no-untyped-def]
    gas = cloud_defs([{"name": "Gas", "kind": "dust", "center": [20000, 0], "size": 26000, "seed": 2}])
    b, w, me, bp, cap = _battle(content, "romulan.bp", seed=9301, clouds=gas, me_at=(6000.0, -35000.0),
                                foe_at=(12000.0, 18000.0))
    _order(w, me, "warp 4")
    w.run(1.0)
    assert cap.gas.lurk is not None
    first = None
    for _ in range(int(90 * w.rules.ticks_per_cycle)):
        w.step()
        if first is None and any(t.owner == bp.id for t in w.torpedoes):
            first = w.gas(bp.x, bp.y)
    assert first is not None and first >= HIDDEN_AT          # her first salvo came out of the gas
    assert any("ambush sprung" in t for _, t in cap.trace.entries)
    assert math.isfinite(bp.x)


def test_science_calls_enemy_probes_coming_into_the_gas(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.events import Message

    b, w, me, kl, cap = _battle(content, "klingon.bc", seed=9301)
    said: list[str] = []
    _order(w, me, "hide")
    for _ in range(int(90 * w.rules.ticks_per_cycle)):
        w.step()
        said += [e.text for e in w.step_events if isinstance(e, Message) and "sensor probes into the gas" in e.text]
    assert said and all(t.startswith("Science:") for t in said)


def test_the_search_widens_and_new_probes_keep_clear_of_old_ones() -> None:
    from types import SimpleNamespace

    from begin.ai.nebula import PROBE_APART, SEARCH_MAX, hunt_points, search_ring

    t = Terrain.of([ROUND])
    fresh = SimpleNamespace(x=30000.0, y=0.0, vx=0.0, vy=0.0, age=5.0, visible=False)
    stale = SimpleNamespace(x=30000.0, y=0.0, vx=0.0, vy=0.0, age=120.0, visible=False)
    assert search_ring(t, fresh)[1] == 0.0
    assert 0.0 < search_ring(t, stale)[1] <= SEARCH_MAX
    pts = hunt_points(t, stale, taken=[(30000.0, 0.0)], n=4, turn=0.0)   # type: ignore[arg-type]
    assert len(pts) == 4 and all(t.gas(*p) > 0.0 for p in pts)
    assert all(math.hypot(p[0] - 30000.0, p[1]) >= PROBE_APART for p in pts)
    assert all(math.hypot(p[0] - q[0], p[1] - q[1]) >= PROBE_APART for i, p in enumerate(pts) for q in pts[:i])


def test_hunters_keep_after_her_when_she_is_lost_again(content) -> None:  # type: ignore[no-untyped-def]
    """The Shroud with only 'hide': once found and lost again, the Klingons keep hunting her down (Mac run 1 found them
    circling one spot while she drifted away)."""
    from begin.presets import load_presets

    shroud = next(p for p in load_presets() if p.id == "the-shroud")
    b = build_battle(content, shroud.setup(seed=8202))
    w = b.world
    me = w.ships[b.player_ship_id]
    _order(w, me, "hide")
    seen = lost_again = refound = False
    for _ in range(int(400 * w.rules.ticks_per_cycle)):
        w.step()
        v = w.is_visible(1, me.id)
        if seen and not v and w.time > 65:
            lost_again = True
        if lost_again and v:
            refound = True
            break
        seen = v
    assert lost_again and refound
