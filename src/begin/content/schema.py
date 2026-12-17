"""Typed content definitions loaded from TOML.

These are immutable descriptions of the universe (ship classes, ordnance,
factions). The simulation instantiates mutable state from them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ShapeRole = Literal["hull", "nacelle", "detail"]


@dataclass(frozen=True, slots=True)
class Shape:
    kind: Literal["poly", "ellipse"]
    role: ShapeRole
    points: tuple[tuple[float, float], ...] = ()
    center: tuple[float, float] = (0.0, 0.0)
    radii: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True, slots=True)
class MountDef:
    pos: tuple[float, float]
    arc_center: float
    arc_width: float


@dataclass(frozen=True, slots=True)
class HullDef:
    class_id: str
    length: float
    shapes: tuple[Shape, ...]
    bridge: tuple[float, float]
    core: tuple[float, float]
    nose: tuple[float, float]
    aft: tuple[float, float]
    nacelles: tuple[tuple[float, float], ...]
    banks: tuple[MountDef, ...]
    tubes: tuple[MountDef, ...]
    launchers: tuple[MountDef, ...]

    @property
    def scale(self) -> float:
        """World units per design unit."""
        return self.length / 100.0


@dataclass(frozen=True, slots=True)
class RepairRates:
    reactor: float
    battery: float
    phaser: float
    tube: float
    launcher: float
    drive: float
    shield: float
    transporter: float
    sensors: float
    cloak: float
    impulse: float
    tractor: float

    def rate(self, kind: str) -> float:
        return float(getattr(self, kind, 1.0))


@dataclass(frozen=True, slots=True)
class ShipClass:
    id: str
    name: str
    abbrev: str
    faction: str
    era: str
    torpedo: str
    probe: str
    crew: int
    mass: float
    max_warp: float
    w1accel: float
    decel: float
    warp_power_use: float
    w1turn: float
    destruct: float
    destruct_energy: float
    scanner_reflect: float
    scanner_range: float
    reactors: int
    reactor_output: float
    batteries: int
    battery_capacity: float
    banks: int
    banks_rate: float
    banks_charge: float
    banks_range: float
    tubes: int
    launchers: int
    drives: int
    warp_power: float
    warp_efficiency: float
    shields: int
    shield_strength: float
    shield_absorption: float
    shield_recharge: float
    shield_energy: float
    transporters: int
    beam_cap: int
    beam_range: float
    can_cloak: bool
    cloak_energy: float
    armour: float
    mass_capacity: float
    docked_repair_ratio: float
    life_support: int
    has_impulse: bool
    has_tractor: bool
    tractor_strength: float
    tractor_energy: float
    torps_carried: int
    probes_carried: int
    ship_names: tuple[str, ...]
    repair: RepairRates
    hull: HullDef
    sensor_scale: float = 1.0   # [E] the faction's sensor technology: × scanner_range
    craft: bool = False         # [E] a small craft (a shuttle): no combatant, so she never holds the field alone
    cloak_fire: bool = False    # [E] a cloak made to fire through (the Enterprise's refit): no lingering reveal
    story: bool = False         # [E] made for one story (the Enterprise's cloak refit): never offered in setups
    tractor_range: float = 0.0  # [E] her tractor's reach, if longer than the rules' (a Borg cube's); 0: the rules'

    @property
    def rated_sensor_range(self) -> float:
        return self.scanner_range * self.sensor_scale

    def tractor_reach(self, default: float) -> float:
        """How far her tractor beam reaches: her own reach if she has one, else the rules' `default`."""
        return self.tractor_range or default

    @property
    def is_base(self) -> bool:
        return self.max_warp <= 0.0

    @property
    def cruise_warp(self) -> float:
        """Warp at which an undamaged drive holds a steady temperature (Begin's 'cruise')."""
        return self.max_warp * self.warp_efficiency

    @property
    def display_name(self) -> str:
        return self.name


@dataclass(frozen=True, slots=True)
class TorpedoDef:
    id: str
    name: str
    velocity: float
    damage: float
    arm_time: float
    max_time_fuse: float
    max_prox: float
    homing: bool
    speed_variance: float
    warhead_type: int  # 0 antimatter, 1 shield-bore, 2 plasma (decays)
    charge_time: float
    load_energy: float
    # [E] special designs (custom_ordnance.toml): a burst that lights up cloaked ships instead of damaging
    reveal_radius: float = 0.0
    reveal_cycles: float = 0.0
    special: bool = False         # never offered as a normal load; made by a crew project
    blast_scale: float = 1.0      # [E] × the blast radius Begin's formula gives (the warhead is unchanged)

    @property
    def is_plasma(self) -> bool:
        return self.warhead_type == 2

    @property
    def is_shield_bore(self) -> bool:
        return self.warhead_type == 1

    @property
    def short(self) -> str:
        return self.id.upper()


@dataclass(frozen=True, slots=True)
class ProbeDef:
    id: str
    name: str
    velocity: float
    damage: float
    arm_time: float
    max_time_fuse: float
    max_prox: float
    homing: bool
    scan_range: float

    @property
    def is_data_probe(self) -> bool:
        return self.scan_range > 0.0


@dataclass(frozen=True, slots=True)
class Dogma:
    aggression: float
    bravery: float
    loyalty: float
    fanaticism: float
    boarding: float
    deviation: float


@dataclass(frozen=True, slots=True)
class CaptainModel:
    competence: float
    competence_dev: float
    discipline: float
    creativity: float
    deviation: float


@dataclass(frozen=True, slots=True)
class FireHabit:
    """How a navy's captains spend their torpedoes [E] (doctrines.toml `fire`). Ships carry a few dozen rounds, not
    thousands, so each navy fires by its temperament: early or late, small or large salvos, a reserve or none, and
    what makes them throw the discipline away.

    open: share of the torpedo envelope inside which they fire (high: early, from long range; low: they wait until
      a hit is likely).
    volley: share of the working tubes in an ordinary salvo.
    spacing: seconds between ordinary salvos (scaled by the captain's own discipline).
    reserve: share of the magazine kept back for a moment that counts: a ship weakened or opened up, or one close in.
    fury: how far anger throws the discipline away: an angry or headlong captain fires this much larger and sooner
      (1: every tube at every reload).
    desperate: hull share below which a captain fires everything they have left, as fast as the tubes load.
    opening: how readily they fire a full salvo, at once, through a shield that is down toward them.
    """

    open: float = 0.8
    volley: float = 1.0
    spacing: float = 0.0
    reserve: float = 0.0
    fury: float = 0.0
    desperate: float = 0.0
    opening: float = 1.0


@dataclass(frozen=True, slots=True)
class Doctrine:
    id: str
    weapon_bias: dict[str, float]
    focus_fire: float
    probe_use: float
    retreat_threshold_scale: float
    surrender_willingness: float
    point_defense: str
    cloak_ambush: float
    self_destruct: float
    prefers_disabling: bool
    styles: dict[str, float] = field(default_factory=dict)   # [E] signature tactics: chance a captain fights this way
    # [E] how readily a sting from beyond her reach, or a taunt, sends a captain in headlong. Underscored: the AI's
    # business, kept out of the remote catalogue (remote/schema.py skips such fields) so the protocol is unchanged
    _rage: float = 0.0

    # [E] how many cycles a cloaked captain waits close in for an opening before striking anyway (0: Begin's rule,
    # decloak once in torpedo reach). Underscored for the same reason as _rage
    _patience: float = 0.0

    # [E] how much a raider prefers an easy prize (a small or hurt ship) to the strongest one, and how soon a hurt one
    # breaks off rather than die for it. Underscored for the same reason as _rage
    _greed: float = 0.0

    # [E] 1: a navy that fights at range while the enemy is armed and closes for phasers only to finish her (Starfleet:
    # stand off, cripple, then close and board). Underscored for the same reason as _rage
    _standoff: float = 0.0

    # [E] × the enemy's phaser reach: where a captain keeping the face-off holds her (0: AI_STANDOFF_MARGIN).
    # Underscored for the same reason as _rage
    _faceoff: float = 0.0

    # [E] -1..1: what a friend in trouble means to this navy's captains: 1 they turn on whoever is hurting her (aid),
    # below 0 they leave her to it (abandon). Underscored for the same reason as _rage
    _aid: float = 0.0

    # [E] torpedo fire discipline (FireHabit); None keeps Begin's rule (every loaded tube when the pressure is low).
    # Underscored for the same reason as _rage
    _fire: FireHabit | None = None

    # [E] nebula gas (ai/nebula.py): how readily a captain goes into the gas after a ship lost there (below 0: his navy
    # never enters it, the hive), runs for it when beaten, and lies in wait in its fringe before a fight.
    # Underscored for the same reason as _rage
    _follow: float = 0.0
    _cover: float = 0.0
    _ambush: float = 0.0

    # [E] the fire discipline of the player's own bridge officers, where it differs from the navy's (the Enterprise's
    # crew and deep magazine: quicker, sharper, no reserve to hoard). None: the navy's
    _bridge_fire: FireHabit | None = None

    @property
    def fire(self) -> FireHabit | None:
        return self._fire

    @property
    def bridge_fire(self) -> FireHabit | None:
        return self._bridge_fire if self._bridge_fire is not None else self._fire

    @property
    def standoff(self) -> float:
        return self._standoff

    @property
    def faceoff(self) -> float:
        return self._faceoff

    @property
    def aid(self) -> float:
        return self._aid

    @property
    def greed(self) -> float:
        return self._greed

    @property
    def rage(self) -> float:
        return self._rage

    @property
    def follow(self) -> float:
        return self._follow

    @property
    def cover(self) -> float:
        return self._cover

    @property
    def ambush(self) -> float:
        return self._ambush

    @property
    def patience(self) -> float:
        return self._patience


@dataclass(frozen=True, slots=True)
class CollectiveRules:
    """How a hive fights [E] (sim/collective.py): what makes the Borg the Borg. A faction with one adapts to
    the weapons that hurt it, regenerates, beams drones through shields and assimilates crews.

    adapt: per weapon family ("phaser", "torpedo", "harmonic", "probe"), the damage that teaches the whole
      hive to shrug that weapon off; a new phaser frequency is learned faster each time (`relearn`).
    floor: the share of a fully adapted weapon's damage that still gets through.
    strike_*: a strike through an opening (her shield harmonics, or a facing whose shield is down or destroyed)
      aimed at one system: the gunners can see exactly where it is, so each hit has at least `strike_rolls` goes
      at it, lands `strike_accuracy` of them (the crew decks too) and does `strike_damage` × the harm. The drones
      mend what such a strike wrecks at `strike_repair` × their speed, and a drive or reactor it destroys sets her
      off `strike_chain` of the time, however whole her hull.
    """

    adapt: dict[str, float] = field(default_factory=dict)
    floor: float = 0.12
    relearn: float = 0.6
    regen_hull: float = 0.004        # share of the structure grown back per cycle
    regen_hurt: float = 0.25         # ... × this while under fire (hurt in the last `regen_quiet` cycles)
    regen_quiet: float = 6.0
    assimilate: float = 0.65         # chance a defender beaten in a boarding round becomes a drone
    takeover: float = 0.18           # per cycle, × the drones' share of the bodies aboard: a system is seized
    party: int = 14                  # drones in one beam-over
    beam_every: float = 9.0          # cycles between beam-overs
    sleep_cycles: float = 50.0       # how long the drones stay dormant when the vinculum relay fails
    chain: float = 0.3               # chance a destroyed drive or reactor sets off the ship (certain while dormant)
    tune_cut: float = 0.6            # most of their beam's damage our tuned shields can turn aside
    shift_after: float = 140.0       # damage our tuning turns aside before they shift their beam's frequency
    grace: int = 14                  # hits with stolen shield harmonics before they notice
    weak_kinds: tuple[str, ...] = ("battery", "transporter", "launcher", "tractor")   # where the relay can hide
    strike_rolls: int = 2            # goes at the aimed system each hit through an opening gets, at least
    strike_accuracy: float = 0.9     # ... and the share of them that land on it
    strike_damage: float = 2.0       # × the harm each one does to the system
    strike_repair: float = 0.3       # × the drones' repair speed on a system wrecked that way
    strike_chain: float = 0.08       # chance a drive or reactor destroyed that way sets her off, hull or no hull


@dataclass(frozen=True, slots=True)
class Faction:
    id: str
    name: str
    long_name: str
    command: str
    doctrine: Doctrine
    torpedoes: tuple[str, ...]
    probes: tuple[str, ...]
    officer_names: tuple[str, ...]
    captain_names: tuple[str, ...]
    dogma: Dogma
    computer_sophistication: float
    captains: CaptainModel
    sensor_scale: float = 1.0
    pd_discipline: float = 0.7
    # [E] how this race's weapons look on the map: beam colour, how beams are drawn, torpedo colour
    phaser_color: tuple[int, int, int] = (255, 170, 90)
    phaser_style: str = "beam"          # "beam" (a steady line) | "pulse" (a string of bolts)
    torpedo_color: tuple[int, int, int] = (255, 120, 80)
    torpedo_style: str = "photon"       # "photon" | "disruptor" | "plasma" | "pulse": the round's look in flight
    # [E] special helm and bridge orders this race's crews are drilled in, e.g. "evasive"
    orders: tuple[str, ...] = ()
    # [E] crew morale: spirits at the start of a battle (0..100), and how much damage and losses shake them
    morale_start: float = 75.0
    morale_steadiness: float = 1.0
    # [E] how a race's captains take watching their allies battered (sim/systems/disposition.py):
    # temper 0 = they are cowed, 1 = they are enraged; obstinacy = how hard they are to talk round at the start
    temper: float = 0.5
    obstinacy: float = 0.5
    temperament_dev: float = 0.2
    # [E] a hive (the Borg): adaptation, regeneration, drones and assimilation (sim/collective.py)
    collective: CollectiveRules | None = None
    # [E] chosen for random battles and patrols; False keeps a race for stories, presets and its own mode
    random: bool = True


@dataclass(slots=True)
class ContentDB:
    classes: dict[str, ShipClass] = field(default_factory=dict)
    torpedoes: dict[str, TorpedoDef] = field(default_factory=dict)
    probes: dict[str, ProbeDef] = field(default_factory=dict)
    factions: dict[str, Faction] = field(default_factory=dict)

    def classes_of(self, faction: str, include_bases: bool = True) -> list[ShipClass]:
        out = [c for c in self.classes.values() if c.faction == faction and not c.story]
        if not include_bases:
            out = [c for c in out if not c.is_base]
        return sorted(out, key=lambda c: c.mass)

    def compatible_torpedoes(self, cls: ShipClass) -> list[TorpedoDef]:
        """Torpedo types a class's tubes can load: its native type plus faction variants."""
        if cls.tubes == 0 or not cls.torpedo:
            return []
        native = self.torpedoes[cls.torpedo]
        out = [native]
        faction = self.factions[cls.faction]
        for tid in faction.torpedoes:
            t = self.torpedoes.get(tid)
            if t is None or t is native:
                continue
            # tubes built for plasma can't take antimatter casings and vice versa
            if t.is_plasma == native.is_plasma:
                out.append(t)
        return out

    def compatible_probes(self, cls: ShipClass) -> list[ProbeDef]:
        if cls.launchers == 0 or not cls.probe:
            return []
        native = self.probes[cls.probe]
        out = [native]
        for pid in self.factions[cls.faction].probes:
            p = self.probes.get(pid)
            if p is not None and p is not native:
                out.append(p)
        return out
