"""Fixes from the 640-battle pressure test of hobbling, boarding and close fights [E].

Disabling her engines ends only when she really can't run (a hurt drive still drives her), a captured ship stops
being an enemy, a capture sizes each volley from what the last one took so her crew isn't wiped out, a ship with no
shields can be boarded, and a close fight's end is seen before the map or the assessment moves on.
"""

from __future__ import annotations

from begin.crew.objectives import Planner, _thinning_banks, disabled, plan_capture
from begin.sim.commands import SetObjective, Transport
from begin.sim.condition import picture
from begin.sim.ship import Kind
from begin.sim.systems.sensors import perform_scan
from begin.sim.world import World


def _scanned(content, cls: str = "klingon.bc"):  # type: ignore[no-untyped-def]
    w = World(content, seed=5)
    fed = w.add_ship("federation.dn", 0, 0, 0, name="Enterprise")
    kl = w.add_ship(cls, 1, 1200, 1600, name="Freen")
    return w, fed, kl


def _scan(w, fed, kl):  # type: ignore[no-untyped-def]
    for _ in range(12):
        perform_scan(w, fed, kl)
        w.step()
        obs = w.observe(fed.side)
        pic = picture(obs, obs.contact(kl.id))
        if pic is not None and all(s.known for s in pic.systems if s.kind == Kind.DRIVE):
            return obs
    return w.observe(fed.side)


def test_a_hurt_drive_still_drives_her_so_disabling_her_engines_goes_on(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _scanned(content)
    drives = [s for s in kl.subsystems() if s.kind == Kind.DRIVE]
    for s in drives:
        s.damage = 40                     # every drive scratched: the old rule called that 'out'
    obs = _scan(w, fed, kl)
    assert not disabled(obs.contact(kl.id), "propulsion", obs)
    for s in drives:
        s.damage = 100
    obs = _scan(w, fed, kl)
    assert disabled(obs.contact(kl.id), "propulsion", obs)


def test_a_drive_we_have_not_seen_counts_as_whole(content) -> None:  # type: ignore[no-untyped-def]
    import dataclasses

    w, fed, kl = _scanned(content)
    for s in kl.subsystems():
        if s.kind == Kind.DRIVE:
            s.damage = 100
    obs = _scan(w, fed, kl)
    pic = picture(obs, obs.contact(kl.id))
    assert pic is not None and pic.engines_out
    drives = [s for s in pic.systems if s.kind == Kind.DRIVE]
    assert len(drives) >= 2
    # one of her drives unseen: the wrecks we did see are not enough to say she cannot run
    hidden = drives[0].sid
    systems = tuple(dataclasses.replace(s, damage=None) if s.sid == hidden else s for s in pic.systems)
    assert not dataclasses.replace(pic, systems=systems).engines_out


def test_a_captured_ship_leaves_the_enemy_list_and_our_aim(content) -> None:  # type: ignore[no-untyped-def]
    w, fed, kl = _scanned(content)
    _scan(w, fed, kl)
    fed.target = kl.id
    for b in fed.banks:
        b.lock = kl.id
    w._capture(kl, fed.side)
    w.step()
    obs = w.observe(fed.side)
    assert obs.contact(kl.id) is None                      # one of our own now, not a contact as well
    assert all(c.id != kl.id for c in obs.hostile_contacts())
    assert fed.target is None and all(b.lock is None for b in fed.banks)


def test_thinning_leaves_someone_to_take() -> None:
    assert _thinning_banks(285, 0.0) == 99                 # nothing counted yet: the first volley teaches us
    assert _thinning_banks(101, 46.0) == 1                 # one bank, not two: two would leave no one
    assert _thinning_banks(60, 46.0) == 0                  # no volley is safe: board as she is
    assert _thinning_banks(400, 30.0) >= 6


def test_a_ship_with_no_shields_is_boarded_without_waiting_for_a_gap(content) -> None:  # type: ignore[no-untyped-def]
    w = World(content, seed=5)
    fed = w.add_ship("federation.dn", 0, 0, 0, name="Enterprise")
    ar = w.add_ship("orion.ar", 1, 600, 600, name="Nugget")
    assert ar.cls.shields == 0
    for _ in range(12):
        perform_scan(w, fed, ar)
        w.step()
    assert w.execute(SetObjective(ship_id=fed.id, goal="capture", group="crew", targets=(ar.id,))) is None
    p = Planner("worf", "Lt. Worf")
    sent = False
    for _ in range(int(30 * w.rules.ticks_per_cycle)):
        for cmd in plan_capture(p, w.observe(0), fed, fed.objectives[0], None):
            sent = sent or isinstance(cmd, Transport)
            w.execute(cmd)
        w.step()
        if ar.side == fed.side or not ar.alive:
            break
    assert sent and ar.side == fed.side


def test_the_map_holds_close_for_a_moment_when_she_dies() -> None:
    from begin.ui.closeup import LINGER, CloseUp

    cu = CloseUp()
    z = 0.05
    for _ in range(120):
        z = cu.step(z, 1 / 30, 500, 300, (0.0, 0.0), [(600.0, 0.0)])
    close = z
    for _ in range(int(LINGER * 30) - 3):                  # she is gone: the view stays on the moment
        z = cu.step(z, 1 / 30, 500, 300, (0.0, 0.0), [])
    assert z == close
    for _ in range(300):
        z = cu.step(z, 1 / 30, 500, 300, (0.0, 0.0), [])
    assert z < close and not cu.active


def test_the_assessment_waits_for_the_last_blast(content) -> None:  # type: ignore[no-untyped-def]
    from begin.ui.battle_scene import END_PAUSE
    from tests.test_target_systems import _scene

    sc, _, enemy = _scene(content)
    sc.paused = False
    for s in list(sc.session.world.ships.values()):       # the last of them goes: the battle is won
        if s.side != sc.player.side and s is not enemy:
            sc.session.world.destroy_ship(s, "test", None)
    sc.session.world.destroy_ship(enemy, "test", None)
    for _ in range(30 * 30):
        sc.update(1 / 30)
        if sc.session.world.outcome.over:
            break
    sc.update(1 / 30)
    assert sc.session.world.outcome.over and sc.overlay is None   # the blast plays first
    for _ in range(int(END_PAUSE * 30) + 5):
        sc.update(1 / 30)
    assert sc.overlay == "debrief"


def test_a_close_fight_is_framed_above_an_officers_card(content) -> None:  # type: ignore[no-untyped-def]
    from begin.crew.proposals import Choice, Proposal
    from tests.test_target_systems import _scene

    sc, _, enemy = _scene(content)
    sc.paused = False
    for _ in range(90):
        sc.printout, sc.session.proposal = None, None      # nothing low on the map
        sc.update(1 / 30)
    assert sc.closeup.active and abs(sc.cam.lift) < 5.0
    sc.session.proposal = Proposal("worf", "Worf", "tactical", "Your orders for her, Captain?", "",
                                   choices=(Choice("finish her", f"destroy #{enemy.id}"),), about=enemy.id)
    sc.session.proposal.bonus = 1e9
    for _ in range(60):
        sc.update(1 / 30)
    assert sc.cam.lift > 20.0               # our ship sits higher, clear of the card


def test_the_transporter_shimmer_gathers_glows_and_fades() -> None:
    import pygame

    from begin.ui.camera import Camera
    from begin.ui.effects import SHIMMER, Effects, Shimmer

    sh = Shimmer(0.0, 0.0, 300.0, True, *SHIMMER["federation"], life=1.9)
    levels = []
    for _ in range(20):
        levels.append(sh.envelope())
        sh.age += 0.1
    assert levels[0] == 0.0 and max(levels) == 1.0 and levels[-1] < 0.2      # gathers, glows, fades
    fx = Effects()
    fx.shimmers.append(Shimmer(0.0, 0.0, 300.0, True, *SHIMMER["klingon"], life=1.9, ship_id=4))
    fx.shimmers[0].age = 0.9
    fx.follow(lambda sid: (500.0, 0.0) if sid == 4 else None)
    assert fx.shimmers[0].x == 500.0                                         # it moves with her
    surf = pygame.Surface((400, 300))
    cam = Camera(pygame.Rect(0, 0, 400, 300), cx=500.0, cy=0.0, zoom=0.2)
    fx.clock = 0.37
    fx.draw(surf, cam, pygame.Surface((400, 300), pygame.SRCALPHA))
    lit = sum(1 for x in range(150, 250) for y in range(110, 190) if max(surf.get_at((x, y))[:3]) > 40)
    assert lit > 30                                                          # light where she stands
    for _ in range(40):
        fx.update(0.05)
    assert not fx.shimmers                                                   # and gone when done
