"""Hot blood: Klingon captains stung from beyond their reach, or taunted, go headlong, and our officers use it [E]."""

from __future__ import annotations

import dataclasses

from begin.ai.captain import AICaptain
from begin.battle import build_battle
from begin.crew import stock
from begin.crew.counsel import counsel
from begin.presets import load_presets
from begin.session.battle import BattleSession
from begin.sim.events import ShieldHit
from begin.sim.systems import disposition
from begin.sim.systems.disposition import HEADLONG_AT, answer, update_disposition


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


def _klingon(s: BattleSession):  # type: ignore[no-untyped-def]
    me = s.world.ships[s.player_id]  # type: ignore[index]
    return next(x for x in s.world.ships.values() if x.side != me.side and x.faction == "klingon")


def test_a_klingon_hit_from_beyond_her_reach_grows_angry_at_whoever_did_it(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    k = _klingon(s)
    _place(s, k.id, k.cls.banks_range * 3.0)
    before = k.mood.insult
    update_disposition(w, [ShieldHit(w.tick, k.id, 0, 10.0, 0.0, False, me.id)], 0.0)
    assert k.mood.insult > before and k.mood.nemesis == me.id
    _place(s, k.id, k.cls.banks_range * 0.5)                   # inside her reach: an even fight, no insult
    calm = k.mood.insult
    update_disposition(w, [ShieldHit(w.tick, k.id, 0, 10.0, 0.0, False, me.id)], 0.0)
    assert k.mood.insult == calm


def test_a_romulan_is_not_stung(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, "romulan-ambush")
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    r = next(x for x in w.ships.values() if x.side != me.side)
    assert disposition.rage(w, r) == 0.0
    _place(s, r.id, r.cls.banks_range * 3.0)
    update_disposition(w, [ShieldHit(w.tick, r.id, 0, 10.0, 0.0, False, me.id)], 0.0)
    assert r.mood.insult == 0.0


def test_a_taunt_sends_an_angry_klingon_headlong_and_she_flies_straight_in(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    w, me = s.world, s.world.ships[s.player_id]  # type: ignore[index]
    k = _klingon(s)
    _place(s, k.id, 15000.0)
    k.mood.insult = HEADLONG_AT - 0.2
    answer(w, me, k, "taunt")
    assert k.mood.headlong and k.mood.nemesis == me.id
    w.step()
    s.obs = w.observe(s.side)
    assert s.obs.demeanour(k.id) == "headlong"
    cap = next(c for c in w.controllers if isinstance(c, AICaptain) and c.ship_id == k.id)
    obs = w.observe(k.side)
    c = obs.contact(me.id)
    assert c is not None and cap._headlong(k, c)
    cmd = cap._charge_headlong(obs, k, c, 15000.0, 90.0)
    assert cmd is not None and abs(cmd.course - 90.0) < 1e-6           # type: ignore[attr-defined]
    assert cmd.warp >= cap.combat_speed(k, obs) - 1e-6                  # type: ignore[attr-defined]
    k.mood.insult = 0.05                                                # cooled off: herself again
    update_disposition(w, [], 0.0)
    w.tick += w.rules.ticks_per_cycle - (w.tick % w.rules.ticks_per_cycle)
    update_disposition(w, [], 0.0)
    assert not k.mood.headlong


def test_officers_offer_to_bait_a_klingon_and_then_to_meet_her_charge(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, seconds=8.0)
    sit = s.situation()
    assert sit is not None
    plans = counsel(sit, s.officers(), s.dry_run)
    bait = next(p for p in plans if p.title.startswith("Goad "))
    assert any(st.line.startswith("hail ") for st in bait.steps)
    e = min((x for x in sit.enemies if x.visible and x.hot_blooded > 0), key=lambda x: x.range)
    hot = dataclasses.replace(sit, enemies=tuple(dataclasses.replace(x, headlong=x.id == e.id) for x in sit.enemies))
    plans = counsel(hot, s.officers(), s.dry_run)
    assert any("not dodging" in p.title for p in plans)
    assert stock.note_for(hot, next(x for x in hot.enemies if x.id == e.id))[0].startswith("coming headlong")  # type: ignore[index]


def test_a_check_in_does_not_count_engines_that_were_out_before_it_began(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, seconds=4.0)
    sit = s.situation()
    assert sit is not None
    e = min((x for x in sit.enemies if x.visible), key=lambda x: x.range)
    out = dataclasses.replace(sit, enemies=tuple(dataclasses.replace(x, engines_out=x.id == e.id) for x in sit.enemies))
    plan = counsel(out, s.officers(), s.dry_run)[0]
    t = stock.Tactic(plan, out.time, out.time + 30.0, 0.0, 0.0, out.hull, (e.id,), ())
    t = stock._measured(t, out)
    _, reached, hurt = stock._went(t, 0, next(x for x in out.enemies if x.id == e.id))
    assert not reached and not hurt


def test_a_goads_check_in_is_judged_by_her_temper_not_by_the_range(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, seconds=8.0)
    sit = s.situation()
    assert sit is not None
    plans = counsel(sit, s.officers(), s.dry_run)
    goad = next(p for p in plans if p.title.startswith("Goad "))
    assert goad.keys[0] == "goad"
    e = min((x for x in sit.enemies if x.visible and x.hot_blooded > 0), key=lambda x: x.range)
    t = stock._measured(stock.Tactic(goad, sit.time, sit.time + 15.0, 0.0, 0.0, sit.hull, (e.id,), ()), sit)
    c = stock.check_in(t, sit, 0.0, 0.0, plans)
    assert c.headline.startswith("Not yet") and c.next is None              # keep at it: she is meant to come to us
    hot = dataclasses.replace(sit, enemies=tuple(dataclasses.replace(x, headlong=x.id == e.id) for x in sit.enemies))
    hot_plans = counsel(hot, s.officers(), s.dry_run)
    c = stock.check_in(t, hot, 0.0, 0.0, hot_plans)
    assert c.headline.startswith("It is working") and c.next is not None and "headlong" in c.next.keys
    # the full spread empties every tube: no point-defense bait after it, which would find none loaded
    spread = next(p for p in hot_plans if "headlong" in p.keys)
    assert not any(st.line.startswith("bait ") for st in spread.steps)


def test_a_taunted_klingon_answers_in_kind_and_in_a_rage(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.hails import Comms, classify, load_lines

    s = _session(content, seconds=2.0)
    me, kl = s.world.ships[s.player_id], _klingon(s)  # type: ignore[index]
    comms = Comms(s.world, me.side, None, lines=load_lines())
    words = "You fight like a coward, Captain. Come and face us, if you have the stomach for it."
    j = classify(words)
    for _ in range(12):
        ev = answer(s.world, me, kl, j.intent, j.persuasion)
        if ev.outcome == "defy":
            out = comms.answered(me, kl, ev, j)
            assert "urrender" not in out[0].text
            assert ev.mood == "enraged"
            return
    raise AssertionError("never defied")


def test_nobody_lost_means_no_line_about_avenging_them(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.hails import Comms, load_lines

    s = _session(content, seconds=1.0)
    kl = _klingon(s)
    kl.mood.seen_lost = []
    comms = Comms(s.world, s.side, None, lines=load_lines())
    for _ in range(20):
        line = comms.line(kl, "enraged", "Enterprise")
        assert "avenged" not in line and "pay in blood" not in line
