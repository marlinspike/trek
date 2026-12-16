"""Taking stock (Space): the fight read on the map, and the officers' tactics to choose from [E]."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pygame = pytest.importorskip("pygame")

from begin.battle import build_battle  # noqa: E402
from begin.crew.counsel import Plan, Step  # noqa: E402
from begin.crew.stock import CHECK_IN, DUEL_CHECK_IN, Mark, again, begin, check_in, finished, headline, note_for, plan_marks, take_stock, view  # noqa: E402,E501
from begin.presets import load_presets  # noqa: E402
from begin.session.battle import BattleSession  # noqa: E402


def _session(content, preset: str = "fleet-action", seconds: float = 30.0) -> BattleSession:  # type: ignore[no-untyped-def]
    b = build_battle(content, next(p for p in load_presets() if p.id == preset).setup())
    s = BattleSession(b, hidden={}, llm={}, career={}, chatter=False)
    s.paused = False
    s.run_console("delegate all")
    while b.world.time < seconds and not b.world.outcome.over:
        s.update(0.25, 1.0)
    return s


def test_the_read_counts_the_last_half_minute_and_names_what_each_enemy_does(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content)
    dealt, taken = s.momentum()
    assert dealt > 0 and taken >= 0                       # the fight is on: both sides have been hitting
    st = s.stock()
    assert st is not None and st.headline and st.tone in ("good", "caution", "alert", "dim")
    assert "last 30 s" in st.detail and " against " in st.detail
    assert 1 <= len(st.tactics) <= 3 and len(st.previews) == len(st.tactics)
    hostile = {c.id for c in s.obs.hostile_contacts()}
    assert st.notes and all(n.ship_id in hostile and n.words and n.level in ("high", "mid", "low") for n in st.notes)
    assert sum(n.level == "high" for n in st.notes if not n.words.startswith("lining up")) <= 2


def test_the_headline_follows_the_damage(content) -> None:  # type: ignore[no-untyped-def]
    sit = _session(content, seconds=10.0).situation()
    assert sit is not None
    from dataclasses import replace

    even = replace(sit, ours=100.0, theirs=100.0, hull=1.0)
    assert headline(even, 800.0, 100.0) == ("Winning", "good")
    assert headline(even, 500.0, 500.0) == ("Holding our own", "caution")
    assert headline(even, 100.0, 800.0) == ("Losing ground", "alert")
    assert headline(replace(even, ours=40.0), 500.0, 500.0)[0] == "Holding, outgunned"
    assert headline(replace(even, hull=0.2), 800.0, 100.0) == ("Badly hurt: get clear", "alert")


def test_a_tactic_is_previewed_from_the_lines_it_would_run(content) -> None:  # type: ignore[no-untyped-def]
    sit = _session(content, seconds=10.0).situation()
    assert sit is not None and sit.enemies and sit.allies
    foe, mate = sit.enemies[0], sit.allies[0]
    plan = Plan("tactical", "worf", "Worf", "The sword", "Hit her", "Because.",
                (Step(f"target {foe.handle}", ""), Step(f"tell {mate.name.lower()} attack {foe.handle}", ""),
                 Step(f"tell {mate.name.lower()} withdraw", ""), Step("evasive", "")))
    assert plan_marks(plan, sit) == (Mark(None, foe.id, "attack"), Mark(mate.id, foe.id, "attack"),
                                     Mark(mate.id, None, "away"))
    st = take_stock(sit, 0.0, 0.0, [plan])
    assert st.previews == (plan_marks(plan, sit),) and st.share is None


def test_an_order_that_names_nobody_goes_for_our_target(content) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    sit = _session(content, seconds=10.0).situation()
    assert sit is not None and sit.enemies
    plan = Plan("tactical", "worf", "Worf", "Strike", "Strike her", "Because.", (Step("fire all torpedoes", ""),))
    foe = sit.enemies[0]
    assert plan_marks(plan, replace(sit, target=foe.id)) == (Mark(None, foe.id, "attack"),)
    alone = replace(sit, target=None, enemies=(foe,))     # a duel: the one enemy there is
    assert plan_marks(plan, alone) == (Mark(None, foe.id, "attack"),)
    chase = Plan("tactical", "worf", "Worf", "Strike", "Strike her", "Because.", (Step(f"pursue {foe.handle}", ""),))
    assert plan_marks(chase, sit) == (Mark(None, foe.id, "attack"),)
    other = next(e for e in sit.enemies if e.id != foe.id)
    aimed = Plan("tactical", "worf", "Worf", "Cripple", "Cripple her", "Because.",
                 (Step(f"target {foe.handle} propulsion", ""), Step("fire all torpedoes", "")))
    assert plan_marks(aimed, replace(sit, target=other.id)) == (Mark(None, foe.id, "attack"),)   # not our old target


def test_a_ship_coming_on_fast_is_closing_not_standing_off(content) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    sit = _session(content, seconds=10.0).situation()
    assert sit is not None
    far = next(e for e in sit.enemies if e.range > e.her_phaser_range and e.visible)
    quiet = replace(far, tubes_loaded=0, hull=None)
    lone = replace(sit, enemies=(quiet,))
    assert note_for(lone, replace(quiet, closing=1200.0))[0].startswith("closing, now")  # type: ignore[index]
    assert note_for(lone, replace(quiet, closing=0.0))[0].startswith("standing off")  # type: ignore[index]


def _plan(handle: str) -> Plan:
    return Plan("tactical", "worf", "Worf", "Strike", "Strike her", "Because.", (Step(f"target {handle}", ""),))


def test_the_check_in_says_how_the_tactic_went_by_what_it_did_to_her(content) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    s0 = _session(content, seconds=10.0).situation()
    assert s0 is not None
    foe = replace(next(e for e in s0.enemies if e.visible), hull=1.0, shields=(100.0,) * 6)
    sit = replace(s0, enemies=(foe,), hull=1.0)
    plan = _plan(foe.handle)
    t = begin(plan, plan_marks(plan, sit), sit, 0.0, 0.0)
    assert t.targets == (foe.id,) and t.check_at == sit.time + DUEL_CHECK_IN     # one on one: a shorter stretch
    assert begin(plan, (), s0, 0.0, 0.0).check_at == s0.time + CHECK_IN
    later = replace(sit, time=sit.time + CHECK_IN)
    # our side hit hard, but not her: the tactic hasn't reached her yet
    c = check_in(t, later, 3000.0, 500.0, [plan])
    assert c.headline == "Slow going, Captain: we haven't reached her yet." and c.next is None
    assert "still" in c.lines[0] and " off." in c.lines[0]
    worn = replace(later, enemies=(replace(foe, shields=(60.0,) * 6),))       # all absorbed, but her shields wear
    assert check_in(t, worn, 3000.0, 500.0, [plan]).headline == "Slow going, Captain."
    hurt = replace(later, enemies=(replace(foe, hull=0.7),))
    assert check_in(t, hurt, 3000.0, 500.0, [plan]).headline == "It is working, Captain."
    downed = replace(later, enemies=(replace(foe, shields=(-1.0,) + (100.0,) * 5),))
    assert check_in(t, downed, 100.0, 100.0, [plan]).headline == "It is working, Captain."
    beaten = replace(later, hull=0.6, enemies=(replace(foe, hull=0.9),))
    assert check_in(t, beaten, 100.0, 2000.0, [plan]).tone == "alert"
    gone = replace(later, enemies=(replace(foe, surrendered=True),))
    other = Plan("science", "spock", "Spock", "Evade", "Evasive", "Because.", (Step("evasive", ""),))
    done = check_in(t, gone, 100.0, 100.0, [plan, other])
    assert done.tone == "good" and done.headline.startswith("Done") and done.next == other
    assert view(t, gone, 0.0, 0.0).fraction == 1.0 and finished(t, gone) and not finished(t, hurt)
    assert done.lines[0] == f"{foe.name}: surrendered."
    lost = check_in(t, replace(later, enemies=()), 100.0, 100.0, [plan])
    assert lost.lines[0] == f"{foe.name}: destroyed." and lost.headline.startswith("Done")
    # two ships: one hurt, the one it was mainly after untouched
    mate = replace(next(e for e in s0.enemies if e.id != foe.id), hull=1.0, shields=None)
    both = Plan("tactical", "worf", "Worf", "Both", "Both", "Because.",
                (Step(f"target {foe.handle}", ""), Step(f"target {mate.handle}", "")))
    pair = replace(sit, enemies=(foe, mate))
    t2 = begin(both, plan_marks(both, pair), pair, 0.0, 0.0)
    assert t2.targets == (foe.id, mate.id)
    split = replace(pair, time=pair.time + CHECK_IN, enemies=(foe, replace(mate, hull=0.5)))
    assert check_in(t2, split, 3000.0, 500.0, [both]).headline == "Partly working, Captain."
    # kept on: the next report measures only the next stretch
    k = again(t, hurt, 3000.0, 500.0)
    assert k.since == hurt.time and k.dealt0 == 3000.0 and k.their_hull0 == (0.7,) and k.plan == plan
    assert view(k, hurt, 3000.0, 500.0).span == DUEL_CHECK_IN
    # one of two gone: the next stretch is judged on the one left, not on the one already reported
    k2 = again(t2, replace(split, enemies=(replace(mate, hull=0.5),)), 0.0, 0.0)
    assert k2.targets == (mate.id,) and k2.names == (mate.name,)


@pytest.fixture()
def scene(content):  # type: ignore[no-untyped-def]
    pygame.init()
    from begin.ui import theme
    from begin.ui.battle_scene import BattleScene

    theme.font.cache_clear()
    theme._fallback.cache_clear()
    surf = pygame.display.set_mode((1600, 900))
    b = build_battle(content, next(p for p in load_presets() if p.id == "fleet-action").setup())
    sc = BattleScene(b, surf.get_size(), lambda: None)
    sc.overlay = None
    return sc, surf


def test_space_takes_stock_of_a_running_fight_and_a_tactic_runs_it(scene) -> None:  # type: ignore[no-untyped-def]
    sc, surf = scene

    def press(key: int) -> None:
        sc.handle(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))

    assert sc.paused                                      # every battle starts paused: Space runs it
    press(pygame.K_SPACE)
    assert not sc.paused and not sc.stock_open
    for _ in range(25 * 30):
        sc.overlay = None
        sc.update(1 / 30)
    view = (sc.cam.cx, sc.cam.cy, sc.cam.zoom, sc.cam.follow)
    press(pygame.K_SPACE)                                 # running: Space stops it and takes stock
    assert sc.stock_open and sc.paused
    for _ in range(30):
        sc.update(1 / 30)
    sc.draw(surf)
    assert sc.cam.zoom <= view[2]                         # the map never closes in to take stock
    assert all(sc.cam.visible(x.x, x.y, 0.0) for x in sc.obs.own_ships())    # and shows every ship of ours
    press(pygame.K_SPACE)                                 # and back, with nothing changed
    assert not sc.stock_open and not sc.paused
    assert (sc.cam.cx, sc.cam.cy, sc.cam.zoom, sc.cam.follow) == view
    press(pygame.K_SPACE)
    st = sc.stock()
    assert st is not None and st.tactics
    press(pygame.K_1)                                     # a tactic: it runs, and the fight goes on
    assert not sc.stock_open and not sc.paused
    assert any(f"{st.tactics[0].name}'s counsel" in ln.text for ln in sc.log)


def test_a_chosen_tactic_reports_at_its_time_at_quarter_speed_and_carries_on(scene, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import begin.ui.battle_scene as bs

    sc, surf = scene
    clock = [0.0]
    monkeypatch.setattr(bs.time, "monotonic", lambda: clock[0])

    def press(key: int) -> None:
        sc.handle(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))

    def run_until(done, limit: float) -> None:  # type: ignore[no-untyped-def]
        start = sc.obs.time
        while not done() and sc.obs.time - start < limit and not sc.obs.outcome.over:
            sc.overlay = None
            sc.update(1 / 30)
            clock[0] += 1 / 30

    press(pygame.K_SPACE)
    run_until(lambda: False, 10.0)
    press(pygame.K_SPACE)
    press(pygame.K_1)                                     # take stock, choose the first tactic
    tv = sc.crew.tactic_view()
    assert tv is not None and tv.left > 0
    sc.draw(surf)                                         # its strip is on the map
    run_until(lambda: sc.check is not None, CHECK_IN + 5)
    assert sc.check is not None and sc.effective_speed() == bs.CHECK_SPEED and "Captain" in sc.check.headline
    sc.draw(surf)
    press(pygame.K_2)                                     # keep at it: full speed, and a fresh stretch
    assert sc.check is None and sc.speed == 1.0 and sc.effective_speed() == 1.0
    t = sc.crew.tactic_view()
    assert t is not None and t.span == CHECK_IN
    run_until(lambda: sc.check is not None, CHECK_IN + 5)
    assert sc.check is not None
    clock[0] += bs.CHECK_LINGER + 0.1                     # unanswered, the report closes on its own
    sc.update(1 / 30)
    assert sc.check is None and sc.speed == 1.0


def test_the_check_in_leaves_the_captains_speed_alone_and_a_finished_tactic_ends(scene) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    import begin.ui.battle_scene as bs
    from begin.crew.stock import CheckIn

    sc, _ = scene
    sc.speed = 2.0
    sc.check = CheckIn("Worf", "Strike", "It is working, Captain.", "good", (), None)
    sc.check_slow = (sc.speed, bs.CHECK_SPEED)
    assert sc.effective_speed() == bs.CHECK_SPEED and sc.speed == 2.0      # slowed, but the setting is untouched
    sc.speed = 4.0                                                          # the captain picks a speed: it holds
    assert sc.effective_speed() == 4.0
    sc.answer_check("keep")
    assert sc.speed == 4.0 and sc.check_slow is None
    s = sc.session
    s.paused = False
    while s.world.time < 8.0:
        s.update(0.25, 1.0)
    sit = s.situation()
    assert sit is not None
    foe = sit.enemies[0]
    s.tactic_run = begin(_plan(foe.handle), (Mark(None, foe.id, "attack"),), sit, 0.0, 0.0)
    s.tactic_run = replace(s.tactic_run, targets=(-1,))                    # a ship no longer in the fight
    s.tactic_keep()
    assert s.tactic_run is None                                            # done: not reported over and over


def test_our_damage_totals_never_run_backwards_when_a_ship_is_lost(content) -> None:  # type: ignore[no-untyped-def]
    s = _session(content, seconds=20.0)
    before = s._totals()
    mate = next(x for x in s.world.ships_of(s.side) if x.id != s.player_id)
    mate.stats.damage_dealt += 500.0
    s.update(1.0, 1.0)
    s.world.ships.pop(mate.id)                                             # she is gone from the fight
    t = s.world.time
    while s.world.time < t + 2.0:
        s.update(0.25, 1.0)
    after = s._totals()
    assert after[0] >= before[0] + 500.0 and after[1] >= before[1]
