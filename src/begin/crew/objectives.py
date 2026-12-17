"""How an officer meets a standing objective, such as "disable their shields" [E].

`sim/objectives.py` records what the captain asked for; this module is the
officer's plan, run every time the crew thinks. It only issues ordinary
commands at OFFICER authority, so anything the captain orders still wins for
a while, then the officer carries on.

Disabling, Seven's way:

- keep a fresh scan of each ship, because that is how she knows it worked;
- target the chosen systems (she leaves the helm to the captain or the helm officer);
- fire aimed phasers whenever banks are charged and bear;
- fire torpedoes as one full salvo from just outside arming range, so the
  enemy's point defense has little time to react and too many rounds to
  stop, each round fused to burst on a ring around where the target will
  be, so a dodge in any direction still lands inside a blast;
- when two targets are close together, burst torpedoes between them so one
  salvo hits both;
- if a target cloaks, hunt it with the deflector pulse or tachyon detector.

Capturing (`plan_capture`) is disabling in three stages: open one of her
shields (aimed phasers and torpedoes, the torpedoes held back once her hull is
half gone so she isn't blown apart); with a gap open, phasers only, aimed at
her crew decks, while the helm keeps the gap toward us; and when few enough of
her crew are left, cease fire, close to transporter range, lower our facing
shield just long enough to beam boarding parties across, and raise it again.

To add a goal: write a planner `(Planner, obs, ship, objective) -> list[Command]`
and register it in `PLANNERS`.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..core.angles import bearing, norm360
from ..sim.commands import (
    Authority, Command, DeflectorPulse, EndObjective, FireAtPoint, FireBait, FirePhasers, FireSeeker, FireSpecialRound,
    FireTorpedoes, LaunchProbe, Pursue, Scan, SelectTarget, SetHelm, SetShields, SplitFire, StartProject, Sweep, Transport,
)
from ..sim.factory import SHIELD_FACINGS
from ..sim.objectives import Objective, baitable
from ..sim.probing import search_points
from ..sim.terrain import PROBE_LISTEN
from ..sim.observation import ContactView, Observation
from ..sim.condition import picture
from ..sim.ship import TARGETABLE_GROUPS, Ship
from ..sim.systems.ordnance import blast_radius
from ..sim.ship import bank_ready
from ..sim.systems.phasers import bank_bears_point
from ..sim.commands import in_mount_arc
from .split_fire import divide, hull_left, runs, torpedo_reach

if TYPE_CHECKING:
    from .officers import OfficerBrain

# share of a group's systems that must be off line: every weapon, for a ship to be harmless; most shield
# generators, since a ship with two of six shields left can only cover a third of its hull
DISABLED_SHARE: dict[str, float] = {"shields": 0.66}
SCAN_STALE = 8.0         # cycles before a target's scan is too old to judge by
DONE_SCAN_AGE = 4.0      # the scan that confirms success must be this fresh
# capturing [E]
BOARD_AT_CREW = 60        # board once her crew is down to this many (or our parties outnumber her 2 to 1)
CAPTURE_TORPEDO_HULL = 0.65  # torpedoes only while more than this share of her hull is left (as low as we've seen it)
DISABLE_STOP_HULL = 0.25    # [E] disabling: below this share of her hull, more fire would destroy her; stop
DISABLE_TORPEDO_HULL = 0.65  # and the same when disabling: below it (as low as we've seen it), aimed phasers only [E]:
                             # a Dreadnought's full salvo can take a third of a cruiser's hull at once
WEAKENED_HULL = 0.5       # [E] her hull under this (as low as we've seen it) opens her up like a fallen shield
BOARD_OFFER_RANGE = 8000.0  # [E] a weakened ship further off than this is not worth breaking the line for
BOARD_CREW_FLOOR = 0.6    # [E] share of our complement we keep aboard: no boarding offers, and no more parties, below it
FINISH_CLEAR = 2.0        # [E] × a healthy enemy's phaser reach: the Enterprise goes in only on a weakened ship this clear
FINISHED_HULL = 0.3       # [E] and under this she is weakened whatever still works: close and finish her
GAP_STANDOFF = 0.55       # × phaser range: where the helm holds us, off her open shield
THIN_GENTLY = 200         # capture: her crew at or under this, the volleys at her decks are two banks [E]
THIN_LEAVE = 35           # capture: the crew we mean to leave alive for the boarders to take [E]
THIN_MARGIN = 1.4         # capture: a bank may hit this much harder than last time (we close as we fire) [E]
BEAM_SPACING = 1.0        # cycles between boarding parties
# sweep and strike [E]
STRIKE_STANDOFF = 5000.0  # where the helm holds us off her trail: torpedo range, outside most disruptors' reach
STRIKE_PATIENCE = 45.0    # cycles with no trail and no sight of her before the strike is called off
STRIKE_SPACING = 2.0      # cycles between strike salvos while the window is open


def group_state(c: ContactView | None, group: str) -> tuple[int, int] | None:
    """(systems in the group, how many are knocked out) from our latest scan; None if never scanned."""
    if c is None or c.scan is None:
        return None
    kinds = {k.value for k in TARGETABLE_GROUPS[group]}
    hits = [dmg for sid, dmg in c.scan.subsystems.items() if sid.rstrip("0123456789") in kinds]
    if not hits:
        return (0, 0)
    return len(hits), sum(1 for d in hits if d > 0)   # a damaged system is off line until repaired


def disabled(c: ContactView | None, group: str, obs: Observation | None = None) -> bool:
    if group == "propulsion" and obs is not None and c is not None:
        # [E] her engines are out as the map and the captain's card judge it: a hurt drive still drives her
        pic = picture(obs, c)
        return pic is not None and pic.engines_out
    st = group_state(c, group)
    return st is not None and st[0] > 0 and st[1] >= math.ceil(st[0] * DISABLED_SHARE.get(group, 1.0) - 1e-9)


def weakened(c: ContactView | None, obs: Observation) -> bool:
    """[E] Ready for the finish (Reuben, 2026-12-16: stand off, weaken her at range, then close with phasers and
    board): every weapon out; or her hull nearly gone; or she is opened up (a shield down, or her hull under half)
    and can no longer fight or run as she did (her engines out, or most of her weapons)."""
    if c is None or c.cls is None:
        return False
    if disabled(c, "weapons", obs):
        return True
    hull = hull_seen(c)
    if hull is not None and hull < FINISHED_HULL:
        return True
    st = group_state(c, "weapons")
    most = st is not None and st[0] > 0 and st[1] * 2 >= st[0]
    opened = bool(open_shields(c, obs.rules.shield_gap)) or (hull is not None and hull < WEAKENED_HULL)
    return opened and (most or disabled(c, "propulsion", obs))


def torpedoes_spent(c: ContactView | None) -> bool:
    """[E] Her torpedoes are no longer much to fear (Reuben, 2026-12-16: hold her at face-off distance, land a torpedo
    or two, and close for the kill once there is less danger of torpedoes): she carries no tubes, or our scans show
    two thirds of them knocked out, or we have counted her magazine fired off down to what her tubes can hold (one
    last salvo is a risk worth closing through). Phasers recharge without end; torpedoes are what make closing on her
    costly."""
    if c is None or c.cls is None:
        return False
    if not c.cls.tubes or c.fired >= c.cls.torps_carried - c.cls.tubes:
        return True
    if c.scan is None:
        return False
    hits = [dmg for sid, dmg in c.scan.subsystems.items() if sid.rstrip("0123456789") == "tube"]
    return bool(hits) and sum(1 for dmg in hits if dmg > 0) * 3 >= len(hits) * 2


def clear_to_finish(c: ContactView, obs: Observation) -> bool:
    """[E] No healthy armed ship near her: going in on a weakened ship beside whole ones put the Enterprise in
    knife fights (Mac pressure test, 2026-12-16: her close-range time 12% to 27%). Healthy means armed and not
    weakened; near means within twice that ship's phaser reach of her."""
    for o in obs.hostile_contacts():
        if o.id == c.id or not o.visible or o.cls is None or not o.cls.banks or o.id in obs.surrendered():
            continue
        if o.distance_to(c.x, c.y) < o.cls.banks_range * FINISH_CLEAR and not weakened(o, obs):
            return False
    return True


def safe_to_board(obs: Observation, ship: Ship, c: ContactView) -> bool:
    """[E] Whether taking her is worth asking about: she is weakened with no whole armed ship near her, within
    BOARD_OFFER_RANGE, not running, her hull not so low that opening her up would destroy her, and we have
    transporters and crew to spare (Mac pressure test, 2026-12-16: saying yes to every offer lost the Enterprise
    in 7 of 24 fleet actions, boarding beside healthy Klingons with her crew down to a third)."""
    if c.cls is None or c.cls.is_base or obs.is_hive(c.id) or not c.visible:
        return False
    if not any(not t.destroyed for t in ship.transporters):
        return False
    if ship.crew < ship.cls.crew * BOARD_CREW_FLOOR or c.distance_to(ship.x, ship.y) > BOARD_OFFER_RANGE:
        return False
    if obs.demeanour(c.id) == "withdrawing":
        return False
    hull = hull_seen(c)
    if hull is not None and hull <= DISABLE_STOP_HULL:
        return False
    return weakened(c, obs) and clear_to_finish(c, obs) and not hot_around(obs, ship, {c.id})


def hot_around(obs: Observation, ship: Ship, but: set[int] | frozenset[int] = frozenset()) -> bool:
    """[E] A healthy armed enemy (armed, not weakened) is within twice her phaser reach of us: no time to be boarding.
    In 29% of the moments the first boarding rule called safe, one already was (Mac pressure test, 2026-12-16)."""
    for o in obs.hostile_contacts():
        if o.id in but or not o.visible or o.cls is None or not o.cls.banks or o.id in obs.surrendered():
            continue
        if o.distance_to(ship.x, ship.y) < o.cls.banks_range * FINISH_CLEAR and not weakened(o, obs):
            return True
    return False


@dataclass
class Planner:
    """One officer's working state for the objectives they hold."""

    officer_id: str
    title: str
    last_scan: dict[int, int] = field(default_factory=dict)
    last_volley: int = -10 ** 9
    last_party: int = -10 ** 9      # when the last boarding party went across
    thinned_on: int = -10 ** 9      # capture: the scan tick our last volley at her crew decks went on [E]
    thin_from: tuple[int, int] | None = None   # capture: (her crew before our last volley, banks in it) [E]
    kill_per_bank: float = 0.0      # capture: how many of her crew one bank's shot took, as last counted [E]
    # what the officer is doing, for the activity panel, the map and her callouts
    step: str = ""                 # "Salvo of 6 on a ring around the Wraith"
    step_kind: str = ""            # scan | phasers | bait | salvo | between | load | range | hunt | confirm | seeker | strike
    step_tick: int = 0
    aim: tuple[float, float, float, int] | None = None   # where the last salvo was sent: x, y, spread, tick
    tally: dict[str, int] = field(default_factory=dict)  # baits, salvos, rounds, phasers, scans for this objective
    tally_for: tuple[object, ...] = ()
    tally_since: int = 0
    scent: int = -10 ** 9          # sweep and strike [E]: when we last had her trail or her in sight
    # engaging several ships [E]: the division last set, one waiting to settle, and each ship's last salvo
    split_key: tuple[object, ...] | None = None
    split_pending: tuple[object, ...] | None = None
    split_since: int = 0
    salvo_at: dict[int, int] = field(default_factory=dict)

    def note(self, obs: Observation, kind: str, text: str) -> None:
        if kind != self.step_kind or text != self.step:
            self.step_tick = obs.tick
        self.step, self.step_kind = text, kind

    def count(self, what: str, n: int = 1) -> None:
        self.tally[what] = self.tally.get(what, 0) + n

    def _cmd(self, cls: type[Command], ship: Ship, **kw: object) -> Command:
        return cls(ship_id=ship.id, issuer=Authority.OFFICER, source=self.title, **kw)  # type: ignore[arg-type]

    def think(self, obs: Observation, ship: Ship, brain: OfficerBrain | None) -> list[Command]:
        out: list[Command] = []
        for o in list(ship.objectives):
            if (o.officer or "") not in ("", self.officer_id):
                continue
            key = (o.goal, o.group, tuple(o.targets))
            if key != self.tally_for:
                self.tally_for, self.tally, self.tally_since = key, {}, obs.tick
            plan = PLANNERS.get(o.goal)
            if plan is not None:
                out.extend(plan(self, obs, ship, o, brain))
        return out


def _alive(obs: Observation, tid: int) -> bool:
    """Still in the fight as far as we know: lost contacts count, destroyed or escaped ships don't."""
    return tid not in obs.gone()


def hull_seen(c: ContactView) -> float | None:
    """[E] Her hull as low as we have seen it: the last scan, or our own hits since (a stale scan flatters her)."""
    seen = [v for v in (c.scan.structure_frac if c.scan is not None else None,
                        c.assessed.hull if c.assessed is not None else None) if v is not None]
    return min(seen) if seen else None


def plan_disable(p: Planner, obs: Observation, ship: Ship, o: Objective, brain: OfficerBrain | None,
                 torpedoes: bool = True) -> list[Command]:
    rules = obs.rules
    tpc = rules.ticks_per_cycle
    contacts = {t: obs.contact(t) for t in o.targets}
    alive = [t for t in o.targets if _alive(obs, t)]
    destroy = o.goal == "destroy"
    aim = None if destroy else o.group
    if not alive:
        if destroy:
            return [p._cmd(EndObjective, ship, group=o.group, outcome="done")]
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible",
                       reason="none of them are left to disable")]
    if not ship.weapons_operational():
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible", reason="we have no working weapons")]
    remaining = alive if destroy else [t for t in alive if not disabled(contacts[t], o.group, obs)]
    fresh = all(contacts[t] is not None and contacts[t].scan is not None  # type: ignore[union-attr]
                and obs.tick - contacts[t].scan.tick <= DONE_SCAN_AGE * tpc for t in alive)  # type: ignore[union-attr]
    if not remaining and fresh:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="done")]
    if o.goal == "disable" and remaining and all(
            (c := contacts[t]) is not None and (h := hull_seen(c)) is not None and h <= DISABLE_STOP_HULL
            for t in remaining):
        # [E] to cripple her is the order, not to kill her: another volley would break her up, so stop and say so
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible",
                       reason="her hull would break up under more fire")]

    out: list[Command] = []
    # science: keep the scans fresh, the stalest first (one scan at a time)
    reach_scan = ship.sensor_range() * rules.scan_range_fraction
    if not any(obs.tick - t < 3 * tpc for t in p.last_scan.values()):
        stale = []
        for t in alive:
            c = contacts[t]
            if c is None or not c.visible or c.distance_to(ship.x, ship.y) > reach_scan:
                continue
            age = (obs.tick - c.scan.tick) / tpc if c.scan is not None else 10 ** 6
            if age > (DONE_SCAN_AGE if t not in remaining else SCAN_STALE):
                stale.append((-age, t))
        if stale:
            _, t = min(stale)
            p.last_scan[t] = obs.tick
            p.count("scans")
            out.append(p._cmd(Scan, ship, target=t))
            if t in remaining or not remaining:
                p.note(obs, "scan", f"Scanning {label(obs, t)} to see what is left")

    if not remaining:
        p.note(obs, "confirm", "Confirming with a fresh scan")
        return out   # waiting on a confirming scan
    visible = [t for t in remaining if contacts[t] is not None and contacts[t].visible]  # type: ignore[union-attr]
    if not visible:
        # every target out of sight: if they cloaked, Spock and Seven know how to find them
        if brain is not None:
            out.extend(brain._collaborate(obs, ship))
        p.note(obs, "hunt", "Searching for " + ", ".join(label(obs, t) for t in remaining[:2]))
        return out
    primary = min(visible, key=lambda t: contacts[t].distance_to(ship.x, ship.y))  # type: ignore[union-attr]
    c = contacts[primary]
    assert c is not None
    d = c.distance_to(ship.x, ship.y)

    # tactical: the chosen systems on the nearest target
    if ship.target != primary or ship.target_subsystem != aim:
        out.append(p._cmd(SelectTarget, ship, target=primary, subsystem=aim))
    # she leaves the helm to whoever has it: the captain, or the helm officer
    bank_range = ship.cls.banks_range
    # phasers, tightly focused for accuracy
    if ship.banks and d < bank_range:
        ready = tuple(i for i, b in enumerate(ship.banks) if bank_ready(ship, b) and b.role.value != "defense"
                      and bank_bears_point(ship, b, c.x, c.y))
        if ready:
            out.append(p._cmd(FirePhasers, ship, banks=ready, target=primary, subsystem=aim, spread=10.0))
            p.count("phasers")
            p.note(obs, "phasers", f"Phasers on {label(obs, primary)}'s {aim or 'hull'}")
    # torpedoes, burst where point defense won't expect them; disabling, they are held back once her hull is half
    # gone, because a torpedo blast tears the hull as well as the systems and she is to be crippled, not destroyed
    if not destroy and (hull := hull_seen(c)) is not None and hull <= DISABLE_TORPEDO_HULL:
        torpedoes = False
    shot = _torpedo_shot(p, obs, ship, o, primary, [t for t in visible if t != primary]) if torpedoes else None
    if shot is not None:
        out.append(shot)
    elif obs.tick - p.step_tick > 2 * obs.rules.ticks_per_cycle or p.step_kind in ("", "scan", "confirm", "hunt"):
        p.note(obs, *_waiting(obs, ship, d, label(obs, primary)))
    return out


def _waiting(obs: Observation, ship: Ship, d: float, name: str) -> tuple[str, str]:
    """What she is waiting for between shots."""
    loaded = sum(1 for t in ship.tubes if t.loaded is not None and t.intact and t.enabled)
    usable = sum(1 for t in ship.tubes if t.intact and t.enabled)
    if usable and loaded < max(1, usable // 2):
        return "load", f"Reloading torpedoes ({loaded} of {usable} ready)"
    spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo) if ship.tubes else None
    if spec is not None:
        speed = spec.velocity * obs.rules.units_per_warp
        if d > speed * (spec.arm_time + 1.5):
            return "range", f"{name} at {d:,.0f}: waiting for torpedo range"
        if d < speed * spec.arm_time * 1.15:
            return "range", f"{name} at {d:,.0f}: too close for torpedoes to arm"
    return "load", f"Watching {name} for an opening"


def progress(obs: Observation, o: Objective, names: dict[int, str] | None = None) -> str:
    """How the job stands, from our latest scans: "Wraith 2/6 shields out (weakest up 40%)"."""
    from ..sim.objectives import DISABLE_GROUPS

    parts = []
    for t in o.targets:
        name = label(obs, t, names)
        if t in obs.gone():
            parts.append(f"{name} gone")
            continue
        c = obs.contact(t)
        if o.goal == "hunt":
            parts.append(f"{name} {'in sight' if c is not None and c.visible else 'not on sensors'}")
            continue
        if o.goal == "strike":
            parts.append(_strike_progress(obs, o, c, name))
            continue
        if o.goal == "engage" and (c is None or c.scan is None):
            hull = hull_left(c)
            parts.append(f"{name} hull {hull * 100:.0f}%" if hull is not None else f"{name} engaged")
            continue
        if c is None or c.scan is None:
            parts.append(f"{name} not scanned yet")
            continue
        age = (obs.tick - c.scan.tick) / obs.rules.ticks_per_cycle
        stale = f", scan {age:.0f}s old" if age > SCAN_STALE else ""
        if o.goal in ("destroy", "engage"):
            parts.append(f"{name} hull {c.scan.structure_frac * 100:.0f}%{stale}")
            continue
        if o.goal == "capture":
            gaps = open_shields(c, obs.rules.shield_gap)
            way = f"shield {gaps[0] + 1} open" if gaps else "all shields up"
            parts.append(f"{name} crew {c.scan.crew}, {way}, hull {c.scan.structure_frac * 100:.0f}%{stale}")
            continue
        st = group_state(c, o.group)
        what = DISABLE_GROUPS.get(o.group, o.group)
        if st is None or st[0] == 0:
            parts.append(f"{name} has no {what}")
            continue
        text = f"{name} {st[1]}/{st[0]} {what} out"
        if o.group == "shields":
            up = [x for x in c.scan.shields if x > 0]
            if up:
                text += f" (weakest up {min(up):.0f}%)"
        if disabled(c, o.group, obs):
            text += ", done"
        parts.append(text + stale)
    return "; ".join(parts)


def _strike_progress(obs: Observation, o: Objective, c: ContactView | None, name: str) -> str:
    """Sweep and strike [E]: the firing window when it is open, else how the hunt for her trail stands."""
    if c is not None and c.solution > 0:
        state = f"firing solution {c.solution:.0f}s"
    elif c is not None and c.visible:
        state = "in sight"
    elif c is not None and o.targets[0] in obs.plasma():
        state = "trail on sensors"
    else:
        state = "no trail yet"
    st = group_state(c, o.group) if o.group != "hull" else None
    if st is not None and st[0]:
        state += f", {st[1]}/{st[0]} {o.group} out"
    elif o.group == "hull" and c is not None and c.scan is not None:
        state += f", hull {c.scan.structure_frac * 100:.0f}%"
    return f"{name} {state}"


def summary(p: Planner, tick: int, tpc: int) -> str:
    """What the job took, for the officer's closing report."""
    t = p.tally
    bits = []
    if t.get("baits"):
        bits.append(f"{t['baits']} bait volley{'s' * (t['baits'] != 1)}")
    if t.get("salvos"):
        bits.append(f"{t['salvos']} salvo{'s' * (t['salvos'] != 1)}")
    if t.get("seekers"):
        bits.append(f"{t['seekers']} seeker{'s' * (t['seekers'] != 1)}")
    if t.get("rounds"):
        bits.append(f"{t['rounds']} torpedoes in all")
    if t.get("parties"):
        bits.append(f"{t['parties']} boarding part{'ies' if t['parties'] != 1 else 'y'} ({t.get('boarders', 0)} crew)")
    if t.get("phasers"):
        bits.append(f"{t['phasers']} phaser volley{'s' * (t['phasers'] != 1)}")
    if t.get("scans"):
        bits.append(f"{t['scans']} scan{'s' * (t['scans'] != 1)}")
    took = (tick - p.tally_since) / tpc
    if not bits:
        return f"{took:.0f} seconds."
    return (", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0]) + f", in {took:.0f} seconds."


def label(obs: Observation, sid: int, names: dict[int, str] | None = None) -> str:
    """A ship's name as the captain knows it; `names` remembers it once the ship is gone."""
    own = obs.own(sid)
    if own is not None:
        return own.name
    c = obs.contact(sid)
    if c is None or not c.identified:
        return (names or {}).get(sid, f"#{sid}")
    name = c.label.split(" (")[0]
    if names is not None:
        names[sid] = name
    return name


def _torpedo_shot(p: Planner, obs: Observation, ship: Ship, o: Objective, primary: int,
                  others: list[int]) -> Command | None:
    rules = obs.rules
    tpc = rules.ticks_per_cycle
    loaded = [t for t in ship.tubes if t.loaded is not None and t.intact and t.enabled
              and not obs.content.torpedoes[t.loaded.ordnance].special]
    usable = [t for t in ship.tubes if t.intact and t.enabled]
    # a full salvo saturates point defense; don't dribble single rounds
    if not loaded or len(loaded) < max(1, len(usable) // 2) or obs.tick - p.last_volley < 3 * tpc:
        return None
    spec = obs.content.torpedoes[loaded[0].loaded.ordnance]  # type: ignore[union-attr]
    speed = spec.velocity * rules.units_per_warp
    reach = speed * (spec.arm_time + spec.max_time_fuse) * 0.9
    blast_r = blast_radius(spec, rules)
    c = obs.contact(primary)
    if c is None or blast_r <= 0:
        return None
    destroy = o.goal == "destroy"
    if not destroy and (hull := hull_seen(c)) is not None and hull <= DISABLE_TORPEDO_HULL:
        return None   # the asked-for job is to disable it, not to finish it off: phasers only from here
    if ship.pending_volley is not None:
        return None   # a bait volley is under way

    def lead(cv: ContactView, t: float) -> tuple[float, float]:
        return cv.x + cv.vx * t, cv.y + cv.vy * t

    d_now = c.distance_to(ship.x, ship.y)
    # close enough that the target can't wander far while the salvo flies, far enough for it to arm
    if d_now > min(reach, speed * (spec.arm_time + 1.5)) or d_now < speed * spec.arm_time * 1.15:
        return None
    tof = d_now / speed
    px, py = lead(c, tof)
    tof = math.hypot(px - ship.x, py - ship.y) / speed
    px, py = lead(c, tof)

    # a ring of bursts around the predicted position covers a dodge in any direction; each burst is
    # close enough to hurt (blast damage falls off with the square root of distance)
    ring = blast_r * 0.45
    prox = max(rules.prox_floor, ring * 0.8)   # a round passing nearer the hull than its burst point goes off early
    point, spread = (px, py), ring
    # a second target close enough that bursts between them hit both
    for other in others:
        oc = obs.contact(other)
        if oc is None:
            continue
        ox, oy = lead(oc, tof)
        gap = math.hypot(ox - px, oy - py)
        if 2 * ring < gap < blast_r * 1.6:
            point, spread = ((px + ox) / 2, (py + oy) / 2), min(ring, gap / 4)
            break
    paired = point != (px, py)
    # a lone, trigger-happy target: one torpedo to draw its point defense, the rest while its banks recharge
    if not paired and len(loaded) >= 3 and speed * spec.arm_time * 1.3 < d_now < reach * 0.8 and baitable(obs, c):
        p.last_volley = obs.tick
        p.count("baits")
        p.count("rounds", len(loaded))
        p.aim = (px, py, 0.0, obs.tick)
        p.note(obs, "bait", f"One torpedo to draw {label(obs, primary)}'s point defense, then {len(loaded) - 1} more")
        return p._cmd(FireBait, ship, target=primary, subsystem=None if destroy else o.group)
    d = math.hypot(point[0] - ship.x, point[1] - ship.y)
    if d > reach or d < speed * spec.arm_time * 1.1:
        return None
    # don't catch ourselves or a friend in the blast
    for s in obs.own_ships():
        if math.hypot(s.x - point[0], s.y - point[1]) < blast_r + spread + 100:
            return None
    p.last_volley = obs.tick
    p.count("salvos")
    p.count("rounds", len(loaded))
    p.aim = (point[0], point[1], spread, obs.tick)
    if paired:
        p.note(obs, "between", f"Salvo of {len(loaded)} bursting between two ships to hit both")
    else:
        p.note(obs, "salvo", f"Salvo of {len(loaded)} on a ring around {label(obs, primary)}")
    return p._cmd(FireAtPoint, ship, x=point[0], y=point[1], prox=prox, target=primary,
                  subsystem=None if destroy else o.group, spread=spread)


def open_shields(c: ContactView | None, gap: float) -> list[int]:
    """Her shield sectors we can beam and shoot through: down by our latest scan, or by our latest hits."""
    if c is None:
        return []
    out = []
    n = len(c.scan.shields) if c.scan is not None else len(c.assessed.shields) if c.assessed is not None else 0
    for i in range(n):
        hit = c.assessed.shields[i] if c.assessed is not None and i < len(c.assessed.shields) else None
        newer = c.assessed is not None and (c.scan is None or c.assessed.tick >= c.scan.tick)
        seen = hit if hit is not None and newer else (c.scan.shields[i] if c.scan is not None else hit)
        if seen is not None and seen < gap:
            out.append(i)
    return out


def facing_sector(c: ContactView, x: float, y: float) -> int:
    """Her shield sector that faces the point (x, y): the one a transporter beam from there has to pass."""
    rel = norm360(bearing(x - c.x, y - c.y) - c.course)
    return min(range(len(SHIELD_FACINGS)), key=lambda i: abs((rel - SHIELD_FACINGS[i] + 180.0) % 360.0 - 180.0))


def _nearest_gap(c: ContactView, ship: Ship, gaps: list[int]) -> int:
    """The open sector least far round her from where we are now: the shortest way to put a gap toward us."""
    toward = SHIELD_FACINGS[facing_sector(c, ship.x, ship.y)]
    return min(gaps, key=lambda i: abs((SHIELD_FACINGS[i % len(SHIELD_FACINGS)] - toward + 180.0) % 360.0 - 180.0))


def _learn_kills(p: Planner, c: ContactView, crew: int | None) -> None:
    """[E] A fresh count of her crew after our volley at her decks: learn how many one bank takes."""
    if crew is not None and p.thin_from is not None and c.scan is not None and c.scan.tick > p.thinned_on:
        before, banks = p.thin_from
        if banks > 0 and before > crew:
            p.kill_per_bank = max(p.kill_per_bank * 0.5, (before - crew) / banks)
        p.thin_from = None


def _open_toward(c: ContactView, toward: int, gaps: list[int], yielded: bool) -> bool:
    """Whether a beam from us gets through her shields: the one facing us is open, or she has none to raise."""
    return yielded or (c.cls is not None and c.cls.shields == 0) or toward in gaps


def _knock_down_facing(p: Planner, obs: Observation, ship: Ship, c: ContactView, toward: int, gap: int) -> list[Command]:
    """[E] Her shield facing us is up and her open one is round the far side. A ship that can still turn keeps her
    strongest shield toward us, so while the helm comes round the phasers (never torpedoes) aim at her shield
    generators through the one in the way. Aimed fire does little to her hull or her crew."""
    p.note(obs, "gap", f"Shield {toward + 1} faces us: firing at it, and coming round to shield {gap + 1}")
    ready = tuple(i for i, b in enumerate(ship.banks) if bank_ready(ship, b) and b.role.value != "defense"
                  and bank_bears_point(ship, b, c.x, c.y))
    if not ready or c.distance_to(ship.x, ship.y) >= ship.cls.banks_range:
        return []
    p.count("phasers")
    return [p._cmd(FirePhasers, ship, banks=ready, target=c.id, subsystem="shields", spread=10.0)]


def _gap_station(ship: Ship, c: ContactView, sector: int, standoff: float) -> tuple[float, float]:
    """Where to hold so that her open shield faces us."""
    facing = SHIELD_FACINGS[sector % len(SHIELD_FACINGS)]
    r = math.radians(norm360(c.course + facing))
    return c.x + math.sin(r) * standoff, c.y + math.cos(r) * standoff


def _hold_station(p: Planner, obs: Observation, ship: Ship, c: ContactView, point: tuple[float, float],
                  brain: OfficerBrain | None) -> Command:
    """Steer for a point beside her and keep station there, matching her course once we are on it."""
    d = math.hypot(point[0] - ship.x, point[1] - ship.y)
    fast = brain.combat_speed(ship, obs) if brain is not None else min(ship.max_attainable_warp, 6.0)
    if d < 400.0:
        return p._cmd(SetHelm, ship, course=c.course, warp=min(fast, c.warp))
    return p._cmd(SetHelm, ship, course=bearing(point[0] - ship.x, point[1] - ship.y),
                  warp=max(1.0, min(fast, c.warp + d / 1500.0)))


def _capture_off(p: Planner, obs: Observation, ship: Ship, o: Objective, alive: list[int],
                 yielded: frozenset[int] | set[int]) -> list[Command] | None:
    """Why the boarding can't go on, as the command that ends it; None while it can."""
    if not any(not x.destroyed for x in ship.transporters):
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible", reason="our transporters are out")]
    if not any(t in yielded for t in alive) and hot_around(obs, ship, set(alive)):
        # [E] whole ships are closing on us: break off the boarding rather than sit at transporter range among them
        # (in all three Enterprise losses of the Mac's boarding sweep, three to seven came in during the approach)
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible",
                       reason="enemy ships closing on us; breaking off to fight at range")]
    return None


def plan_capture(p: Planner, obs: Observation, ship: Ship, o: Objective, brain: OfficerBrain | None) -> list[Command]:
    rules = obs.rules
    tpc = rules.ticks_per_cycle
    if any(obs.own(t) is not None for t in o.targets):
        return [p._cmd(EndObjective, ship, group=o.group, outcome="done")]
    yielded = obs.surrendered()
    alive = [t for t in o.targets if _alive(obs, t) or t in yielded]
    if not alive:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible", reason="she was destroyed")]
    off = _capture_off(p, obs, ship, o, alive, yielded)
    if off is not None:
        return off
    contacts = {t: obs.contact(t) for t in alive}
    seen = [t for t in alive if contacts[t] is not None and contacts[t].visible]  # type: ignore[union-attr]
    if not seen:
        return plan_disable(p, obs, ship, Objective("disable", "shields", tuple(alive), o.officer, o.started), brain)
    primary = min(seen, key=lambda t: contacts[t].distance_to(ship.x, ship.y))  # type: ignore[union-attr]
    c = contacts[primary]
    assert c is not None
    name = label(obs, primary)
    gaps = open_shields(c, rules.shield_gap)
    if c.cls is not None and c.cls.shields == 0:
        gaps = [0]                # [E] a ship with no shields at all (a small raider) is open from every side
    crew = c.scan.crew if c.scan is not None else None
    d = c.distance_to(ship.x, ship.y)

    def work(group: str, torpedoes: bool) -> list[Command]:
        cmds = plan_disable(p, obs, ship, Objective("disable", group, (primary,), o.officer, o.started), brain,
                            torpedoes=torpedoes)
        return [x for x in cmds if not isinstance(x, EndObjective)]

    party = ship.boarding_party()
    if primary in yielded:
        gaps = gaps or [0]        # [E] she struck her colours: her shields are down and her crew won't resist
    # a beam, phaser or transporter, passes her shield that faces us, so that one must be the gap (a ship that has
    # struck her colours, or has no shields, is open all round)
    toward = facing_sector(c, ship.x, ship.y)
    facing_open = _open_toward(c, toward, gaps, primary in yielded)
    _learn_kills(p, c, crew)
    volley = _thinning_banks(crew, p.kill_per_bank) if crew is not None else 0
    no_safe_volley = crew is not None and volley == 0 and crew <= party
    if gaps and (primary in yielded or crew is not None and (crew <= BOARD_AT_CREW or crew * 2 <= party
                                                             or no_safe_volley)):
        # board: hold fire, close to transporter range off her open side, and beam parties across
        out: list[Command] = []
        gap = _nearest_gap(c, ship, gaps)
        point = _gap_station(ship, c, gap, rules.beam_range * 0.5)
        out.append(_hold_station(p, obs, ship, c, point, brain) if d < rules.beam_range * 2
                   else p._cmd(Pursue, ship, target=primary))
        own = ship.shield_for_bearing(norm360(bearing(c.x - ship.x, c.y - ship.y) - ship.course))
        spare = ship.crew - max(6, int(ship.cls.crew * BOARD_CREW_FLOOR))   # [E] keep enough to fight the ship
        ready = obs.tick - p.last_party >= BEAM_SPACING * tpc
        if d <= rules.beam_range * 0.95 and not facing_open:
            if any(not sh.up and not sh.destroyed for sh in ship.shields):
                out.append(p._cmd(SetShields, ship, up=True))
            out.extend(_knock_down_facing(p, obs, ship, c, toward, gap))
        elif d <= rules.beam_range * 0.95 and spare > 6 and ready:
            if own is not None and own.effective > 0:
                out.append(p._cmd(SetShields, ship, sectors=(own.index,), up=False))
                p.note(obs, "board", f"Lowering shield {own.index + 1} to beam aboard {name}")
            else:
                n = min(party, spare)
                out.append(p._cmd(Transport, ship, target=primary, count=n))
                p.last_party = obs.tick
                p.count("parties")
                p.count("boarders", n)
                p.note(obs, "board", f"Boarding party of {n} to {name}")
        else:
            if any(not sh.up and not sh.destroyed for sh in ship.shields):
                out.append(p._cmd(SetShields, ship, up=True))   # down only while a party goes across
            p.note(obs, "board", f"Closing on {name} to board her ({d:,.0f})")
        return out
    if any(not sh.up and not sh.destroyed for sh in ship.shields):
        out_up: list[Command] = [p._cmd(SetShields, ship, up=True)]
    else:
        out_up = []
    if gaps and not facing_open:
        # the gap is on her far side: come round to it, and meanwhile wear down the shield that does face us
        out = out_up + _knock_down_facing(p, obs, ship, c, toward, _nearest_gap(c, ship, gaps))
        if d < ship.cls.banks_range * 1.5:
            out.append(_hold_station(p, obs, ship, c, _gap_station(ship, c, _nearest_gap(c, ship, gaps),
                                                                   ship.cls.banks_range * GAP_STANDOFF), brain))
        return out
    if gaps:
        # phasers through the gap at her crew decks; torpedoes would blow her apart. One volley for each fresh
        # scan [E]: a volley can take a hundred of her crew, and a ship whose crew are all dead can't be boarded
        cmds = [x for x in work("crew", torpedoes=False) if not isinstance(x, (SetHelm, Pursue))]
        scan_t = c.scan.tick if c.scan is not None else -10 ** 9
        if p.thinned_on >= scan_t:
            cmds = [x for x in cmds if not isinstance(x, (FirePhasers, FireTorpedoes))]
            if obs.tick - p.last_scan.get(primary, -10 ** 9) >= 3 * tpc and not any(isinstance(x, Scan) for x in cmds):
                p.last_scan[primary] = obs.tick
                cmds.append(p._cmd(Scan, ship, target=primary))
            p.note(obs, "scan", f"Counting {name}'s crew before the next volley")
        elif any(isinstance(x, FirePhasers) for x in cmds):
            p.thinned_on = scan_t
            cap = None if crew is None or crew > THIN_GENTLY and not p.kill_per_bank else max(1, volley)
            if crew is not None and crew <= THIN_GENTLY:
                cap = min(cap or 2, 2)       # few enough left that a full volley could leave no one to take her
            if cap is not None:
                cmds = [dataclasses.replace(x, max_banks=min(x.max_banks or cap, cap)) if isinstance(x, FirePhasers)
                        else x for x in cmds]
            charged = sum(1 for b in ship.banks if bank_ready(ship, b))
            p.thin_from = (crew, min(cap or charged, charged)) if crew is not None else None
        out = out_up + cmds
        if d < ship.cls.banks_range * 1.5:
            out.append(_hold_station(p, obs, ship, c, _gap_station(ship, c, _nearest_gap(c, ship, gaps),
                                                                   ship.cls.banks_range * GAP_STANDOFF), brain))
        return out
    # open a shield first
    hull_ok = (hull := hull_seen(c)) is None or hull > CAPTURE_TORPEDO_HULL
    if not hull_ok and disabled(c, "shields", obs):
        # [E] her generators are wrecked but what is left of the shield toward us still holds, and her hull is too
        # thin for torpedoes: plan_disable calls that done and waits on a scan forever (Mac pressure test,
        # 2026-12-16). Aimed phasers at the facing shield, from phaser range, until it falls and a gap opens.
        out = out_up + _knock_down_facing(p, obs, ship, c, toward, toward)
        out.append(_hold_station(p, obs, ship, c, _gap_station(ship, c, toward, ship.cls.banks_range * GAP_STANDOFF),
                                 brain))
        return out
    return out_up + work("shields", torpedoes=hull_ok)


def boarding_ready(obs: Observation, ship: Ship, c: ContactView) -> bool:
    """[E] We hold a capture order on her and her crew is few enough to board: the helm must close to transporter
    range, whatever her guns, or the parties can never go across."""
    if not any(o.goal == "capture" and c.id in o.targets for o in ship.objectives):
        return False
    crew = c.scan.crew if c.scan is not None else None
    if crew is None:
        return False
    open_side = bool(open_shields(c, obs.rules.shield_gap)) or (c.cls is not None and c.cls.shields == 0)
    return open_side and (crew <= BOARD_AT_CREW or crew * 2 <= ship.boarding_party())


def _thinning_banks(crew: int, kill_per_bank: float) -> int:
    """[E] How many banks to put into her crew decks so that enough are left alive to take her: about
    THIN_LEAVE of her crew, with room for our shots hitting harder as we close. 0: no volley is safe."""
    if kill_per_bank <= 0.0:
        return 99                    # nothing counted yet: the first volley teaches us
    room = crew - THIN_LEAVE
    if room <= kill_per_bank * THIN_MARGIN:
        return 0
    return max(1, int(room / (kill_per_bank * THIN_MARGIN)))


Plan = Callable[[Planner, Observation, Ship, Objective, "OfficerBrain | None"], list[Command]]


def plan_strike(p: Planner, obs: Observation, ship: Ship, o: Objective, brain: OfficerBrain | None) -> list[Command]:
    """Sweep and strike [E]: "Seven, sweep and strike the Talon's shields", or `strike talon shields`.

    The kill chain for a cloaked ship whose damaged warp drive vents plasma. The officer keeps a science sweep
    running for her trail, designs a plasma-seeker if none is loaded, and fires it down the trail. The moment it
    hits, its telemetry gives us a firing solution for a few seconds (Rules.seeker_lock_cycles): she shows, and
    the officer puts every loaded torpedo and every phaser that bears into the named system (or her hull) at once.
    Then she is gone again, and it starts over until the system is out (or she is destroyed).

    The helm closes to torpedo range off her trail fix, so the salvo can reach her inside the window. It only works
    while she leaks: a captain who repairs her drive or drops below warp leaves nothing to follow, and once no trail
    and no sight of her have come for STRIKE_PATIENCE cycles, the strike is called off.
    """
    tpc = obs.rules.ticks_per_cycle
    t = o.targets[0]
    name = label(obs, t)
    hull = o.group == "hull"
    aim = None if hull else o.group
    if t in obs.gone():
        return [p._cmd(EndObjective, ship, group=o.group, outcome="done" if hull else "impossible",
                       reason="" if hull else f"{name} is gone")]
    if not ship.weapons_operational():
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible", reason="we have no working weapons")]
    c = obs.contact(t)
    if not hull and c is not None and disabled(c, o.group, obs) and c.scan is not None \
            and obs.tick - c.scan.tick <= DONE_SCAN_AGE * tpc:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="done")]
    out: list[Command] = []
    trail = t in obs.plasma()
    p.scent = max(p.scent, o.started)
    if trail or (c is not None and c.visible):
        p.scent = obs.tick
    elif obs.tick - p.scent > STRIKE_PATIENCE * tpc:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible",
                       reason=f"no plasma from {name} in {STRIKE_PATIENCE:.0f} seconds: her drives are sound, "
                              "or she has dropped below warp")]
    if c is not None and c.visible:
        return out + _strike(p, obs, ship, c, aim, name)
    # her drive vents plasma: keep the sweep running so the trail shows far out
    if ship.sweep <= 0 and ship.sensors is not None and not ship.sensors.destroyed:
        out.append(p._cmd(Sweep, ship, target=t))
    seeker = next((x for x in ship.tubes if x.loaded is not None and x.loaded.ordnance == "seeker"), None)
    flying = any(x.friendly and x.follow == t for x in obs.ordnance())
    if flying:
        p.note(obs, "seeker", f"Seeker running down {name}'s trail. Weapons ready the moment it hits")
    elif seeker is not None and trail:
        out.append(p._cmd(FireSeeker, ship, target=t))
        p.count("seekers")
        p.note(obs, "seeker", f"Seeker away down {name}'s trail")
    elif seeker is None and "seeker" not in ship.projects:
        out.append(p._cmd(StartProject, ship, project="seeker"))
        p.note(obs, "load", f"Designing a plasma-seeker for {name}")
    elif seeker is None:
        p.note(obs, "load", f"Designing a plasma-seeker for {name} ({ship.projects['seeker']:.0f}s)")
    else:
        p.note(obs, "hunt", f"Sweeping for {name}'s plasma trail")
    # close to torpedo range off her trail fix, so the salvo reaches her inside the window
    if c is not None and c.exhaust and not ship.cls.is_base:
        d = c.distance_to(ship.x, ship.y)
        if d > STRIKE_STANDOFF * 1.3 or d < STRIKE_STANDOFF * 0.5:
            out.append(p._cmd(Pursue, ship, target=t, keep=STRIKE_STANDOFF))
    return out


def _strike(p: Planner, obs: Observation, ship: Ship, c: ContactView, aim: str | None, name: str) -> list[Command]:
    """She shows (the seeker's firing solution, or she simply can be seen): everything that bears, into `aim`."""
    rules = obs.rules
    tpc = rules.ticks_per_cycle
    out: list[Command] = []
    if ship.target != c.id or ship.target_subsystem != aim:
        out.append(p._cmd(SelectTarget, ship, target=c.id, subsystem=aim))
    d = c.distance_to(ship.x, ship.y)
    what = f"{name}'s {aim}" if aim else name
    fired: list[str] = []
    if ship.banks and d < ship.cls.banks_range:
        ready = tuple(i for i, b in enumerate(ship.banks) if bank_ready(ship, b) and b.role.value != "defense"
                      and bank_bears_point(ship, b, c.x, c.y))
        if ready:
            out.append(p._cmd(FirePhasers, ship, banks=ready, target=c.id, subsystem=aim, spread=10.0))
            p.count("phasers")
            fired.append("phasers")
    loaded = [x for x in ship.tubes if x.loaded is not None and x.intact and x.enabled
              and not obs.content.torpedoes[x.loaded.ordnance].special]
    if loaded and obs.tick - p.last_volley >= STRIKE_SPACING * tpc and ship.pending_volley is None:
        spec = obs.content.torpedoes[loaded[0].loaded.ordnance]  # type: ignore[union-attr]
        speed = spec.velocity * rules.units_per_warp
        reach = speed * (spec.arm_time + spec.max_time_fuse) * 0.9
        if speed * spec.arm_time * 1.1 < d < reach:
            tof = d / speed
            px, py = c.x + c.vx * tof, c.y + c.vy * tof
            tof = math.hypot(px - ship.x, py - ship.y) / speed
            px, py = c.x + c.vx * tof, c.y + c.vy * tof
            blast_r = blast_radius(spec, rules)
            spread = blast_r * 0.3 if len(loaded) > 1 else 0.0
            if not any(math.hypot(s.x - px, s.y - py) < blast_r + spread + 100 for s in obs.own_ships()):
                p.last_volley = obs.tick
                p.count("salvos")
                p.count("rounds", len(loaded))
                p.aim = (px, py, spread, obs.tick)
                out.append(p._cmd(FireAtPoint, ship, x=px, y=py, prox=max(rules.prox_floor, spread * 0.8),
                                  target=c.id, subsystem=aim, spread=spread))
                fired.insert(0, f"{len(loaded)} torpedo{'es' if len(loaded) != 1 else ''}")
    # she shows but is out of reach (she decloaked and ran, or was never cloaked): close to torpedo range
    if d > STRIKE_STANDOFF * 1.3 and not ship.cls.is_base and not fired:
        out.append(p._cmd(Pursue, ship, target=c.id, keep=STRIKE_STANDOFF))
    # a scan while she shows tells us whether it worked
    reach_scan = ship.sensor_range() * rules.scan_range_fraction
    if aim and d <= reach_scan and not any(obs.tick - x < 3 * tpc for x in p.last_scan.values()):
        p.last_scan[c.id] = obs.tick
        p.count("scans")
        out.append(p._cmd(Scan, ship, target=c.id))
    if fired:
        lead = "Firing solution! " if c.solution > 0 else ""
        p.note(obs, "strike", f"{lead}{' and '.join(fired).capitalize() if not lead else ' and '.join(fired)} into {what}")
    elif p.step_kind == "strike" and obs.tick - p.step_tick < 3 * tpc:
        pass                                     # the salvo is still on its way: keep saying what was fired
    elif c.solution > 0:
        p.note(obs, "strike", f"Firing solution on {name}: {c.solution:.0f}s. Weapons recharging")
    else:
        p.note(obs, "range", f"{name} in sight at {d:,.0f}: waiting for a shot at her {aim or 'hull'}")
    return out
def _probe_the_gas(p: Planner, obs: Observation, ship: Ship, c: ContactView, name: str) -> list[Command]:
    """[E] She was lost in a nebula, where only a probe (or a tachyon burst) sees her: sensor probes to where she
    should be by now and out to each side of her track, each to stop and listen. While a spread is on its way or
    freshly listening, wait on it; once it has listened a while for nothing, send the next one further on."""
    fresh = [o for o in obs.ordnance() if o.kind == "probe" and o.owner == ship.id and o.stop is not None
             and (o.listening <= 0 or o.listening > PROBE_LISTEN * HUNT_PATIENCE)]
    if fresh:
        p.note(obs, "hunt", f"Probes listening for {name} in the gas")
        return []
    if not any(lch.loaded is not None for lch in ship.launchers):
        p.note(obs, "hunt", f"Reloading probes to search the gas for {name}")
        return []
    pts = tuple(search_points(obs.terrain(), c))
    p.note(obs, "hunt", f"Sensor probes into the gas where we lost {name}")
    return [p._cmd(LaunchProbe, ship, points=pts, sensor=True, target=c.id)]


def plan_hunt(p: Planner, obs: Observation, ship: Ship, o: Objective, brain: OfficerBrain | None) -> list[Command]:
    """Find a ship we have lost, most often one that cloaked [E]: "Seven, find the Talon".

    Nothing is fired at her. The officer sets up the tachyon detector (and the deflector), bursts the
    round at her last known position, dead-reckoned along her heading, and keeps at it until she shows.
    Once she does, she becomes our target and the job is done, so the captain can open fire at once.
    """
    t = o.targets[0]
    name = label(obs, t)
    if t in obs.gone():
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible", reason=f"{name} is gone")]
    c = obs.contact(t)
    if c is None:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible",
                       reason=f"we have never had {name} on sensors")]
    if c.visible:
        out: list[Command] = []
        if ship.target != t:
            out.append(p._cmd(SelectTarget, ship, target=t))
        out.append(p._cmd(EndObjective, ship, group=o.group, outcome="done"))
        return out
    if obs.gas(c.x, c.y) > 0.0:
        return _probe_the_gas(p, obs, ship, c, name) + (brain._collaborate(obs, ship, target=t, anyone=True)
                                                        if brain is not None else [])
    if c.cls is not None and not c.cls.can_cloak:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible",
                       reason=f"{name} can't cloak, so she is out of sensor range. Close on her last fix to find her")]
    out = brain._collaborate(obs, ship, target=t, anyone=True) if brain is not None else []
    if any(isinstance(cmd, FireSpecialRound) for cmd in out):
        p.count("rounds")
        p.note(obs, "hunt", f"Tachyon burst where {name} should be")
    elif any(isinstance(cmd, DeflectorPulse) for cmd in out):
        p.note(obs, "hunt", f"Deflector pulse toward {name}")
    elif ship.projects:
        left = min(ship.projects.values())
        p.note(obs, "hunt", f"Building a tachyon detector to find {name} ({left:.0f}s)")
    else:
        brg = bearing(c.x - ship.x, c.y - ship.y)
        p.note(obs, "hunt", f"Searching for {name}: last fix bearing {brg:.0f}, range {c.distance_to(ship.x, ship.y):,.0f}")
    return out


HUNT_PATIENCE = 0.75      # [E] hunting in the gas: a spread listens this share of its time before the next goes
ENGAGE_SETTLE = 2.0       # cycles a new division of the weapons must hold before the officer re-divides them [E]
ENGAGE_SALVO_GAP = 2.0    # cycles between salvos at the same ship


def plan_engage(p: Planner, obs: Observation, ship: Ship, o: Objective, brain: OfficerBrain | None) -> list[Command]:
    """[E] Engage several ships at once ("Worf, engage the Talon and the Wraith"): divide the weapons between the two
    most pressing (crew/split_fire.py `divide`), lock each bank and tube on its ship, and fire each group at its own
    ship when it bears: phasers whenever charged and in range, torpedoes as a full salvo inside the torpedo window.
    The division is re-made as the ships move, but only once a new one has held for a moment, so the weapons don't
    flick between them. The helm stays with the captain or the helm officer. Done when none of them is left."""
    tpc = obs.rules.ticks_per_cycle
    alive = [t for t in o.targets if _alive(obs, t)]
    if not alive:
        return [p._cmd(EndObjective, ship, group=o.group, outcome="done")]
    if not ship.weapons_operational():
        return [p._cmd(EndObjective, ship, group=o.group, outcome="impossible", reason="we have no working weapons")]
    out: list[Command] = []
    d = divide(obs, ship, alive)
    if d is None:
        if brain is not None:
            out.extend(brain._collaborate(obs, ship))
        p.note(obs, "hunt", "Searching for " + " and ".join(label(obs, t) for t in alive[:2]))
        return out
    locked_as = all(ship.banks[i].lock == t for t, idx in d.banks.items() for i in idx) and \
        all(ship.tubes[i].lock == t for t, idx in d.tubes.items() for i in idx)
    if not locked_as:
        key = d.key()
        if key != p.split_pending:
            p.split_pending, p.split_since = key, obs.tick
        stale = any(m.lock is not None and m.lock not in alive for m in ship.tubes) or \
            any(b.lock is not None and b.lock not in alive for b in ship.banks) or ship.target not in alive
        if p.split_key is None or stale or obs.tick - p.split_since >= ENGAGE_SETTLE * tpc:
            out.append(p._cmd(SplitFire, ship, banks=tuple(d.banks.items()), tubes=tuple(d.tubes.items()),
                              primary=d.primary))
            p.split_key = d.key()
            p.count("splits")
            p.note(obs, "split", d.words(lambda t: label(obs, t)))
    fired = False
    split_said = p.step_kind == "split" and p.step_tick == obs.tick    # the new split is the news this moment
    for t, idx in d.banks.items():
        c = obs.contact(t)
        if c is None or not c.visible:
            continue
        dist = c.distance_to(ship.x, ship.y)
        if dist > ship.cls.banks_range:
            continue
        ready = tuple(i for i in idx if bank_ready(ship, ship.banks[i]) and bank_bears_point(ship, ship.banks[i], c.x, c.y))
        if ready:
            out.append(p._cmd(FirePhasers, ship, banks=ready, target=t, spread=10.0 if dist < ship.cls.banks_range * 0.5 else 20.0))
            p.count("phasers")
            fired = True
            if p.step_kind not in ("split", "salvo") or obs.tick - p.step_tick > tpc:
                p.note(obs, "phasers", f"Phaser{'s' * (len(ready) > 1)} {runs(ready)} on {label(obs, t)}")
    for t, idx in d.tubes.items():
        c = obs.contact(t)
        if c is None or not c.visible or obs.tick - p.salvo_at.get(t, -10 ** 9) < ENGAGE_SALVO_GAP * tpc:
            continue
        lo, hi = torpedo_reach(obs, ship, c)
        dist = c.distance_to(ship.x, ship.y)
        if hi <= 0 or not lo * 1.05 <= dist <= hi * 0.6:
            continue
        usable = [i for i in idx if ship.tubes[i].intact and ship.tubes[i].enabled]
        loaded = [i for i in usable if ship.tubes[i].loaded is not None]
        if not loaded or len(loaded) < len(usable) or obs.torpedo_pressure(t) > 25:
            continue       # a full salvo, and not onto torpedoes already on their way
        bears = tuple(i for i in loaded if not obs.rules.tube_arcs or in_mount_arc(
            ship, ship.tubes[i].mount.arc_center, ship.tubes[i].mount.arc_width, bearing(c.x - ship.x, c.y - ship.y)))
        if not bears:
            continue
        out.append(p._cmd(FireTorpedoes, ship, tubes=bears, target=t))
        p.salvo_at[t] = obs.tick
        p.count("salvos")
        p.count("rounds", len(bears))
        fired = True
        if not split_said:
            p.note(obs, "salvo", f"Tube{'s' * (len(bears) > 1)} {runs(bears)} at {label(obs, t)}")
    if not fired and (obs.tick - p.step_tick > 2 * tpc or p.step_kind in ("", "hunt")):
        near = obs.contact(d.primary)
        if near is not None:
            p.note(obs, *_waiting(obs, ship, near.distance_to(ship.x, ship.y), label(obs, d.primary)))
    return out


PLANNERS: dict[str, Plan] = {"disable": plan_disable, "destroy": plan_disable, "capture": plan_capture, "hunt": plan_hunt,
                             "strike": plan_strike, "engage": plan_engage}


__all__ = [
    "PLANNERS", "Planner", "baitable", "boarding_ready", "clear_to_finish", "disabled", "group_state", "label", "open_shields", "plan_capture", "plan_disable",
    "plan_engage", "plan_hunt", "plan_strike",
    "hot_around", "progress", "safe_to_board", "summary", "weakened",
]
