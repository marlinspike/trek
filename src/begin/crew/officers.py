"""Officer delegation: bridge stations the captain hands to named officers.

The player's ship has four stations. Each is either run by the captain
(the default) or delegated to its officer with `delegate <station>`
(a `DelegateStation` command, so delegation is recorded and replays).

`Crew` is an ordinary controller: every officer whose station is delegated
runs an `OfficerBrain` (the AI captain's decision layers, with the officer's
personality) and only that station's commands get through. They are issued
with OFFICER authority, so anything the captain orders holds its channel
against the officer for a while, then the officer carries on.

Officers never retreat, surrender or self-destruct on their own, and they
never change the captain's chosen target: they pick one only when the
captain has none.

`conn <officer>` (or "Seven, take the bridge") gives one officer the whole
bridge [E]: a single brain with that officer's personality runs every
delegated station, and Spock or Seven will also hunt cloaked ships with
their tachyon detector. The captain's orders still win, as above.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Iterable

from ..ai.captain import AI_KNIFE_FIGHT_RANGE, AICaptain
from ..ai.personality import Personality
from ..content.schema import ContentDB, FireHabit
from ..core.rng import Rng
from ..sim.allies import AllyStanding
from ..sim.away import TASKS
from ..sim.collective import ADVANCES, CODE_AT, TUNE_BLOCKS_BEAMING
from ..sim.commands import (
    Authority, Command, ConfigureAutoload, Remodulate, SetDuty, ControlProbe, DeflectorPulse, Dock, EndObjective, EngineBoost, Evasive, FireAtPoint, FirePhasers,
    FireSpecialRound, FireTorpedoes, LaunchProbe, LoadTubes, LockWeapons, SplitFire, Pursue, ReinforceShield, Scan, SelectTarget, SetBanks, SetCloak,
    SetFireMode, SetHelm, Hide, RunSilent, SetObjective, SetPhaserSpread, SetPointDefense, SetRepairPriority, SetShields, SetTubes, StartProject, TurnMounts,
    offensive_fire,
)
from ..sim.objectives import attacking
from ..sim.observation import ContactView, Observation
from ..sim.ship import HULL, HelmMode, Kind, RepairTarget, Ship
from ..sim.systems.ordnance import suggested_prox
from .characters import STATIONS, OfficerProfile
from .helm import HelmPlan, incoming, plan_helm, standoff_range, support_range, threatened
from .objectives import boarding_ready
from .objectives import Planner, label, progress

STATION_COMMANDS: dict[str, tuple[type[Command], ...]] = {
    "helm": (SetHelm, Pursue, Evasive, Dock, RunSilent, Hide),
    "tactical": (SelectTarget, LockWeapons, SplitFire, TurnMounts, FirePhasers, SetPhaserSpread, SetBanks, FireTorpedoes, FireAtPoint,
                 ConfigureAutoload, LoadTubes, SetTubes, LaunchProbe, ControlProbe, SetFireMode, SetPointDefense,
                 FireSpecialRound, Remodulate),
    "engineering": (SetShields, ReinforceShield, SetRepairPriority, SetCloak, EngineBoost),
    "science": (Scan, StartProject, DeflectorPulse, SetObjective, EndObjective, SetDuty),
}   # (Countermeasure and AwayTeam stay the captain's: who goes across, and when to vent a section)

OUTNUMBERED_RANGE = 15000.0   # hostile ships this close count against us when the officer judges the odds
TEMPERED_AGGRESSION = 0.55
OUTNUMBERED_DOCK = 0.3        # damage at which an outnumbered officer takes her in to a friendly base    # the boldest an officer flies when outnumbered or badly hurt [E]
APPROACH_SLACK = 3000.0   # beyond the supporting range by more than this, the helm just closes
EVASIVE_SETTLE = 2.0      # cycles clear of torpedoes before evasive manoeuvres return to the captain's course
HULL_URGENT = 0.5         # below this share of the hull, patching it comes before spreading the work
REMODULATE_AT = 0.55      # the hive's grip on our phaser frequency at which an officer changes it [E]
HIVE_SCAN_CYCLES = 4.0    # between the science officer's harmonic scans [E]

STATION_NAMES = {"helm": "Helm", "tactical": "Tactical", "engineering": "Engineering", "science": "Science"}


def station_of(cmd: Command) -> str | None:
    """The bridge station a command belongs to; None for the captain's own decisions (destruct, beam, orders)."""
    if isinstance(cmd, LaunchProbe) and cmd.sensor:
        return "science"            # [E] sensor probes to search the gas: Seven's work, not a weapon
    for station, kinds in STATION_COMMANDS.items():
        if isinstance(cmd, kinds):
            return station
    return None


RANGE_AIM_MARGIN = 1.2   # [E] × her phaser reach: outside this she can't answer us, and we aim to keep it so


def range_aim(obs: Observation, ship: Ship, c: ContactView | None) -> str | None:
    """[E] The system to take from a ship still outside her phaser reach: her engines first when she is as fast
    as we are (so she can never close), then her weapons (so she arrives with nothing to fight with). None when
    she is already close, unidentified, a hive ship, or has neither left to take."""
    from .objectives import disabled

    if c is None or c.cls is None or not c.visible or obs.is_hive(c.id) or not ship.tubes:
        return None
    if c.distance_to(ship.x, ship.y) <= c.cls.banks_range * RANGE_AIM_MARGIN:
        return None
    if c.cls.max_warp >= ship.max_attainable_warp * 0.95 and not disabled(c, "propulsion", obs):
        return "propulsion"
    if not disabled(c, "weapons", obs):
        return "weapons"
    return None


CLOSING_REACH = 3.0      # [E] × her phaser reach: a ship this near, nearer than our target, is dealt with first


def armed(obs: Observation, c: ContactView) -> bool:
    """A ship that can still hurt us at close range: visible, identified, not a base or hive, weapons not out."""
    from .objectives import disabled

    return (c.visible and c.cls is not None and not c.cls.is_base and not obs.is_hive(c.id)
            and not disabled(c, "weapons", obs))


def nearest_armed(obs: Observation, ship: Ship) -> ContactView | None:
    near = [c for c in obs.hostile_contacts() if armed(obs, c)]
    return min(near, key=lambda c: c.distance_to(ship.x, ship.y)) if near else None


def closing_threat(obs: Observation, ship: Ship, current: ContactView) -> ContactView | None:
    """[E] The armed ship coming into her phaser reach of us, when she is nearer than the one we are on by a
    good margin: the one to cripple first."""
    c = nearest_armed(obs, ship)
    if c is None or c.id == current.id or c.cls is None:
        return None
    d = c.distance_to(ship.x, ship.y)
    if d > c.cls.banks_range * CLOSING_REACH or d > current.distance_to(ship.x, ship.y) * 0.7:
        return None
    return c


@dataclass
class OfficerBrain(AICaptain):
    """The AI captain's judgement, working one station on the captain's behalf."""

    station: str = "helm"              # or "bridge": every station, for the officer with the conn
    sprints: bool = False              # our officers hold the range; they don't run a kiting ship down
    title: str = ""
    officer_id: str = ""
    own_aim: str | None = None             # the subsystem this officer chose to aim at (never the captain's) [E]
    own_pick: int | None = None            # the ship this officer chose to target (never the captain's) [E]
    last_scan: dict[int, int] = field(default_factory=dict)
    last_repair_check: int = -999
    helm_plan: HelmPlan | None = None      # what the officer at the helm is doing, for reports and the display
    seen_threats: frozenset[int] = frozenset()

    def _habit(self) -> FireHabit | None:
        """[E] Our officers fire as the Enterprise's bridge does (doctrine `bridge_fire`), not as an escort would."""
        return self.personality.doctrine.bridge_fire

    def think(self, obs: Observation) -> Iterable[Command]:
        out = list(super().think(obs))
        if self.station in ("helm", "bridge") and obs.tick != self.last_tactics:
            # a fresh torpedo launch can't wait for the next tactical beat: the helm answers it at once
            ship = obs.own(self.ship_id)
            now = frozenset(t.id for t in incoming(obs, ship)) if ship is not None else frozenset()
            if now - self.seen_threats and ship is not None and ship.alive:
                c = obs.contact(self.target) if self.target is not None else None
                helm = self._maneuver(obs, ship, c, obs.ally_order(ship.id))
                if helm is not None:
                    out.append(helm)
            self.seen_threats = now
        return out

    def _cmd(self, cls: type[Command], ship: Ship, **kw: object) -> Command:
        return cls(ship_id=ship.id, issuer=Authority.OFFICER, source=self.title or self.station, **kw)  # type: ignore[arg-type]

    def outnumbered(self, obs: Observation, ship: Ship) -> bool:
        near = [c for c in obs.hostile_contacts() if c.visible and c.cls is not None and not c.cls.is_base
                and c.distance_to(ship.x, ship.y) < OUTNUMBERED_RANGE]
        friends = [s for s in obs.own_ships() if not s.cls.is_base and math.hypot(s.x - ship.x, s.y - ship.y) < OUTNUMBERED_RANGE]
        return len(near) > len(friends)

    def dock_threshold(self, obs: Observation, ship: Ship) -> float:
        """Outnumbered, the officer takes her in to the base sooner."""
        return OUTNUMBERED_DOCK if self.outnumbered(obs, ship) else super().dock_threshold(obs, ship)

    def helm_aggression(self, obs: Observation, ship: Ship) -> float:
        """An officer at the helm weighs the odds [E]: however bold (Worf), they weave and close with care
        when outnumbered or when the hull is going, instead of charging in."""
        aggr = self.personality.aggression
        hull = ship.structure / max(1.0, ship.structure_max)
        if hull < 0.6 or self.outnumbered(obs, ship):
            return min(aggr, TEMPERED_AGGRESSION)
        return aggr

    def _strategy(self, obs: Observation, ship: Ship) -> list[Command]:
        """Pick a target only when the captain has none; never retreat, surrender or self-destruct."""
        out: list[Command] = []
        self.retreating = False
        if self.station in ("helm", "bridge"):
            # [E] the officer flying the ship takes her to a friendly base for repairs when she is badly hurt
            self._plan_repairs(obs, ship, self.damage_ratio(ship), obs.ally_order(ship.id), out)
        captains = obs.contact(ship.target) if ship.target is not None else None
        if captains is not None and self.station in ("tactical", "bridge") and ship.target == self.own_pick:
            near = closing_threat(obs, ship, captains)
            if near is not None:
                # [E] our own pick, while another ship comes in close: deal with her before she reaches her range
                captains = near
                self.own_pick = near.id
                self.own_aim = range_aim(obs, ship, near)
                out.append(self._cmd(SelectTarget, ship, target=near.id, subsystem=self.own_aim))
        if captains is not None:
            best = captains
            relay = self._relay_aim(obs, best) if self.station in ("tactical", "bridge") else None
            mine = ship.target_subsystem in (None, self.own_aim) or ship.aim_by_officer
            if relay is not None and ship.target_subsystem != relay and mine:
                # [E] a found relay, or the tractor holding us, beats whatever system the officer picked (never
                # one the captain named)
                self.own_aim = relay
                out.append(self._cmd(SelectTarget, ship, target=best.id, subsystem=relay))
            elif relay != "tractor" and ship.target_subsystem == "tractor" and mine:
                self.own_aim = relay                 # the beam is cut: back to the relay, or the whole ship
                out.append(self._cmd(SelectTarget, ship, target=best.id, subsystem=relay))
            elif relay is None and mine and self.station in ("tactical", "bridge"):
                far = range_aim(obs, ship, best)
                if far is not None and far != ship.target_subsystem:
                    # [E] she is still outside her phasers: cripple her before she gets there
                    self.own_aim = far
                    out.append(self._cmd(SelectTarget, ship, target=best.id, subsystem=far))
        else:
            best, best_score = None, 0.0
            probed, focused = self._scoring_sets(obs, ship)
            for c in obs.hostile_contacts():
                s = self._score(obs, ship, c, probed, focused)
                if s > best_score:
                    best, best_score = c, s
            if best is not None and self.station in ("tactical", "bridge"):
                self.own_aim = (self._relay_aim(obs, best) or range_aim(obs, ship, best)
                                or self._subsystem_choice(obs, ship, best))
                self.own_pick = best.id
                out.append(self._cmd(SelectTarget, ship, target=best.id, subsystem=self.own_aim))
        self.target = best.id if best is not None else None
        if (self.station in ("tactical", "bridge") and best is not None and best.cls is not None and ship.tubes
                and self.autoload_set_for != best.id):
            spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo)
            if spec is not None:
                prox = suggested_prox(spec, best.cls.max_warp, obs.rules)
                out.append(self._cmd(ConfigureAutoload, ship, weapon="tube", prox=prox))
                self.autoload_set_for = best.id
        return out

    def _maneuver(self, obs: Observation, ship: Ship, c: ContactView | None,
                  st: AllyStanding | None = None) -> Command | None:
        """Fly for the captain [E]: dodge torpedoes, and when a shipmate is working an objective, set up their
        torpedo shot. Otherwise the captain's usual helm. Remembers what it is doing, for reports."""
        if self.station not in ("helm", "bridge"):
            return super()._maneuver(obs, ship, c, st)
        before = self.helm_plan
        cmd, plan = self._fly(obs, ship, c, st)
        if plan is None:
            d = c.distance_to(ship.x, ship.y) if c is not None else 0.0
            reason = ("hold" if c is None else "fight" if d < ship.cls.banks_range * AI_KNIFE_FIGHT_RANGE
                      else "approach")
            plan = HelmPlan(ship.desired_course, ship.desired_warp, reason, 0, 0, 0.0, d)
            if isinstance(cmd, SetHelm):
                plan = replace(plan, course=plan.course if cmd.course is None else cmd.course,
                               warp=plan.warp if cmd.warp is None else cmd.warp)
        keep = before is not None and before.reason == plan.reason
        self.helm_plan = replace(plan, since=before.since if keep and before is not None else obs.tick)
        return cmd

    def _fly(self, obs: Observation, ship: Ship, c: ContactView | None,
             st: AllyStanding | None) -> tuple[Command | None, HelmPlan | None]:
        if ship.cls.is_base or not ship.can_move() or ship.docked_to is not None or self.last_stand or self.retreating:
            return super()._maneuver(obs, ship, c, st), None
        want = None
        if attacking(ship.objectives) and c is not None and c.visible:
            want = support_range(obs, ship, c)
            if want is not None and c.distance_to(ship.x, ship.y) > want + APPROACH_SLACK and not _cannot_run(obs, c) \
                    and not boarding_ready(obs, ship, c):
                want = None   # still on the way in: the captain's approach (weaving at combat speed) is fine
            # [E] but a ship that can't run, or one ready to be boarded, is closed on directly: weaving at her,
            # she limps out of reach forever
        if want is None and c is not None and c.visible:      # [E] no objective: fight her at our range
            near = nearest_armed(obs, ship)
            if near is not None and near.distance_to(ship.x, ship.y) < c.distance_to(ship.x, ship.y):
                c = near            # and keep off whichever armed ship is nearest, not only the one we are on
            want = standoff_range(obs, ship, c)
            if want is not None and c.distance_to(ship.x, ship.y) > want + APPROACH_SLACK:
                want = None   # still far off: the captain's approach brings us to her
        threats = incoming(obs, ship)
        if want is None:
            # the captain's usual helm, unless it would fly into a torpedo
            if not threatened(obs, ship, threats):
                return super()._maneuver(obs, ship, c, st), None
            if c is not None:
                want = c.distance_to(ship.x, ship.y)   # dodge, and keep the fight where it is
        plan = plan_helm(obs, ship, c, want, self.combat_speed(ship, obs))
        if plan is None:
            return super()._maneuver(obs, ship, c, st), None
        return self._helm(obs, ship, plan.course, plan.warp), plan

    def _tactics(self, obs: Observation, ship: Ship) -> list[Command]:
        out = super()._tactics(obs, ship)
        if self.station in ("science", "bridge"):
            out.extend(self._science(obs, ship))
        if self.station in ("engineering", "bridge"):
            out.extend(self._engineering(obs, ship))
        if self.station in ("science", "bridge"):
            out.extend(self._collaborate(obs, ship))     # [E] the science officer hunts cloaked ships too
        return out

    def _collaborate(self, obs: Observation, ship: Ship, target: int | None = None,
                     anyone: bool = False) -> list[Command]:
        """In command, an officer uses the projects they know: Spock and Seven hunt cloaked ships with
        the deflector pulse when one is ahead and close, else with the tachyon detector torpedo.

        `target` hunts that one ship (the captain asked for it by name), cloaked or merely lost; `anyone`
        lets an officer who isn't part of the collaboration run it (the captain gave them the order)."""
        from ..core.angles import ang_dist, bearing
        from ..sim.projects import PROJECTS, project_loaded, spread_points, stalks
        from .collaborations import COLLABORATIONS

        if target is not None:
            found = obs.contact(target)
            cloaked = [found] if found is not None and not found.visible else []
        else:
            cloaked = [c for c in obs.hostile_contacts() if c.cloaked_hint]
        if not cloaked:
            return [] if target is not None else self._ready_detectors(obs, ship, anyone)
        c = min(cloaked, key=lambda c: c.distance_to(ship.x, ship.y))
        d = c.distance_to(ship.x, ship.y)
        rules = obs.rules
        out: list[Command] = []
        for collab in COLLABORATIONS:
            proj = PROJECTS.get(collab.project)
            if proj is None or (self.officer_id not in collab.officers and not anyone):
                continue
            if proj.id == "deflector":
                if not ship.deflector_ready:
                    if proj.id not in ship.projects:
                        out.append(self._cmd(StartProject, ship, project=proj.id))
                    continue
                ahead = ang_dist(bearing(c.x - ship.x, c.y - ship.y), ship.course) <= rules.deflector_pulse_arc / 2
                if (ahead and d <= rules.deflector_pulse_range * 0.9 and ship.deflector_cooldown <= 0
                        and ship.battery_charge() >= rules.deflector_pulse_energy):
                    return [self._cmd(DeflectorPulse, ship)]
                continue
            spec = obs.content.torpedoes.get(proj.ordnance) if proj.ordnance else None
            if spec is None or spec.reveal_radius <= 0:
                continue
            if project_loaded(ship, proj) is not None:
                reach = spec.velocity * rules.units_per_warp * (spec.arm_time + spec.max_time_fuse)
                if d <= reach * 0.9:
                    # the contact's position is already dead-reckoned along its last heading where the computer can;
                    # [E] every round we hold goes, fanned around it to each side of her track (she may have turned)
                    n = sum(1 for x in ship.tubes if x.loaded is not None and x.loaded.ordnance == proj.ordnance)
                    return [self._cmd(FireSpecialRound, ship, ordnance=proj.ordnance, x=x, y=y)
                            for x, y in spread_points(c.x, c.y, c.course, n, spec.reveal_radius,
                                                      (ship.x, ship.y) if stalks(obs.content, c.cls) else None)
                            if math.hypot(x - ship.x, y - ship.y) <= reach]
            elif proj.id not in ship.projects:
                out.append(self._cmd(StartProject, ship, project=proj.id))
        return out

    def _ready_detectors(self, obs: Observation, ship: Ship, anyone: bool) -> list[Command]:
        """[E] Seven knows the Romulans: once a ship of a navy that stalks under the cloak is identified, the
        detectors are built before she vanishes, not after (a build takes twenty seconds; a duel, often forty)."""
        from ..sim.projects import PROJECTS, project_loaded, stalks
        from .collaborations import COLLABORATIONS

        if not any(c.visible and c.identified and c.cls is not None and c.cls.can_cloak and stalks(obs.content, c.cls)
                   for c in obs.hostile_contacts()):
            return []
        for collab in COLLABORATIONS:
            proj = PROJECTS.get(collab.project)
            if proj is None or proj.id != "tachyon" or (self.officer_id not in collab.officers and not anyone):
                continue
            if project_loaded(ship, proj) is None and proj.id not in ship.projects:
                return [self._cmd(StartProject, ship, project=proj.id)]
        return []

    def _science(self, obs: Observation, ship: Ship) -> list[Command]:
        """Keep a fresh scan of the target, then work through the other contacts, nearest first."""
        tpc = obs.rules.ticks_per_cycle
        if any(obs.tick - t < 3 * tpc for t in self.last_scan.values()):
            return []  # one scan at a time
        reach = ship.sensor_range() * obs.rules.scan_range_fraction
        candidates = []
        for c in obs.hostile_contacts():
            if not c.visible:
                continue
            d = c.distance_to(ship.x, ship.y)
            if d > reach:
                continue
            age = obs.tick - c.scan.tick if c.scan is not None else 10 ** 9
            stale = 20 * tpc if c.id == self.target else 60 * tpc
            if age > stale:
                candidates.append((c.id != self.target, d, c.id))
        if not candidates:
            return []
        _, _, cid = min(candidates)
        self.last_scan[cid] = obs.tick
        return [self._cmd(Scan, ship, target=cid)]

    def _engineering(self, obs: Observation, ship: Ship) -> list[Command]:
        """Point the repair crews at whatever matters most right now."""
        tpc = obs.rules.ticks_per_cycle
        if obs.tick - self.last_repair_check < 2 * tpc:
            return []
        self.last_repair_check = obs.tick
        want = repair_priority(ship, obs)
        if want != ship.repair_priority:
            return [self._cmd(SetRepairPriority, ship, kind=want)]
        return []


def repair_priority(ship: Ship, obs: Observation) -> RepairTarget | None:
    """Engines if we can't move, then the shield facing the target, weapons, power, then a badly holed hull;
    else spread the work."""
    def hurt(subs: Iterable[object]) -> bool:
        return any(getattr(s, "damage", 0) > 0 and not getattr(s, "destroyed", False) for s in subs)

    if not ship.cls.is_base and not ship.can_move() and hurt(ship.drives):
        return Kind.DRIVE
    c = obs.contact(ship.target) if ship.target is not None else None
    if c is not None and ship.shields:
        from ..core.angles import bearing, norm360

        rel = norm360(bearing(c.x - ship.x, c.y - ship.y) - ship.course)
        sh = ship.shield_for_bearing(rel)
        if sh is not None and sh.damage > 20 and not sh.destroyed:
            return Kind.SHIELD
    if hurt(ship.banks) or hurt(ship.tubes):
        banks = sum(b.damage for b in ship.banks if not b.destroyed)
        tubes = sum(t.damage for t in ship.tubes if not t.destroyed)
        return Kind.PHASER if banks >= tubes else Kind.TUBE
    if hurt(ship.reactors) or hurt(ship.batteries):
        return Kind.REACTOR
    if ship.structure < ship.structure_max * HULL_URGENT:
        return HULL
    return None


def _harmonics_wanted(obs: Observation, ship: Ship, hives: list[ContactView]) -> bool:
    """[E] Seven has cracked a hive ship's shield harmonics and no harmonic round is loaded or being made."""
    if "harmonic" in ship.projects or not any(t.intact for t in ship.tubes):
        return False
    if any(t.loaded is not None and t.loaded.ordnance == "harmonic" for t in ship.tubes):
        return False
    return any(obs.insight().has_code(c.id) and obs.dormant(c.id) <= 0 for c in hives)


def unfitted(obs: Observation, ship: Ship) -> list[str]:
    """Seven's advancements [E] our side has earned that this ship hasn't brought online (or begun to) against the
    hive ships in sight; empty when there are none to fight."""
    if not any(c.visible and obs.is_hive(c.id) for c in obs.hostile_contacts()):
        return []
    have = obs.insight().advances
    return [a for a in ADVANCES if a in have and a not in ship.borg_tech and a not in ship.projects]


def _system(sid: str) -> str:
    """'battery8' -> 'battery 8'."""
    stem = sid.rstrip("0123456789")
    return f"{stem} {sid[len(stem):]}" if stem != sid else sid


@dataclass
class Activity:
    """What one officer is doing right now, for the activity panel, the map and their callouts."""

    officer_id: str
    role: str                     # "conn", "helm", or the objective ("disable shields on Wraith")
    doing: str                    # the current step, in plain words
    kind: str = ""                # a short key for the step: evade, close, hold, salvo, bait, phasers...
    since: int = 0                # tick the step started
    progress: str = ""            # how the job stands
    plan: HelmPlan | None = None  # the helm's chosen course, for the map
    target: int | None = None
    aim: tuple[float, float, float, int] | None = None   # the last salvo's burst point and spread
    gauge: float | None = None    # 0..1: how far a long job has got, drawn as a bar beside `progress` [E]


@dataclass
class Crew:
    """The player's bridge officers, run as one controller."""

    ship_id: int
    side: int
    content: ContentDB
    officers: dict[str, OfficerProfile]     # station -> officer
    rng: Rng
    period: int = 1
    phase: int = 0
    brains: dict[str, OfficerBrain] = field(default_factory=dict)
    planners: dict[str, Planner] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)     # ships we have known, by name, for reports
    evasive_plan: HelmPlan | None = None    # the helm's last move under evasive manoeuvres, for the HUD
    evasive_seen: frozenset[int] = frozenset()
    evasive_at: int = -10**9                # tick of the last dodge
    roster: dict[str, OfficerProfile] = field(default_factory=dict)    # everyone aboard, by id (the bench too) [E]
    regulars: dict[str, OfficerProfile] = field(default_factory=dict)  # who runs each station when all are aboard
    covering: list[tuple[str, OfficerProfile, OfficerProfile | None]] = field(default_factory=list)
    hive_at: int = -10 ** 9                 # tick of the last hive-duty action
    # ^ stand-ins who have just taken a station (station, who, for whom), for the bridge to announce

    def __post_init__(self) -> None:
        for o in self.officers.values():
            self.roster.setdefault(o.id, o)
        self.regulars = dict(self.officers)

    def officer(self, station: str) -> OfficerProfile | None:
        return self.officers.get(station)

    def everyone(self) -> list[OfficerProfile]:
        """The station officers first, then the rest of the roster (Sulu, Chekov, the Doctor)."""
        return list(dict.fromkeys([*self.officers.values(), *self.roster.values()]))

    def present(self, ship: Ship | None) -> list[OfficerProfile]:
        """Who is aboard and fit for duty: not on an away team, not in sickbay."""
        out = self.everyone()
        if ship is None:
            return out
        gone = ship.away | ship.wounded
        return [o for o in out if o.id not in gone]

    def absent(self, ship: Ship | None, o: OfficerProfile) -> str:
        """Why an officer can't answer: "away" (on an away team), "sickbay" (hurt), or "" (here)."""
        if ship is None:
            return ""
        return "away" if o.id in ship.away else "sickbay" if o.id in ship.wounded else ""

    def cover(self, ship: Ship) -> None:
        """Fill each station whose officer is away or hurt with whoever covers it [E]: Spock takes science for Seven,
        Chekov the helm Spock leaves, Sulu tactical for Worf. Back aboard, the regulars take their stations again."""
        gone = ship.away | ship.wounded
        want = {st: o for st, o in self.regulars.items() if o.id not in gone}
        busy = {o.id for o in want.values()}

        def free(station: str) -> OfficerProfile | None:
            return next((o for o in self.roster.values() if station in o.covers and o.id not in gone
                         and o.id not in busy), None)

        for station in STATIONS:
            if station in want or station not in self.regulars:
                continue
            sub = free(station)
            if sub is None:
                # a regular who covers it (Spock) moves across, if someone (Chekov) can take his own station
                for st, o in list(want.items()):
                    if station in o.covers and self.regulars.get(st) is o:
                        busy.discard(o.id)
                        back = free(st)
                        busy.add(o.id)
                        if back is not None:
                            want[st] = back
                            busy.add(back.id)
                            sub = o
                            break
            if sub is not None:
                want[station] = sub
                busy.add(sub.id)
        want = {st: want[st] for st in STATIONS if st in want}
        if want == self.officers:
            return
        for station, o in want.items():
            if self.officers.get(station) is not o:
                self.covering.append((station, o, self.regulars.get(station)))
                self.brains.pop(station, None)
        for station in list(self.officers):
            if station not in want:
                self.brains.pop(station, None)
        self.officers = want

    def _scanner(self, ship: Ship, commander: OfficerProfile | None) -> str:
        """Who runs a routine scan: the officer with the conn, else the science officer (their skill counts
        against the Borg)."""
        if commander is not None and "science" in ship.delegated:
            return commander.id
        o = self.officers.get("science")
        return o.id if o is not None else ""

    def _hive_work(self, obs: Observation, ship: Ship) -> list[Command]:
        """The Borg duties [E]: the science officer's survey and shield tuning, and remodulating the phasers before
        the hive has learned them. A science officer running her own station takes the harmonic survey without
        being asked (Seven, or Spock in her place); a delegated tactical officer remodulates on his own."""
        hives = [c for c in obs.hostile_contacts() if c.visible and c.identified and obs.is_hive(c.id)]
        if not hives:
            return []
        tpc = obs.rules.ticks_per_cycle
        if obs.tick - self.hive_at < tpc:
            return []
        sci = self.officers.get("science")
        out: list[Command] = []

        def cmd(cls: type[Command], who: OfficerProfile | None, **kw: object) -> Command:
            return cls(ship_id=ship.id, issuer=Authority.OFFICER, source=who.title if who else "Science", **kw)  # type: ignore[arg-type]

        unsurveyed = [c for c in hives if (sv := obs.survey(c.id)) is None or sv.progress < CODE_AT]
        if "science" in ship.delegated and sci is not None and sci.id in ("seven", "spock") and sci.id not in ship.away:
            if not ship.duty and unsurveyed:
                out.append(cmd(SetDuty, sci, duty="harmonics", by=sci.id))
            elif ship.duty == "harmonics" and not unsurveyed and ship.shields:
                out.append(cmd(SetDuty, sci, duty="shields", by=sci.id))   # harmonics done: tune the shields
            offline = unfitted(obs, ship)
            if offline:                                 # her own advancements: she brings them online unasked
                out.append(cmd(StartProject, sci, project=offline[0]))
            elif _harmonics_wanted(obs, ship, hives):   # their harmonics are ours: rounds that pass their shields
                out.append(cmd(StartProject, sci, project="harmonic"))
        if ship.duty == "harmonics" and unsurveyed and obs.tick - self.hive_at >= HIVE_SCAN_CYCLES * tpc:
            reach = ship.sensor_range() * obs.rules.scan_range_fraction
            near = [c for c in unsurveyed if c.distance_to(ship.x, ship.y) <= reach]
            if near and obs.pending_scan(ship.id) is None:
                c = min(near, key=lambda c: (c.id != ship.target, c.distance_to(ship.x, ship.y)))
                out.append(cmd(Scan, self.find(ship.duty_by), target=c.id, by=ship.duty_by))
        tac = self.officers.get("tactical")
        watcher = (self.find(ship.duty_by) if ship.duty == "phasers" else
                   tac if "tactical" in ship.delegated else None)
        if watcher is not None and ship.remodulating <= 0 and ship.banks:
            grip = max((obs.adaptation(c.id, ship.id).get("phaser", 0.0) for c in hives), default=0.0)
            if grip >= REMODULATE_AT:
                out.append(cmd(Remodulate, watcher, by=watcher.id))
        if out:
            self.hive_at = obs.tick
        return out

    def find(self, name: str) -> OfficerProfile | None:
        """An officer by id, name, alias or station, or a unique prefix of one."""
        q = name.lower().strip(" ,:")
        if not q:
            return None
        everyone = self.everyone()
        for o in everyone:
            if q in (o.id, o.name.lower(), o.station, *o.aliases):
                return o
        hits = [o for o in everyone if any(a.startswith(q) for a in (o.id, o.name.lower(), *o.aliases))]
        return hits[0] if len(hits) == 1 else None

    def repair_officer(self, ship: Ship) -> OfficerProfile | None:
        """The officer directing the repair crews, if the captain handed them over ("auto": Spock, or the
        engineer when there is no Spock aboard)."""
        if not ship.repairs_by:
            return None
        if ship.repairs_by == "auto":
            return self.find("spock") or self.officer("engineering") or self.officer("science")
        return self.find(ship.repairs_by) or self.officer("engineering")

    def _repairs(self, obs: Observation, ship: Ship) -> list[Command]:
        """An officer the captain asked to manage repairs points the crews, whatever stations they run."""
        prof = self.repair_officer(ship)
        if prof is None or "engineering" in ship.delegated:
            return []          # nobody asked, or the engineering station already does it
        return self._brain("bridge", ship, prof)._engineering(obs, ship)

    def _evasive(self, obs: Observation, ship: Ship) -> list[Command]:
        """Evasive manoeuvres [E]: the helm keeps the captain's course and turns away from each torpedo that would
        hit, then comes back to it. With an officer flying the ship this is already part of their job."""
        if not ship.evasive or "helm" in ship.delegated or not ship.can_move():
            self.evasive_plan = None if not ship.evasive else self.evasive_plan
            return []
        tpc = obs.rules.ticks_per_cycle
        threats = incoming(obs, ship)
        ids = frozenset(t.id for t in threats)
        fresh = bool(ids - self.evasive_seen)
        self.evasive_seen = ids
        if threats and (fresh or obs.tick - self.evasive_at >= tpc) and threatened(obs, ship, threats):
            c = obs.contact(ship.target) if ship.target is not None else None
            if c is not None and not c.visible:
                c = None
            want = c.distance_to(ship.x, ship.y) if c is not None else None
            top = ship.evasive_resume[1] if ship.evasive_resume else ship.desired_warp
            plan = plan_helm(obs, ship, c, want, max(top, ship.max_attainable_warp))
            if plan is not None and plan.reason == "evade":
                self.evasive_at = obs.tick
                since = self.evasive_plan.since if self.evasive_plan and self.evasive_plan.reason == "evade" else obs.tick
                self.evasive_plan = replace(plan, since=since)
                return [SetHelm(ship_id=ship.id, course=plan.course, warp=plan.warp, issuer=Authority.OFFICER,
                                source="Helm")]
        if (self.evasive_plan is not None and self.evasive_plan.reason == "evade" and not threatened(obs, ship, threats)
                and obs.tick - self.evasive_at >= EVASIVE_SETTLE * tpc):
            # clear of them: back to the captain's order
            course, warp, mode, chase = ship.evasive_resume or (ship.desired_course, ship.desired_warp, None, None)
            self.evasive_plan = HelmPlan(course, warp, "hold", 0, 0, 0.0, 0.0, obs.tick)
            if mode in (HelmMode.PURSUE, HelmMode.ELUDE) and chase is not None and (obs.contact(chase) or obs.own(chase)) is not None:
                return [Pursue(ship_id=ship.id, target=chase, warp=warp, elude=mode == HelmMode.ELUDE,
                               keep=ship.helm_keep, issuer=Authority.OFFICER, source="Helm")]
            return [SetHelm(ship_id=ship.id, course=course, warp=warp, issuer=Authority.OFFICER, source="Helm")]
        if self.evasive_plan is None:
            course, warp = ship.evasive_resume[:2] if ship.evasive_resume else (ship.desired_course, ship.desired_warp)
            self.evasive_plan = HelmPlan(course, warp, "hold", 0, 0, 0.0, 0.0, obs.tick)
        return []

    def _objectives(self, obs: Observation, ship: Ship) -> list[Command]:
        """Officers working on what the captain asked of them, whether or not they run a station."""
        out: list[Command] = []
        attacking_ran = False
        ran: set[str] = set()
        for o in ship.objectives:
            prof = self.find(o.officer) if o.officer else self.officer("science")
            if prof is None or prof.id in ran:
                continue
            mine = [x for x in ship.objectives if (self.find(x.officer) if x.officer else self.officer("science")) is prof]
            attacks = bool(attacking(mine))
            if attacks and attacking_ran:
                continue  # one officer's attack at a time keeps the orders coherent; a hunt only looks, so it runs too
            attacking_ran = attacking_ran or attacks
            ran.add(prof.id)
            pl = self.planners.get(prof.id)
            if pl is None:
                pl = self.planners[prof.id] = Planner(prof.id, prof.title)
            out.extend(pl.think(obs, ship, self._brain("bridge", ship, prof)))
        return out

    def activity(self, obs: Observation) -> list[Activity]:
        """Every officer doing something the captain asked for: flying the ship, or working an objective."""
        ship = obs.own(self.ship_id)
        if ship is None or not ship.alive:
            return []
        out: list[Activity] = []
        commander = self.find(ship.conn) if ship.conn else None
        helm_brain = None
        if commander is not None and "helm" in ship.delegated:
            helm_brain, role, who = self.brains.get(f"bridge:{commander.id}"), "conn", commander.id
        elif "helm" in ship.delegated and "helm" in self.officers:
            helm_brain, role, who = self.brains.get("helm"), "helm", self.officers["helm"].id
        if ship.evasive and helm_brain is None and self.evasive_plan is not None:
            ev = self.evasive_plan
            who = self.officers["helm"].id if "helm" in self.officers else "helm"
            if ev.reason == "evade":
                n = "a torpedo" if ev.threats == 1 else f"{ev.threats} torpedoes"
                doing = f"Evading {n}, coming to {ev.course:.0f} warp {ev.warp:.0f}"
            else:
                doing = f"Holding course {ev.course:.0f} warp {ev.warp:.0f}, watching for torpedoes"
            out.append(Activity(who, "evasive", doing, "evade" if ev.reason == "evade" else "hold", ev.since,
                                "Any helm order from you ends it", plan=ev))
        if helm_brain is not None and helm_brain.helm_plan is not None:
            plan = helm_brain.helm_plan
            name = label(obs, helm_brain.target, self.names) if helm_brain.target is not None else "the enemy"
            out.append(Activity(who, role, plan.describe(name), plan.reason, plan.since, plan=plan,
                                target=helm_brain.target))
        for o in ship.objectives:
            prof = self.find(o.officer) if o.officer else self.officer("science")
            pl = self.planners.get(prof.id) if prof is not None else None
            if prof is None:
                continue
            role = o.describe({t: label(obs, t, self.names) for t in o.targets})
            out.append(Activity(prof.id, role[:1].upper() + role[1:],
                                pl.step if pl is not None and pl.step else "Planning",
                                pl.step_kind if pl is not None else "", pl.step_tick if pl is not None else 0,
                                progress(obs, o, self.names), target=ship.target,
                                aim=pl.aim if pl is not None else None))
        return out + self._hive_activity(obs, ship)

    def _hive_activity(self, obs: Observation, ship: Ship) -> list[Activity]:
        """The Borg work [E] in the activity panel: the officer on a hive duty with a gauge of how far it has got,
        and each away team out, with what they are doing over there."""
        out: list[Activity] = []
        who = self.find(ship.duty_by) if ship.duty_by else self.officer("science")
        hives = [c for c in obs.hostile_contacts() if c.identified and obs.is_hive(c.id)]
        if ship.duty == "harmonics" and who is not None:
            mine = [c for c in hives if c.visible]
            c = min(mine, key=lambda c: ((sv := obs.survey(c.id)) is not None and sv.progress >= CODE_AT,
                                         c.id != ship.target, c.distance_to(ship.x, ship.y)), default=None)
            if c is not None:
                sv = obs.survey(c.id)
                frac = min(1.0, (sv.progress if sv is not None else 0.0) / CODE_AT)
                found = obs.weak_point(c.id)
                doing = (f"Scanning the {label(obs, c.id, self.names)} for her shield harmonics" if frac < 1.0 else
                         f"The {label(obs, c.id, self.names)}'s harmonics are ours")
                note = f"relay in her {_system(found)}" if found else "her weak point at half way"
                out.append(Activity(who.id, "Harmonics", doing, "harmonics", 0, f"{frac * 100:.0f}%  ·  {note}",
                                    target=c.id, gauge=frac))
        elif ship.duty == "shields" and who is not None:
            note = "their transporters can't lock on" if ship.tuning >= TUNE_BLOCKS_BEAMING else "drones can still beam in"
            out.append(Activity(who.id, "Shield harmonics", "Tuning our shields against the hive's weapons", "tune", 0,
                                f"{ship.tuning * 100:.0f}%  ·  {note}", gauge=ship.tuning))
        elif ship.duty == "phasers" and who is not None:
            grip = max((obs.adaptation(c.id, ship.id).get("phaser", 0.0) for c in hives if c.visible), default=0.0)
            out.append(Activity(who.id, "Phaser frequencies", "Remodulating before the hive learns them", "remodulate", 0,
                                f"the hive has learned them {grip * 100:.0f}%", gauge=grip))
        for op in obs.away_ops():
            if op.mother != ship.id or not op.members:
                continue
            lead = self.find(op.members[0])
            if lead is None:
                continue
            name = label(obs, op.shuttle, self.names) if op.shuttle is not None else "the transporter"
            where = label(obs, op.target, self.names)
            doing = {"outbound": f"Crossing to the {where}", "aboard": TASKS[op.task][1][:1].upper() + TASKS[op.task][1][1:],
                     "return": "Coming home"}.get(op.phase, "")
            total = TASKS[op.task][0]
            prog = (f"{op.work:.0f} cycles to go" if op.phase == "aboard" else
                    "they've been noticed" if op.noticed else "")
            if op.shuttle is not None and op.phase != "return":
                prog = " · ".join(x for x in (prog, f"hail {name} to change their orders") if x)
            names = ", ".join(n for m in op.members if (o := self.find(m)) is not None for n in [o.name.split()[0]])
            out.append(Activity(lead.id, f"Away team · {names} · {name}", doing, "away", op.started, prog,
                                target=op.target, gauge=1.0 - op.work / total if op.phase == "aboard" else None))
        return out

    def move_to(self, ship_id: int) -> None:
        """The captain changed ships (`beam <ally>`): the officers come along and start fresh."""
        self.ship_id = ship_id
        self.brains.clear()
        self.planners.clear()

    def _brain(self, station: str, ship: Ship, prof: OfficerProfile | None = None) -> OfficerBrain:
        prof = prof or self.officers[station]
        key = f"bridge:{prof.id}" if station == "bridge" else station
        b = self.brains.get(key)
        if b is None:
            faction = self.content.factions[ship.faction]
            prng = self.rng.derive(f"{key}:{ship.id}")
            pers = Personality.roll(faction, prng, prof.personality)
            b = OfficerBrain(ship.id, ship.side, pers, prng, station=station, title=prof.title, officer_id=prof.id)
            self.brains[key] = b
        return b

    def think(self, obs: Observation) -> list[Command]:
        ship = obs.own(self.ship_id)
        if ship is None or not ship.alive or ship.crew <= 0:
            return []
        self.cover(ship)
        out = (self._objectives(obs, ship) + self._repairs(obs, ship) + self._evasive(obs, ship)
               + self._hive_work(obs, ship))
        if not ship.delegated:
            return out
        commander = self.find(ship.conn) if ship.conn else None
        routine: list[Command] = []
        if commander is not None:
            # one mind runs the ship; stations the captain took back stay the captain's
            routine = [c for c in self._brain("bridge", ship, commander).think(obs) if station_of(c) in ship.delegated]
        else:
            for station in STATIONS:
                if station not in ship.delegated or station not in self.officers:
                    continue
                routine.extend(c for c in self._brain(station, ship).think(obs) if station_of(c) == station)
        routine = [replace(c, by=self._scanner(ship, commander)) if isinstance(c, Scan) else c for c in routine]
        if attacking(ship.objectives):
            # an objective decides targets and offensive fire; it steers only when it has to
            steering = any(isinstance(c, (SetHelm, Pursue)) for c in out)
            # (probes too: Worf's attack probes used to finish off a ship Seven was only told to disable)
            routine = [c for c in routine
                       if not isinstance(c, (SelectTarget, LockWeapons, SplitFire, ConfigureAutoload, ControlProbe))
                       and not offensive_fire(c)
                       and not (steering and isinstance(c, (SetHelm, Pursue)))]
        return out + routine


def default_crew(officers: dict[str, OfficerProfile]) -> dict[str, OfficerProfile]:
    """Station -> officer: the first officer listed for each bridge station (the rest stand by)."""
    out: dict[str, OfficerProfile] = {}
    for o in officers.values():
        if o.station in STATIONS:
            out.setdefault(o.station, o)
    return out



def _cannot_run(obs: Observation, c: ContactView) -> bool:
    """[E] Our picture of her says her engines are out (sim/condition.py)."""
    from ..sim.condition import picture

    pic = picture(obs, c)
    return pic is not None and pic.engines_out


__all__ = [
    "unfitted",
    "Crew", "OfficerBrain", "STATION_COMMANDS", "STATION_NAMES", "default_crew", "repair_priority", "station_of",
]
