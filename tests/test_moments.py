"""Excitement within the calm rules [E]: a decisive moment slows the battle for a breath, a crippled captain
speaks up once, and what you wrecked stays marked on her hull."""

from __future__ import annotations

from begin.crew.hails import Comms, load_lines
from begin.sim.events import CaptainMood
from begin.sim.ship import Kind
from begin.session.moments import DIP, EASE, HOLD, LOW, Moments


def test_a_moment_dips_holds_and_eases_back() -> None:
    m = Moments()
    m.watch({1: "alive", 2: "alive"}, 0.0)
    assert m.factor() == 1.0
    m.watch({1: "gone", 2: "alive"}, 0.0)
    assert m.last == "gone" and m.factor() == 1.0          # the dip starts from full speed
    m.watch({1: "gone", 2: "alive"}, DIP)
    assert abs(m.factor() - LOW) < 1e-9
    m.watch({1: "gone", 2: "alive"}, HOLD * 0.9)
    assert abs(m.factor() - LOW) < 1e-9
    m.watch({1: "gone", 2: "alive"}, HOLD * 0.1 + EASE * 0.5)
    assert LOW < m.factor() < 1.0
    m.watch({1: "gone", 2: "alive"}, EASE)
    assert m.factor() == 1.0


def test_only_an_end_is_a_moment() -> None:
    m = Moments()
    m.watch({1: "alive"}, 0.0)
    m.watch({1: "left"}, 0.0)                     # she escaped: no moment
    assert m.factor() == 1.0 and m.age < 0
    m.watch({2: "gone"}, 0.0)                     # never seen alive: nothing to mark
    assert m.age < 0
    m.watch({3: "alive"}, 0.0)
    m.watch({3: "surrendered"}, 0.0)
    m.watch({3: "surrendered"}, DIP)
    assert m.last == "surrendered" and m.factor() < 1.0


def test_moments_can_be_turned_off() -> None:
    m = Moments(enabled=False)
    m.watch({1: "alive"}, 0.0)
    m.watch({1: "captured"}, 0.0)
    m.watch({1: "captured"}, DIP)
    assert m.factor() == 1.0


def test_the_battle_slows_when_an_enemy_ship_is_destroyed(content) -> None:  # type: ignore[no-untyped-def]
    from tests.test_target_systems import _scene

    sc, _, enemy = _scene(content)
    sc.speed = 1.0
    sc.paused = False
    sc.update(1 / 30)
    assert sc.effective_speed() == 1.0
    sc.session.world.destroy_ship(enemy, "test", None)
    for _ in range(int((DIP + 0.1) * 30)):
        sc.update(1 / 30)
    assert sc.effective_speed() < 0.5 and sc.moments.last == "gone"
    for _ in range(int((HOLD + EASE + 0.2) * 30)):
        sc.update(1 / 30)
    assert sc.effective_speed() == 1.0


def _cripple(kl) -> None:  # type: ignore[no-untyped-def]
    for s in kl.subsystems():
        if s.kind in (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER, Kind.DRIVE):
            s.damage = 100


def test_a_captain_finding_her_ship_dead_in_the_water_says_so_once(content) -> None:  # type: ignore[no-untyped-def]
    from begin.battle import BattleSetup, FleetSpec, ShipSpec, build_battle

    setup = BattleSetup([FleetSpec(side=0, player=True, center=(0.0, 0.0), ships=[ShipSpec("federation.dn")]),
                         FleetSpec(side=1, center=(0.0, 1800.0), ships=[ShipSpec("klingon.bc")])], seed=6)
    b = build_battle(content, setup)
    w = b.world
    me = w.ships[b.player_ship_id]
    kl = next(s for s in w.ships.values() if s.side == 1)
    w.run(0.5)
    w.take_events()
    _cripple(kl)
    said = []
    for _ in range(3 * w.rules.ticks_per_cycle):
        w.step()
        said += [e for e in w.take_events() if isinstance(e, CaptainMood) and e.mood == "helpless"]
    assert len(said) == 1 and said[0].ship_id == kl.id
    comms = Comms(w, 0, None, lines=load_lines())
    out = comms.react(said, me)
    assert out and out[0].tone == "enemy" and "{" not in out[0].text
    assert out[0].text in load_lines()["klingon"]["helpless"] or me.name in out[0].text
    assert comms.channels[kl.id].mood not in ("", "unknown", "helpless")


def test_what_we_wrecked_stays_marked_on_her_hull(content) -> None:  # type: ignore[no-untyped-def]
    from tests.test_target_systems import _scene

    sc, surf, enemy = _scene(content)
    w = sc.session.world
    me = sc.player
    for s in enemy.subsystems():
        if s.kind == Kind.DRIVE:
            s.damage = 100
    from tests.test_dead_in_water import _scan_until_seen

    _scan_until_seen(w, me, enemy)
    sc.paused = False
    for _ in range(6):
        sc.update(1 / 30)           # the scene's own picture catches up with the scan
    sc.paused = True
    sc.cam.follow = None
    sc.cam.cx, sc.cam.cy = enemy.x, enemy.y
    sc.cam.zoom = 0.45
    calls: list[str] = []
    real = sc.view._wrecks

    def spy(*a, **k):  # type: ignore[no-untyped-def]
        calls.append("w")
        return real(*a, **k)

    sc.view._wrecks = spy
    sc.draw(surf)
    pic = sc.view._pictures.get(enemy.id)
    assert calls and pic is not None
    assert any(s.damage is not None and s.damage >= 50 for s in pic.systems if s.kind == Kind.DRIVE)


def test_the_session_slows_for_a_moment_when_it_keeps_the_clock() -> None:
    from begin.remote.server import open_battle

    calm, moved = open_battle({"quick": 3}), open_battle({"quick": 3, "moments": True})
    for s in (calm, moved):
        s.paused = False
        s.update(1.0)
    assert not calm.moments.enabled and moved.moments.enabled
    moved.moments.age = DIP                         # the bottom of a moment: a breath at LOW speed
    before = moved.obs.tick
    ran = moved.update(1.0)
    assert ran == moved.obs.tick - before and ran <= round(10 * LOW) + 1 and calm.update(1.0) == 10


def test_a_ship_finished_is_a_moment_for_every_screen() -> None:
    from begin.remote.server import open_battle
    from begin.session.moments import fates

    s = open_battle({"preset": "dreadnought-duel", "moments": True})
    s.paused = False
    s.update(2.0)
    seen = {c.id for c in s.obs.hostile_contacts() if c.visible}
    assert seen and set(fates(s.obs, set()).values()) == {"alive"}
    victim = s.world.ships[min(seen)]
    from begin.sim.ship import ShipStatus

    victim.status = ShipStatus.DESTROYED            # blown apart, which everyone can tell
    for _ in range(3):
        s.update(0.2)
    assert s.moments.last == "gone" and s.moments.factor() < 1.0
