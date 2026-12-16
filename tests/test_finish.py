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


def test_the_enterprise_goes_in_on_a_weakened_ship_only_when_no_whole_ship_is_beside_her(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.objectives import clear_to_finish

    w, fed, kl = _pair(content)
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            s.damage = 100
    mate = w.add_ship("klingon.bc", 1, kl.x + 1500, kl.y, name="Gorkon")
    obs = _scan(w, fed, kl)
    c = obs.contact(kl.id)
    assert weakened(c, obs) and not clear_to_finish(c, obs)            # a whole cruiser 1,500 off her
    mate.x, mate.y = kl.x + 40000, kl.y
    w.step()
    obs = w.observe(fed.side)
    assert clear_to_finish(obs.contact(kl.id), obs)


def test_worf_asks_to_board_a_weakened_ship_even_while_spock_has_the_conn(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.proposals import candidates
    from tests.test_standoff import _session

    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    foe = next(x for x in w.ships.values() if x.side != me.side)
    foe.x, foe.y = me.x + 6000, me.y
    for sub in foe.subsystems():
        if sub.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            sub.damage = 100
    obs = _scan(w, me, foe)
    me.conn = "spock"                                                  # an officer has the conn: no other proposals
    asks = [p for p in candidates(obs, me, s.officers()) if p.station == "tactical"]
    assert any(p.line.startswith("capture ") or p.choices for p in asks)


def test_boarding_a_weakened_ship_always_gets_a_place_when_you_take_stock(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.counsel import Plan
    from begin.crew.stock import TACTICS, take_stock
    from tests.test_standoff import _session

    s = _session(content, seconds=5.0)
    sit = s.situation()
    assert sit is not None
    plans = [Plan("tactical", "worf", "Worf", "The sword", f"Plan {i}", "", (), (f"k{i}",)) for i in range(5)]
    plans.append(Plan("tactical", "worf", "Worf", "The sword", "Board her", "", (), ("prize",)))
    st = take_stock(sit, 0.0, 0.0, plans)
    assert len(st.tactics) == TACTICS and st.tactics[-1].title == "Board her"


def test_boarding_is_offered_only_with_crew_to_spare_and_no_whole_ship_near_her(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.objectives import BOARD_CREW_FLOOR, safe_to_board

    w, fed, kl = _pair(content)
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER):
            s.damage = 100
    obs = _scan(w, fed, kl)
    assert safe_to_board(obs, fed, obs.contact(kl.id))
    fed.crew = int(fed.cls.crew * BOARD_CREW_FLOOR) - 1
    assert not safe_to_board(obs, fed, obs.contact(kl.id))             # too few of us left to send parties
    fed.crew = fed.cls.crew
    w.add_ship("klingon.bc", 1, kl.x + 1500, kl.y, name="Gorkon")
    obs = _scan(w, fed, kl)
    assert not safe_to_board(obs, fed, obs.contact(kl.id))             # a whole cruiser beside her


def test_taking_stock_hides_a_proposal_and_its_keys_until_it_closes(content) -> None:  # type: ignore[no-untyped-def]
    import pygame

    from begin.crew.proposals import Proposal
    from tests.test_orders_pressure import _hunt

    sc = _hunt(content, seed=1)
    surf = pygame.display.get_surface()
    sc.proposal = Proposal("worf", "Worf", "tactical", "The Wraith is weakened, Captain. Board her?", "capture wraith")
    sc.stock_open = True
    assert sc._draw_proposal(surf) is None                       # the tactic cards hold the foot of the map
    sc.stock_open = False
    assert sc._draw_proposal(surf) is not None                   # and it is back once taking stock closes
