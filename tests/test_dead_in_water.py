"""A beaten ship [E]: once she can no longer run, Worf asks what becomes of her, and the captain picks.

Demand her surrender, board her (the capture objective), finish her (the destroy objective) or leave her; keys 1
to 4, Y for the first, N belays all four. A helpless captain is more afraid, a capture thins her crew one counted
volley at a time so there is someone left to take, and a boarding party is seen going across.
"""

from __future__ import annotations

import pygame

from begin.crew.characters import load_officers
from begin.crew.proposals import Proposal, Proposer, candidates, choices_for, still_open
from begin.sim.events import Beamed
from begin.sim.ship import Kind
from begin.sim.systems.disposition import helpless, reading
from begin.sim.systems.sensors import perform_scan
from begin.sim.world import World


def _officers():  # type: ignore[no-untyped-def]
    crew = load_officers()
    return {crew[i].station: crew[i] for i in ("worf", "spock", "geordi", "seven")}


def _beaten(content, others: bool = False):  # type: ignore[no-untyped-def]
    w = World(content, seed=5)
    fed = w.add_ship("federation.dn", 0, 0, 0, name="Enterprise")
    kl = w.add_ship("klingon.bc", 1, 1200, 1600, name="Freen")
    if others:
        w.add_ship("klingon.bc", 1, 9000, -9000, name="Votek")
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER, Kind.DRIVE):
            s.damage = 100
    _scan_until_seen(w, fed, kl)
    return w, fed, kl


def _scan_until_seen(w, fed, kl) -> None:  # type: ignore[no-untyped-def]
    """A scan can miss a system or two; scan again until our picture of her is whole."""
    from begin.sim.condition import picture

    for _ in range(12):
        perform_scan(w, fed, kl)
        w.step()
        obs = w.observe(fed.side)
        pic = picture(obs, obs.contact(kl.id))
        if pic is not None and all(g.known == g.total for g in pic.groups):
            return


def _offer(w, fed) -> Proposal | None:  # type: ignore[no-untyped-def]
    return next((p for p in candidates(w.observe(fed.side), fed, _officers()) if p.choices), None)


def test_worf_offers_four_fates_for_a_ship_dead_in_the_water(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content, others=True)
    p = _offer(w, fed)
    assert p is not None and p.station == "tactical" and "Freen" in p.text
    assert [c.line for c in p.choices] == ["hail Freen surrender", "capture Freen", "destroy Freen", "target Votek"]
    assert p.choices[1].label == f"board her ({fed.boarding_party()})"
    assert p.line == p.choices[0].line and p.pick(0) == p.choices[0].line and p.pick(3) == "target Votek"
    assert p.pick(4) is None
    assert p.life > Proposal("o", "n", "tactical", "t", "l").life           # the captain's moment waits longer


def test_with_no_one_else_to_fight_leaving_her_holds_fire(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content)
    p = _offer(w, fed)
    assert p is not None and p.choices[-1].line == "hold fire"
    assert [c.line for c in choices_for(w.observe(0), fed, w.observe(0).contact(kl.id), [])][-1] == "hold fire"


def test_no_offer_while_she_can_still_run(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content)
    for d in kl.drives:
        d.damage = 0
    _scan_until_seen(w, fed, kl)
    assert _offer(w, fed) is None


def test_the_offer_comes_once_she_cannot_run_even_with_guns_left(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content)
    for b in kl.banks:
        b.damage = 0                    # she can still shoot, but she can't get away
    _scan_until_seen(w, fed, kl)
    assert _offer(w, fed) is not None


def test_no_offer_once_she_is_given_to_an_officer_to_take(content) -> None:  # type: ignore[no-untyped-def]
    from begin.sim.commands import SetObjective

    w, fed, kl = _beaten(content)
    assert w.execute(SetObjective(ship_id=fed.id, goal="capture", group="crew", targets=(kl.id,))) is None
    w.step()
    assert _offer(w, fed) is None


def test_one_belay_quiets_every_choice_about_her(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content)
    pr = Proposer()
    first = pr.next(w.observe(0), fed, _officers(), 0.0, "often", False)
    assert first is not None and first.choices
    pr.belay(first, 0.0)
    again = pr.next(w.observe(0), fed, _officers(), 200.0 - 150.0, "often", False)
    assert again is None or not again.choices


def test_the_choice_is_withdrawn_when_she_surrenders(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content)
    p = _offer(w, fed)
    assert p is not None and still_open(w.observe(0), p)
    w.surrender(kl)
    w.step()
    assert not still_open(w.observe(0), p)


def test_a_helpless_captain_is_more_afraid(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _beaten(content)
    assert helpless(kl)
    afraid = reading(w, fed, kl).fear
    kl.drives[0].damage = 0
    assert not helpless(kl)
    assert reading(w, fed, kl).fear < afraid - 0.15


def test_capture_counts_her_crew_before_each_volley_and_takes_her_alive(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.objectives import Planner, plan_capture
    from begin.sim.commands import FirePhasers, SetObjective

    w, fed, kl = _beaten(content)
    kl.shields[2].damage = 100
    kl.shields[2].up = False
    kl.shields[2].effective = 0.0
    assert w.execute(SetObjective(ship_id=fed.id, goal="capture", group="crew", targets=(kl.id,))) is None
    p = Planner("worf", "Lt. Worf")
    volleys_on: list[int] = []
    for _ in range(int(90 * w.rules.ticks_per_cycle)):
        obs = w.observe(0)
        c = obs.contact(kl.id)
        for cmd in plan_capture(p, obs, fed, fed.objectives[0], None):
            if isinstance(cmd, FirePhasers) and w.execute(cmd) is None:
                volleys_on.append(c.scan.tick if c is not None and c.scan is not None else -1)
            else:
                w.execute(cmd)
        w.step()
        if kl.side == fed.side or not kl.alive:
            break
    assert kl.side == fed.side                                   # taken, not left adrift with no one aboard
    assert len(volleys_on) == len(set(volleys_on))               # never two volleys on one count of her crew


def test_a_boarding_party_is_seen_going_across(content) -> None:  # type: ignore[no-untyped-def]
    from begin.ui.effects import Effects

    w, fed, kl = _beaten(content)
    w.take_events()
    w.transport(fed, kl, 40)
    evs = [e for e in w.take_events() if isinstance(e, Beamed)]
    assert kl.boarders == 40 and len(evs) == 1 and (evs[0].ship_id, evs[0].target, evs[0].count) == (fed.id, kl.id, 40)
    bodies = {fed.id: (0.0, 0.0, 300.0), kl.id: (1200.0, 1600.0, 260.0)}
    fx = Effects()
    fx.ingest(evs, 0, {kl.id}, {fed.id}, body_of=bodies.get)
    leave = [sh for sh in fx.shimmers if not sh.appearing]
    arrive = [sh for sh in fx.shimmers if sh.appearing]
    # the transporter's shimmer at both ends, on the ships themselves, and a line of glints between
    assert [sh.ship_id for sh in leave] == [fed.id] and [sh.ship_id for sh in arrive] == [kl.id]
    assert arrive[0].envelope() == 0.0                 # she materialises a moment after we dematerialise
    assert len(fx.sparks) >= 8


def test_the_choice_card_takes_keys_one_to_four(content) -> None:  # type: ignore[no-untyped-def]
    from tests.test_target_systems import _scene

    sc, _, _ = _scene(content)
    sc.paused = False
    w = sc.session.world
    me = sc.player
    kl = next(s for s in w.ships.values() if s.side != me.side)
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER, Kind.DRIVE):
            s.damage = 100
    _scan_until_seen(w, me, kl)
    sc.run_console(f"target {kl.name}")
    sc.session.proposal = None          # whatever was being proposed before she was beaten
    sc.session.proposer = Proposer()
    for _ in range(240):
        sc.update(1 / 60)
        if isinstance(sc.session.proposal, Proposal) and sc.session.proposal.choices:
            break
    p = sc.session.proposal
    assert isinstance(p, Proposal) and p.choices
    surf = pygame.display.get_surface()
    sc.draw(surf)
    assert any(h.tooltip.startswith("board her") for h in sc.ui.hotspots)     # each choice is a button too
    sc.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2, mod=0, unicode="2"))
    assert sc.session.proposal is None
    assert any(o.goal == "capture" and kl.id in o.targets for o in me.objectives)

