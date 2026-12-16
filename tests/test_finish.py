"""Stand off, weaken her, then close and finish [E] (Reuben, 2026-12-16).

A ship is weakened, and worth closing on with phasers and boarders, once her weapons are out, her hull is nearly
gone, or she is opened up (a shield down or her hull under half) and can no longer fight or run as she did. Until
then Starfleet stands off; a Starfleet ship with an empty magazine keeps out of an armed ship's reach rather than
charge her alone; and no more than two ships go in to finish one enemy while the rest cover.
"""

from __future__ import annotations

from begin.ai.captain import AI_FINISHERS, AICaptain
from begin.crew.objectives import weakened
from begin.sim.ship import Kind
from begin.sim.systems.sensors import perform_scan
from begin.sim.world import World


def _pair(content):  # type: ignore[no-untyped-def]
    w = World(content, seed=5)
    fed = w.add_ship("federation.hc", 0, 0, 0, name="Yorktown")
    kl = w.add_ship("klingon.bc", 1, 1200, 1600, name="Freen")
    return w, fed, kl


def _scan(w, fed, kl):  # type: ignore[no-untyped-def]
    for _ in range(12):
        perform_scan(w, fed, kl)
        w.step()
    return w.observe(fed.side)


def test_a_fresh_ship_is_not_weakened_and_lame_engines_alone_do_not_open_her(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    obs = _scan(w, fed, kl)
    assert not weakened(obs.contact(kl.id), obs)
    for s in kl.subsystems():
        if s.kind == Kind.DRIVE:
            s.damage = 100
    obs = _scan(w, fed, kl)
    assert not weakened(obs.contact(kl.id), obs)        # shields all up: stand off and keep working on her


def test_a_shield_down_and_her_engines_out_is_the_moment_to_close(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    for s in kl.subsystems():
        if s.kind == Kind.DRIVE:
            s.damage = 100
    kl.shields[0].damage = 100
    obs = _scan(w, fed, kl)
    assert weakened(obs.contact(kl.id), obs)


def test_her_weapons_out_or_her_hull_nearly_gone_is_weakened_whatever_else_works(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _pair(content)
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            s.damage = 100
    obs = _scan(w, fed, kl)
    assert weakened(obs.contact(kl.id), obs)
    w, fed, kl = _pair(content)
    kl.structure = kl.structure_max * 0.2
    obs = _scan(w, fed, kl)
    assert weakened(obs.contact(kl.id), obs)




def test_a_dry_starfleet_ship_holds_off_an_armed_enemy_and_goes_in_on_a_weakened_one(content) -> None:  # type: ignore[no-untyped-def]
    from begin.battle import build_battle
    from begin.presets import load_presets
    import dataclasses

    b = build_battle(content, dataclasses.replace(next(p for p in load_presets() if p.id == "fleet-action").setup(), seed=1))
    w = b.world
    ally = next(c for c in w.controllers if isinstance(c, AICaptain) and w.ships[c.ship_id].side == 0
                and w.ships[c.ship_id].cls.id == "federation.hc")
    ship = w.ships[ally.ship_id]
    foe = next(x for x in w.ships.values() if x.side != ship.side)
    foe.x, foe.y = ship.x, ship.y + foe.cls.banks_range * 1.2
    ship.torps_remaining = 0
    for t in ship.tubes:
        t.loaded = None
    obs = _scan(w, ship, foe)
    c = obs.contact(foe.id)
    ph, tp = ally._dominance(ship, c, ally.personality)
    ph2, knife = ally._weigh_range(obs, ship, c, ally.personality, ph, tp)
    assert ally.holding_off and ph2 == 0.0 and not knife            # armed and whole: keep out of her reach
    for s in foe.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            s.damage = 100
    obs = _scan(w, ship, foe)
    c = obs.contact(foe.id)
    ph2, knife = ally._weigh_range(obs, ship, c, ally.personality, ph, tp)
    assert not ally.holding_off and ph2 >= 1.0                      # disarmed: in to finish her


def test_no_more_than_two_ships_go_in_to_finish_one_enemy(content) -> None:  # type: ignore[no-untyped-def]
    from begin.battle import build_battle
    from begin.presets import load_presets
    import dataclasses

    b = build_battle(content, dataclasses.replace(next(p for p in load_presets() if p.id == "fleet-action").setup(), seed=1))
    w = b.world
    allies = [c for c in w.controllers if isinstance(c, AICaptain) and w.ships[c.ship_id].side == 0]
    foe = next(x for x in w.ships.values() if x.side != 0)
    for s in foe.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            s.damage = 100
    for i, a in enumerate(allies[:AI_FINISHERS]):
        sh = w.ships[a.ship_id]
        sh.x, sh.y, sh.target = foe.x + 500 + 100 * i, foe.y, foe.id
    third = allies[AI_FINISHERS]
    ship = w.ships[third.ship_id]
    obs = _scan(w, ship, foe)
    for a in allies[:AI_FINISHERS]:
        w.ships[a.ship_id].target = foe.id
    c = obs.contact(foe.id)
    assert third._finishers(obs, ship, c) >= AI_FINISHERS
    ph, tp = third._dominance(ship, c, third.personality)
    ph2, knife = third._weigh_range(obs, ship, c, third.personality, ph, tp)
    assert not knife                                                # two are on her: this one keeps its range
