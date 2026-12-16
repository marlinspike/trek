"""Measured torpedo fire: ships carry a few dozen rounds and each navy spends them by its nature [E].

Reuben, 2026-12-16: "space battles aren't hailstorms of torpedoes ... Only the Enterprise carries a bundle. Others have
limited capacities. They must be measured in how they fire", and races fire by their predispositions: early, late, in
volleys of anger or desperation, or strategically.
"""

from __future__ import annotations

import dataclasses

from begin.ai.captain import AICaptain
from begin.battle import build_battle
from begin.content.schema import FireHabit
from begin.crew.officers import OfficerBrain
from begin.presets import load_presets
from begin.session.battle import BattleSession
from begin.sim.ship import Ship


def _session(content, preset: str = "dreadnought-duel") -> BattleSession:  # type: ignore[no-untyped-def]
    b = build_battle(content, next(p for p in load_presets() if p.id == preset).setup())
    s = BattleSession(b, hidden={}, llm={}, career={}, chatter=False)
    s.paused = False
    s.run_console("delegate all")
    return s


def _captain(s: BattleSession, ship: Ship) -> AICaptain:
    return next(c for c in s.world.controllers if isinstance(c, AICaptain) and not isinstance(c, OfficerBrain)
                and c.ship_id == ship.id)


def _enemy(s: BattleSession, faction: str) -> Ship:
    me = s.world.ships[s.player_id]  # type: ignore[index]
    return next(x for x in s.world.ships.values() if x.side != me.side and x.faction == faction and x.tubes)


def _set_up(s: BattleSession, k: Ship, d: float):  # type: ignore[no-untyped-def]
    """Her ship `d` from the Enterprise, our shields up, and what she sees of us."""
    w = s.world
    me = w.ships[s.player_id]  # type: ignore[index]
    k.x, k.y = me.x + d, me.y
    w.step()
    obs = w.observe(k.side)
    c = obs.contact(me.id)
    assert c is not None
    return obs, c


def test_only_the_enterprise_carries_a_deep_magazine(content) -> None:  # type: ignore[no-untyped-def]
    deep = sorted(k for k, c in content.classes.items() if c.tubes and c.torps_carried > 1000)
    assert deep and all(k.startswith("federation.dn") for k in deep)
    for k, c in content.classes.items():
        if c.tubes and not k.startswith("federation.dn") and c.faction != "borg":
            assert c.torps_carried <= 60, k          # a few dozen rounds: a dozen or so full volleys at most


def test_every_navy_but_the_hive_keeps_a_fire_discipline_and_each_its_own(content) -> None:  # type: ignore[no-untyped-def]
    habits = {f.doctrine.id: f.doctrine.fire for f in content.factions.values()}
    assert habits["collective"] is None                    # the Borg have their own script
    nav = {k: h for k, h in habits.items() if h is not None}
    assert {"starfleet", "klingon", "romulan", "orion"} <= set(nav)
    assert len({dataclasses.astuple(h) for h in nav.values()}) == len(nav)
    k, r, o, sf = nav["klingon"], nav["romulan"], nav["orion"], nav["starfleet"]
    assert o.open > sf.open > k.open                       # Orions pull the trigger early; Klingons close for phasers
    assert k.fury > r.fury and sf.fury == 0.0              # anger empties a Klingon's tubes; never a Starfleet ship's
    assert o.desperate > k.desperate > 0 and sf.desperate == 0.0
    assert r.spacing > k.spacing > o.spacing               # the patient Romulan waits longest between strikes
    bridge = content.factions["federation"].doctrine.bridge_fire
    assert bridge is not None and bridge.spacing < sf.spacing and bridge.reserve == 0.0


def test_a_klingon_who_has_just_fired_waits_before_the_next_salvo(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    k = _enemy(s, "klingon")
    cap = _captain(s, k)
    obs, c = _set_up(s, k, 6000.0)
    habit = cap._habit()
    assert habit is not None
    tubes = len(k.tubes)
    first = cap._measured(obs, k, c, 6000.0, tubes, tubes, habit)
    assert 0 < first < tubes                               # a measured salvo: part of the tubes, not all of them
    cap.last_salvo = obs.tick
    assert cap._measured(obs, k, c, 6000.0, tubes, tubes, habit) == 0


def test_blood_up_or_cornered_a_klingon_throws_the_discipline_away(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    k = _enemy(s, "klingon")
    cap = _captain(s, k)
    obs, c = _set_up(s, k, 6000.0)
    habit = cap._habit()
    assert habit is not None
    tubes = len(k.tubes)
    calm = cap._opens_at(k, c)
    cap.personality = dataclasses.replace(cap.personality, discipline=0.5)
    measured = cap._measured(obs, k, c, 6000.0, tubes, tubes, habit)
    cap.last_salvo = obs.tick - int(6.0 / obs.rules.dt)      # six seconds since the last: too soon when calm
    assert cap._measured(obs, k, c, 6000.0, tubes, tubes, habit) == 0
    k.mood.headlong, k.mood.nemesis = True, c.id
    assert cap._measured(obs, k, c, 6000.0, tubes, tubes, habit) > measured
    assert cap._opens_at(k, c) > calm                      # and from further out
    k.mood.headlong = False
    cap.last_salvo = obs.tick
    k.structure = k.structure_max * (habit.desperate - 0.05)
    assert cap._measured(obs, k, c, 6000.0, tubes, tubes, habit) == tubes   # everything left, no waiting


def test_the_reserve_waits_for_a_moment_that_counts(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    k = _enemy(s, "klingon")
    cap = _captain(s, k)
    habit = dataclasses.replace(cap._habit() or FireHabit(), spacing=0.0, reserve=0.5)
    tubes = len(k.tubes)
    k.torps_remaining = 1
    obs, c = _set_up(s, k, 9000.0)
    assert cap._measured(obs, k, c, 9000.0, tubes, tubes, habit) == 0             # far off and whole: kept
    near = k.cls.banks_range
    obs, c = _set_up(s, k, near)
    assert cap._measured(obs, k, c, near, tubes, tubes, habit) > 0               # she's close in: spend it


def test_an_orion_fires_from_further_out_than_a_romulan(content) -> None:  # type: ignore[no-untyped-def]
    so = _session(content, "pirate-hunt")
    o = _enemy(so, "orion")
    co = _captain(so, o)
    sr = _session(content, "romulan-ambush")
    r = _enemy(sr, "romulan")
    cr = _captain(sr, r)
    _, c1 = _set_up(so, o, 9000.0)
    _, c2 = _set_up(sr, r, 9000.0)
    assert co._opens_at(o, c1) > cr._opens_at(r, c2)


def test_our_officers_fire_by_the_enterprise_bridge_habit(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    while s.world.time < 2.0:
        s.update(0.25, 1.0)
    brains = [b for c in s.world.controllers for b in getattr(c, "brains", {}).values()]
    assert brains and all(isinstance(b, OfficerBrain) for b in brains)
    assert all(b._habit() == content.factions["federation"].doctrine.bridge_fire for b in brains)


def test_closing_is_worth_it_once_her_tubes_are_out(content) -> None:  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    from begin.crew.objectives import torpedoes_spent

    dn = content.classes["federation.dn"]
    tubes = {f"tube{i + 1}": 0 for i in range(dn.tubes)}
    c = SimpleNamespace(cls=dn, fired=0, scan=SimpleNamespace(subsystems=dict(tubes, bank1=0)))
    assert not torpedoes_spent(c)                          # unscanned or whole: her tubes are the danger
    for i in range(dn.tubes * 2 // 3 + 1):
        c.scan.subsystems[f"tube{i + 1}"] = 50
    assert torpedoes_spent(c)                              # two thirds of them out: close for phasers
    assert torpedoes_spent(SimpleNamespace(cls=content.classes["orion.an"], fired=0, scan=None)) == (
        content.classes["orion.an"].tubes == 0)


def test_counting_her_rounds_tells_when_her_magazine_is_spent(content) -> None:  # type: ignore[no-untyped-def]
    """Reuben, 2026-12-16: close for the kill once there is less danger of torpedoes. Our officers count every round
    she fires; down to what her tubes can hold, one last salvo is a risk worth closing through."""
    from types import SimpleNamespace

    from begin.crew.objectives import torpedoes_spent

    dr = content.classes["klingon.dr"]
    c = SimpleNamespace(cls=dr, fired=dr.torps_carried - dr.tubes - 1, scan=None)
    assert not torpedoes_spent(c)
    c.fired += 1
    assert torpedoes_spent(c)


def test_every_side_watching_her_counts_the_rounds_she_launches(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.systems import sensors

    s = _session(content)
    w = s.world
    me = w.ships[s.player_id]  # type: ignore[index]
    k = _enemy(s, "klingon")
    _set_up(s, k, 6000.0)
    seen = w.intel[me.side].contacts[k.id]
    assert seen.visible
    before = seen.fired
    sensors.count_rounds(w, k, 3)
    assert seen.fired == before + 3
    assert w.observe(me.side).contact(k.id).fired == before + 3  # type: ignore[union-attr]
    mine = w.intel[k.side].contacts.get(k.id)
    assert mine is None or mine.fired == 0                 # her own side doesn't tally her


def test_our_helm_closes_once_her_magazine_is_spent(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.helm import standoff_range

    s = _session(content)
    w = s.world
    me = w.ships[s.player_id]  # type: ignore[index]
    k = _enemy(s, "klingon")
    for o in w.ships.values():                             # a duel: only her
        if o.side != me.side and o.id != k.id:
            o.x, o.y = me.x - 90000.0, me.y
    _set_up(s, k, 6000.0)
    obs = w.observe(me.side)
    c = obs.contact(k.id)
    assert c is not None and c.cls is not None
    assert standoff_range(obs, me, c) is not None          # whole and armed: we hold her at torpedo range
    spent = dataclasses.replace(c, _fired=c.cls.torps_carried)
    assert standoff_range(obs, me, spent) is None          # her magazine counted off: in for the phaser kill


def test_klingons_hold_no_face_off_and_a_romulan_is_never_lured_out_of_one(content) -> None:  # type: ignore[no-untyped-def]
    """Begin's Klingons "bring a phaser to a torpedo fight", and Reuben: they "would just be lured into a fight"."""
    s = _session(content)
    k = _enemy(s, "klingon")
    cap = _captain(s, k)
    cap.personality = dataclasses.replace(cap.personality, discipline=1.0)
    k.mood.anger = 0.0
    assert not cap._holds_faceoff(k)                       # even the coolest Klingon closes for the knife fight
    sr = _session(content, "romulan-ambush")
    r = _enemy(sr, "romulan")
    rc = _captain(sr, r)
    r.mood.anger = 1.0
    assert rc._holds_faceoff(r)                            # a Romulan is never lured in by temper


def test_a_hurt_friend_draws_a_klingon_and_repels_an_orion(content) -> None:  # type: ignore[no-untyped-def]
    for preset, faction, more in (("dreadnought-duel", "klingon", True), ("pirate-hunt", "orion", False)):
        s = _session(content, preset)
        w = s.world
        me = w.ships[s.player_id]  # type: ignore[index]
        mine = [x for x in w.ships.values() if x.side != me.side and x.faction == faction and x.tubes]
        k, friend = mine[0], mine[1]
        friend.x, friend.y = me.x + 1500.0, me.y         # her friend under the Enterprise's guns
        k.x, k.y = me.x + 9000.0, me.y
        w.step()
        obs = w.observe(k.side)
        c = obs.contact(me.id)
        assert c is not None
        cap = _captain(s, k)
        aid = cap.personality.doctrine.aid
        whole = cap._aid_weight(obs, k, c, aid)
        friend.structure = friend.structure_max * 0.3
        hurt = cap._aid_weight(obs, k, c, aid)
        assert whole == 1.0 and ((hurt > 1.5) if more else (hurt < 0.8)), (faction, hurt)
