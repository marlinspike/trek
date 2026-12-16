"""Disable at range: officers fight an armed ship from torpedo range and cripple her before she can close [E]."""

from __future__ import annotations

import dataclasses
import math

from begin.battle import build_battle
from begin.crew.counsel import counsel
from begin.crew.helm import STANDOFF_MARGIN, standoff_range
from begin.crew.officers import closing_threat, range_aim
from begin.presets import load_presets
from begin.session.battle import BattleSession


def _session(content, preset: str = "dreadnought-duel", seconds: float = 0.0) -> BattleSession:  # type: ignore[no-untyped-def]
    b = build_battle(content, next(p for p in load_presets() if p.id == preset).setup())
    s = BattleSession(b, hidden={}, llm={}, career={}, chatter=False)
    s.paused = False
    s.run_console("delegate all")
    while b.world.time < seconds and not b.world.outcome.over:
        s.update(0.25, 1.0)
    return s


def _place(s: BattleSession, sid: int, d: float) -> None:
    w = s.world
    me = w.ships[s.player_id]  # type: ignore[index]
    w.ships[sid].x, w.ships[sid].y = me.x + d, me.y
    w.step()
    s.obs = w.observe(s.side)


def test_a_fast_ship_far_off_loses_her_engines_first_and_a_close_one_is_left_alone(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    fast = next(x for x in w.ships.values() if x.side != me.side and x.cls.max_warp > me.cls.max_warp)
    slow = next(x for x in w.ships.values() if x.side != me.side and x.cls.max_warp < me.cls.max_warp)
    _place(s, fast.id, 12000.0)
    assert range_aim(s.obs, me, s.obs.contact(fast.id)) == "propulsion"
    _place(s, slow.id, 12000.0)
    assert range_aim(s.obs, me, s.obs.contact(slow.id)) == "weapons"          # we can keep away from her anyway
    _place(s, fast.id, fast.cls.banks_range * 0.8)
    assert range_aim(s.obs, me, s.obs.contact(fast.id)) is None               # already in her reach


def test_the_helm_holds_an_armed_ship_outside_her_phasers(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    slow = next(x for x in w.ships.values() if x.side != me.side and x.cls.max_warp < me.cls.max_warp)
    _place(s, slow.id, 9000.0)
    want = standoff_range(s.obs, me, s.obs.contact(slow.id))  # type: ignore[arg-type]
    assert want is not None and want >= slow.cls.banks_range * STANDOFF_MARGIN
    fast = next(x for x in w.ships.values() if x.side != me.side and x.cls.max_warp > me.cls.max_warp)
    _place(s, fast.id, fast.cls.banks_range)                                   # a faster ship on top of us
    want = standoff_range(s.obs, me, s.obs.contact(fast.id))  # type: ignore[arg-type]
    assert want is not None and want >= fast.cls.banks_range                  # no knife fight while she's armed


def test_a_ship_coming_in_close_is_dealt_with_before_the_one_far_off(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    foes = [x for x in w.ships.values() if x.side != me.side]
    for i, f in enumerate(foes):
        f.x, f.y = me.x + 20000.0 + 1000 * i, me.y
    _place(s, foes[0].id, foes[0].cls.banks_range * 2.0)
    far = s.obs.contact(foes[1].id)
    assert far is not None
    near = closing_threat(s.obs, me, far)
    assert near is not None and near.id == foes[0].id


def test_the_first_tactic_is_to_cripple_her_from_range_and_phasers_wait_until_she_is_disarmed(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, seconds=8.0)
    sit = s.situation()
    assert sit is not None
    plans = counsel(sit, s.officers(), s.dry_run)
    first = next(p for p in plans if p.station == "tactical")
    # against Klingons the opening may be to goad one into a charge (test_hot_blood.py): either way, at our range
    assert first.title.startswith("Goad ") or ("from range" in first.title and any(
        st.line.startswith("elude ") for st in first.steps))
    assert not any(p.title.startswith("Close and finish") for p in plans)
    e = min((x for x in sit.enemies if x.visible), key=lambda x: x.range)
    near = dataclasses.replace(sit, enemies=tuple(dataclasses.replace(x, range=math.inf) if x.id != e.id else
                                                  dataclasses.replace(x, range=e.her_phaser_range * 0.9)
                                                  for x in sit.enemies))
    assert not any(p.title.endswith("from range") for p in counsel(near, s.officers(), s.dry_run))  # inside her reach: too late for it
