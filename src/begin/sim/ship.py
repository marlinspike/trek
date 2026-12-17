"""Mutable ship state: the ship and its subsystems.

Every subsystem shares the `Subsystem` contract — identity, hull location,
damage and repair progress — so damage, repair, scanning and the UI treat
them uniformly. Behaviour lives in `begin.sim.systems.*`, which operate on
these records inside the authoritative `World` step.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterator, Literal

from ..content.schema import MountDef, ShipClass
from ..core.angles import in_arc, norm360


class Kind(str, Enum):
    REACTOR = "reactor"
    BATTERY = "battery"
    DRIVE = "drive"
    IMPULSE = "impulse"
    SENSORS = "sensors"
    COMPUTER = "computer"
    SHIELD = "shield"
    PHASER = "phaser"
    TUBE = "tube"
    LAUNCHER = "launcher"
    TRANSPORTER = "transporter"
    TRACTOR = "tractor"
    CLOAK = "cloak"


# Begin's per-roll hit chances by class (sub_F820) [R]; computer is ours [E].
DAMAGE_WEIGHT: dict[Kind, float] = {
    Kind.SHIELD: 0.75, Kind.TUBE: 0.50, Kind.PHASER: 0.45, Kind.DRIVE: 0.40,
    Kind.REACTOR: 0.60, Kind.LAUNCHER: 0.20, Kind.BATTERY: 0.15, Kind.TRANSPORTER: 0.10,
    Kind.SENSORS: 0.10, Kind.CLOAK: 0.10, Kind.IMPULSE: 0.05, Kind.TRACTOR: 0.05,
    Kind.COMPUTER: 0.08,
}

# A repair priority is a kind of subsystem, or the hull itself [E].
HULL: Literal["hull"] = "hull"
RepairTarget = Kind | Literal["hull"]



def repair_words(p: RepairTarget | None, default: str = "all systems") -> str:
    """A repair priority in plain words: 'shield', 'hull', or the default when there is none."""
    return default if p is None else p.value if isinstance(p, Kind) else p


# Which repair-rate column of the class repairs each kind [R].
REPAIR_CLASS: dict[Kind, str] = {
    Kind.REACTOR: "reactor", Kind.BATTERY: "battery", Kind.DRIVE: "drive", Kind.IMPULSE: "impulse",
    Kind.SENSORS: "sensors", Kind.COMPUTER: "sensors", Kind.SHIELD: "shield", Kind.PHASER: "phaser",
    Kind.TUBE: "tube", Kind.LAUNCHER: "launcher", Kind.TRANSPORTER: "transporter",
    Kind.TRACTOR: "tractor", Kind.CLOAK: "cloak",
}

KIND_LABEL: dict[Kind, str] = {
    Kind.REACTOR: "Reactor", Kind.BATTERY: "Battery", Kind.DRIVE: "Warp drive",
    Kind.IMPULSE: "Impulse engine", Kind.SENSORS: "Sensors", Kind.COMPUTER: "Computer",
    Kind.SHIELD: "Shield", Kind.PHASER: "Phaser bank", Kind.TUBE: "Torpedo tube",
    Kind.LAUNCHER: "Probe launcher", Kind.TRANSPORTER: "Transporter", Kind.TRACTOR: "Tractor beam",
    Kind.CLOAK: "Cloaking device",
}

# Groups the player can target with subsystem fire.
TARGETABLE_GROUPS: dict[str, tuple[Kind, ...]] = {
    "propulsion": (Kind.DRIVE, Kind.IMPULSE),
    "weapons": (Kind.PHASER, Kind.TUBE, Kind.LAUNCHER),
    "phasers": (Kind.PHASER,),
    "torpedoes": (Kind.TUBE,),
    "shields": (Kind.SHIELD,),
    "power": (Kind.REACTOR, Kind.BATTERY),
    "sensors": (Kind.SENSORS, Kind.COMPUTER),
    "cloak": (Kind.CLOAK,),
    "tractor": (Kind.TRACTOR,),   # [E] cut a tractor beam that holds us
    "crew": (),          # life support and the crew decks: aimed hits kill crew, not machinery [E]
    "relay": (),         # a Borg ship's vinculum relay: whichever system carries it (sim/collective.py) [E]
}
CREW_DECKS = "crew"


@dataclass(slots=True, eq=False)
class Subsystem:
    sid: str
    kind: Kind
    index: int
    pos: tuple[float, float]  # hull design coordinates
    damage: int = 0
    repair_progress: float = 0.0
    aimed_hit: bool = False   # knocked about by aimed fire: slow to repair until whole again [E]
    struck: bool = False      # wrecked by a strike through a hive ship's open shields: slower still (sim/collective.py) [E]
    assimilated: bool = False  # seized by drones aboard: dead to us until they are driven out [E] (sim/collective.py)

    @property
    def health(self) -> float:
        return (100 - self.damage) / 100.0

    @property
    def destroyed(self) -> bool:
        return self.damage >= 100

    @property
    def intact(self) -> bool:
        return self.damage == 0

    @property
    def label(self) -> str:
        base = KIND_LABEL[self.kind]
        return f"{base} {self.index + 1}" if self.kind not in _SINGLETONS else base

    def on_damaged(self) -> None:
        """Hook for kinds that lose transient state when hit."""


_SINGLETONS = {Kind.SENSORS, Kind.COMPUTER, Kind.IMPULSE, Kind.TRACTOR, Kind.CLOAK}


@dataclass(slots=True, eq=False)
class Reactor(Subsystem):
    pass


@dataclass(slots=True, eq=False)
class Battery(Subsystem):
    charge: float = 0.0

    @property
    def online(self) -> bool:
        # [R] a damaged battery is offline until repaired to 0%
        return self.damage == 0

    def on_damaged(self) -> None:
        self.charge = 0.0


@dataclass(slots=True, eq=False)
class Drive(Subsystem):
    temp: float = 12.0
    temp_rate: float = 0.0  # degrees per cycle, for the display


@dataclass(slots=True, eq=False)
class Shield(Subsystem):
    facing: float = 0.0        # centre of the 60° field, relative to the bow
    strength: float = 100.0    # % of design strength (temporary loss regenerates)
    effective: float = 100.0   # % actually absorbing this tick (0 when down or starved)
    up: bool = True
    reinforced: bool = False
    flash: float = 0.0         # seconds of hit glow remaining (presentation hint)

    @property
    def ceiling(self) -> float:
        return float(100 - self.damage)


class FireMode(str, Enum):
    """Who pulls the trigger on a weapon mount [E].

    MANUAL: fires only on an explicit order.
    ASSISTED: the ship computer fires at the captain's designated target
      when it has a good solution; it never chooses targets itself.
    AUTOMATIC: the computer chooses targets (designated target first) and fires.
    """

    MANUAL = "manual"
    ASSISTED = "assisted"
    AUTOMATIC = "automatic"


class PDDoctrine(str, Enum):
    """Automatic point defense posture [E]."""

    OFF = "off"
    CONSERVATIVE = "conservative"  # reserved (defense) banks only, imminent threats only
    BALANCED = "balanced"          # reserved banks, plus flex banks against dangerous salvos
    AGGRESSIVE = "aggressive"      # any idle bank engages any armed threat in range


class BankRole(str, Enum):
    OFFENSE = "offense"
    FLEX = "flex"
    DEFENSE = "defense"


@dataclass(slots=True, eq=False)
class PhaserBank(Subsystem):
    mount: MountDef = field(default_factory=lambda: MountDef((0.0, 0.0), 0.0, 360.0))
    charge: float = 0.0
    enabled: bool = True
    lock: int | None = None
    mark: float = 0.0         # relative bearing the bank points at
    spread: float = 45.0
    role: BankRole = BankRole.FLEX
    fire_mode: FireMode = FireMode.MANUAL

    def on_damaged(self) -> None:
        self.charge = 0.0
        self.lock = None


@dataclass(slots=True)
class LoadedTorpedo:
    ordnance: str
    prox: float


@dataclass(slots=True, eq=False)
class Tube(Subsystem):
    mount: MountDef = field(default_factory=lambda: MountDef((0.0, 0.0), 0.0, 360.0))
    charge: float = 0.0       # 0..100 %
    loaded: LoadedTorpedo | None = None
    enabled: bool = True
    lock: int | None = None
    mark: float = 0.0
    dispersion: float = 0.0   # fan offset applied to this tube's solution
    fire_mode: FireMode = FireMode.MANUAL
    # autoload configuration remembered per mount
    autoload: bool = True
    load_ordnance: str = ""
    load_prox: float = 0.0
    manual_load_pending: bool = False

    def on_damaged(self) -> None:
        # [R] a damaged tube loses its charge, lock and loaded torpedo
        self.charge = 0.0
        self.loaded = None
        self.lock = None


@dataclass(slots=True)
class LoadedProbe:
    ordnance: str
    prox: float
    time: float
    code: str


@dataclass(slots=True, eq=False)
class Launcher(Subsystem):
    mount: MountDef = field(default_factory=lambda: MountDef((0.0, 0.0), 180.0, 360.0))
    loaded: LoadedProbe | None = None
    prep: float = 0.0          # cycles of preparation accumulated for the next probe
    autoload: bool = True
    load_ordnance: str = ""
    load_prox: float = 0.0
    load_time: float = 0.0
    manual_load_pending: bool = False

    def on_damaged(self) -> None:
        if self.destroyed:
            self.loaded = None


class ShipStatus(str, Enum):
    ACTIVE = "active"
    DESTROYED = "destroyed"
    DERELICT = "derelict"       # all hands lost
    SURRENDERED = "surrendered"
    ESCAPED = "escaped"
    CAPTURED = "captured"


class HelmMode(str, Enum):
    COURSE = "course"
    PURSUE = "pursue"
    ELUDE = "elude"


@dataclass(slots=True)
class PowerReport:
    """Per-cycle power figures for displays and AI (eu per cycle)."""

    warp_budget: float = 0.0
    warp_used: float = 0.0
    reactor: float = 0.0
    generation: float = 0.0
    life_support: float = 0.0
    shields: float = 0.0
    cloak: float = 0.0
    tractor: float = 0.0
    weapons: float = 0.0
    stored: float = 0.0
    capacity: float = 0.0
    shields_starved: bool = False
    life_failing: bool = False

    @property
    def consumption(self) -> float:
        return self.life_support + self.shields + self.cloak + self.tractor + self.weapons

    @property
    def net(self) -> float:
        return self.generation - self.consumption


@dataclass(slots=True)
class BattleStats:
    damage_dealt: float = 0.0
    damage_taken: float = 0.0
    shield_damage_absorbed: float = 0.0
    hull_damage_taken: float = 0.0
    subsystems_disabled: int = 0
    phaser_shots: int = 0
    phaser_hits: int = 0
    torpedoes_fired: int = 0
    torpedo_hits: int = 0
    probes_launched: int = 0
    probe_hits: int = 0
    ordnance_intercepted: int = 0
    kills: int = 0
    crew_lost: int = 0


@dataclass(slots=True)
class Mood:
    """An AI captain's state of mind toward the enemy [E] (sim/systems/disposition.py).

    fear and anger rise as they watch their own side battered (which one depends on temper); resolve
    starts at their obstinacy and is worn down by every loss they watch. `terms` is what they agreed
    to over a hail ("withdraw"); `distrust` grows when the enemy fires on a ship that surrendered.
    """

    seated: bool = False
    temper: float = 0.5
    obstinacy: float = 0.5
    fanaticism: float = 0.0
    fear: float = 0.0
    anger: float = 0.0
    resolve: float = 0.5
    distrust: float = 0.0
    trust: float = 0.0                # their navy's word on how we treat a surrender (a tour's reputation)
    nemesis: int | None = None        # the enemy ship they blame most
    terms: str = ""                   # "" | "withdraw": what they agreed to
    terms_side: int = -1              # with whom
    last_hailed: int = -10**9         # tick of the last hail they answered
    hails: int = 0                    # how many times they have been hailed
    said: str = ""                    # the last mood they let show: "" | "shaken" | "enraged" | "wavering"
    seen_lost: list[str] = field(default_factory=list)   # names of their side's ships they watched lost
    helpless_said: bool = False       # [E] they have spoken up once on finding their ship dead in the water
    insult: float = 0.0               # [E] stings from beyond her reach and taunts, as a hot-blooded captain takes them
    headlong: bool = False            # [E] blood up: going straight at their nemesis, heedless (disposition.py)


@dataclass(slots=True, eq=False)
class Ship:
    id: int
    name: str
    cls: ShipClass
    side: int
    faction: str
    captain: str
    x: float = 0.0
    y: float = 0.0
    course: float = 0.0
    desired_course: float = 0.0
    warp: float = 0.0
    desired_warp: float = 0.0
    helm_mode: HelmMode = HelmMode.COURSE
    helm_target: int | None = None
    helm_keep: float | None = None       # [E] pursue/elude: hold the target at this range instead of closing or running
    max_attainable_warp: float = 0.0

    crew: int = 0
    structure: float = 0.0
    structure_max: float = 0.0
    armour: float = 0.0
    status: ShipStatus = ShipStatus.ACTIVE

    reactors: list[Reactor] = field(default_factory=list)
    batteries: list[Battery] = field(default_factory=list)
    drives: list[Drive] = field(default_factory=list)
    shields: list[Shield] = field(default_factory=list)
    banks: list[PhaserBank] = field(default_factory=list)
    tubes: list[Tube] = field(default_factory=list)
    launchers: list[Launcher] = field(default_factory=list)
    transporters: list[Subsystem] = field(default_factory=list)
    impulse: Subsystem | None = None
    sensors: Subsystem | None = None
    computer: Subsystem | None = None
    tractor: Subsystem | None = None
    cloak: Subsystem | None = None

    power: PowerReport = field(default_factory=PowerReport)
    life_failure_time: float = 0.0
    torps_remaining: int = 0
    magazine_empty_told: bool = False
    projects: dict[str, float] = field(default_factory=dict)   # crew projects under way: id -> cycles left
    probes_remaining: int = 0

    # fire control state shared by every controller of this ship
    target: int | None = None
    target_subsystem: str | None = None  # TARGETABLE_GROUPS key or a subsystem sid
    aim_by_officer: bool = False         # [E] an officer chose that subsystem (they may change it; the captain's stays)

    cloaked: bool = False
    reveal_time: float = 0.0           # cycles the ship stays visible after firing/being hit
    gas_lit: float = 0.0               # [E] cycles a tachyon burst shows her through nebula gas (sim/terrain.py)
    tractor_target: int | None = None
    docked_to: int | None = None
    boarders: int = 0
    boarder_side: int = -1
    self_destruct: float = -1.0        # cycles remaining, -1 = off
    repair_priority: RepairTarget | None = None
    morale: float = 75.0               # the crew's spirits, 0..100 [E] (sim/systems/morale.py)
    morale_base: float = 75.0          # what it settles back to once out of the fight
    steadiness: float = 1.0            # × how much damage and losses shake the crew (race)
    last_address: int = -10**9         # tick of the captain's last address to the crew
    evasive: bool = False              # the helm dodges incoming torpedoes on its own (Federation drill) [E]
    evasive_resume: tuple[float, float, HelmMode, int | None] | None = None   # the captain's order to go back to
    repairs_by: str = ""               # officer id directing the repair crews; "" = the captain [E]
    last_hull_hit: int = -10**9        # tick the hull last took damage: field repairs slow down under fire [E]
    delegated: set[str] = field(default_factory=set)  # bridge stations run by officers (crew/stations.py)
    pending_volley: tuple[int, int | None, str | None, int] | None = None  # bait follow-up: (tick, target, subsystem, issuer) [E]
    silent: bool = False               # [E] silent running: warp 1 or less, active scans off; a probe sees her only close
    hide_at: tuple[float, float] | None = None   # [E] 'hide': the helm runs for this point in deep gas, then slows
    hold_fire: bool = False            # the captain said cease fire: no officer or computer fires until they fire or say open fire [E]
    spared: set[int] = field(default_factory=set)   # ships disabled on the captain's order: officers and the computer hold fire on them [E]
    deflector_ready: bool = False      # the dish is set up for tachyon pulses [E]
    deflector_cooldown: float = 0.0    # cycles until the next pulse
    engine_boost: float = 0.0          # cycles left of an engineering team nursing the drives (sim/systems/power.py) [E]
    objectives: list = field(default_factory=list)  # sim.objectives.Objective: standing orders to officers [E]
    conn: str = ""                     # officer id in command of the whole bridge; "" = the captain [E]
    conn_saved: set[str] = field(default_factory=set)  # stations delegated before the officer took the bridge
    escape_time: float = 0.0
    surrender_time: float = 0.0
    mood: Mood = field(default_factory=Mood)   # an AI captain's state of mind toward the enemy [E]
    prisoners: int = 0                 # crew of a surrendered ship held aboard after she was taken [E]
    ward: bool = False                 # a mission's ship to save: not a combatant, never holds the field (sim/mission.py) [E]
    evacuees: int = 0                  # people a rescue brought aboard: they die with the ship (sim/mission.py) [E]

    # the Borg [E] (sim/collective.py, sim/away.py)
    phaser_freq: int = 0               # our phasers' modulation: every remodulation is a frequency the hive must learn
    freq_pattern: float = 1.0          # how predictable the current frequency is (Seven's random pattern: least)
    remodulating: float = 0.0          # cycles before the banks fire again on their new frequency
    tuning: float = 0.0                # 0..1: our shields' harmonics tuned against the hive's beams
    duty: str = ""                     # the hive work an officer is on: "" | "shields" | "phasers" | "harmonics"
    duty_by: str = ""                  # who is on it (officer id)
    weak_point: str = ""               # a hive ship: the subsystem her vinculum relay runs through
    dormant: float = 0.0               # a hive ship: cycles before her drones wake
    grip: float = 0.0                  # a cube: cycles her tractor has held her prey without a break [E]
    grip_rest: float = 0.0             # ... and cycles before her overheated emitter can hold anything again
    cores_lost: int = 0                # a hive ship: drives and reactors already counted for chain reactions
    last_attacker: int | None = None   # who hit her last (credit for a chain reaction)
    beam_ready: float = 0.0            # a hive ship: cycles before her transporters can send more drones
    assimilated: int = 0               # our crew turned into drones this battle
    rescued: int = 0                   # drones an away team brought home
    inoculated: bool = False           # the Doctor's counter-nanoprobes: beaten crew die rather than turn
    encrypted: bool = False            # Spock's lockout: drones can't seize systems
    severed: bool = False              # Seven cut the drones aboard off from the hive: they fight alone
    borg_tech: set[str] = field(default_factory=set)  # Seven's advancements brought online this battle [E]
    security: float = 0.0              # cycles of security teams sweeping the decks
    seal_ready: float = 0.0            # cycles before another section can be sealed
    away: set[str] = field(default_factory=set)      # officers off the ship (on an away team) [E]
    wounded: set[str] = field(default_factory=set)   # officers back from an away team hurt: in sickbay [E]
    sweep: float = 0.0                                # cycles left of a science sweep for plasma trails [E]
    solution: float = 0.0                             # cycles left of a firing solution on her, from a seeker's hit [E]
    solution_side: int = -1                           # ... held by this side
    glimpse: float = 0.0                              # [E] cycles a crew's fleeting fix on her in the gas lasts
    glimpse_side: int = -1                            # ... held by this side
    glimpse_tick: int = -1                            # ... until this tick
    critical: float = 0.0                             # cycles before a Borg ship's chain reaction takes her [E]
    mending: float = 0.0                              # cycles before the Doctor sends the wounded back to duty

    base_sophistication: float = 0.5
    pd_doctrine: PDDoctrine = PDDoctrine.BALANCED
    stats: BattleStats = field(default_factory=BattleStats)
    trail: list[tuple[float, float]] = field(default_factory=list)

    # ------------------------------------------------------------- helpers

    @property
    def alive(self) -> bool:
        """Still a participant: can act and be acted upon as a combatant."""
        return self.status == ShipStatus.ACTIVE

    @property
    def exists(self) -> bool:
        """Still present in space (derelicts and surrendered ships remain)."""
        return self.status not in (ShipStatus.DESTROYED, ShipStatus.ESCAPED)

    def subsystems(self) -> Iterator[Subsystem]:
        yield from self.reactors
        yield from self.batteries
        yield from self.drives
        yield from self.shields
        yield from self.banks
        yield from self.tubes
        yield from self.launchers
        yield from self.transporters
        for s in (self.impulse, self.sensors, self.computer, self.tractor, self.cloak):
            if s is not None:
                yield s

    def subsystem(self, sid: str) -> Subsystem | None:
        for s in self.subsystems():
            if s.sid == sid:
                return s
        return None

    def heading(self) -> tuple[float, float]:
        r = math.radians(self.course)
        return math.sin(r), math.cos(r)

    def velocity(self, units_per_warp: float = 100.0) -> tuple[float, float]:
        hx, hy = self.heading()
        v = self.warp * units_per_warp
        return hx * v, hy * v

    def hull_to_world(self, px: float, py: float) -> tuple[float, float]:
        """Hull design coordinates -> world position."""
        s = self.cls.hull.scale
        r = math.radians(self.course)
        c, sn = math.cos(r), math.sin(r)
        hx, hy = px * s, py * s
        return self.x + hx * c + hy * sn, self.y - hx * sn + hy * c

    @property
    def sophistication(self) -> float:
        """Effective computer sophistication after damage."""
        if self.computer is None:
            return self.base_sophistication * 0.5
        return self.base_sophistication * (0.35 + 0.65 * self.computer.health)

    @property
    def morale_factor(self) -> float:
        """Crew morale as -1 (broken, 0) .. 0 (50) .. +1 (high, 100) [E]."""
        return max(-1.0, min(1.0, (self.morale - 50.0) / 50.0))

    def can_move(self) -> bool:
        return self.max_attainable_warp > 0.0

    def boarding_party(self) -> int:
        """Default boarding party: a quarter of the crew, at least 6, at most what the transporters lift at once."""
        lift = self.cls.beam_cap * max(1, len(self.transporters))
        return int(max(6.0, min(lift, self.crew * 0.25)))

    def sensor_range(self) -> float:
        if self.sensors is None or self.sensors.destroyed:
            return 0.0
        return self.cls.rated_sensor_range * (0.5 + 0.5 * self.sensors.health)

    def battery_charge(self) -> float:
        return sum(b.charge for b in self.batteries if b.online)

    def battery_capacity(self) -> float:
        return sum(self.cls.battery_capacity for b in self.batteries if b.online)

    def weapons_operational(self) -> bool:
        return any(b.intact for b in self.banks) or any(t.intact for t in self.tubes) or any(
            l.intact for l in self.launchers
        )

    def shield_for_bearing(self, rel_bearing: float) -> Shield | None:
        """The shield covering a relative bearing (Begin face mask, §5)."""
        # the shield whose field centre is nearest; ties resolve to the first listed
        best: Shield | None = None
        best_d = 999.0
        for sh in self.shields:
            d = abs(((rel_bearing - sh.facing) + 180.0) % 360.0 - 180.0)
            if d < best_d - 1e-9:
                best, best_d = sh, d
        return best


SHIELD_FACINGS: tuple[float, ...] = (0.0, 60.0, 300.0, 120.0, 240.0, 180.0)   # shields 1-6, degrees off the bow


def bank_ready(ship: Ship, bank: PhaserBank) -> bool:
    """A phaser bank is intact and fully charged."""
    return bank.intact and bank.charge >= ship.cls.banks_charge - 1e-6


def bank_bears(ship: Ship, bank: PhaserBank, world_bearing: float) -> bool:
    """A phaser bank's arc covers a world bearing, given the ship's heading."""
    rel = norm360(world_bearing - ship.course)
    return in_arc(rel, bank.mount.arc_center, bank.mount.arc_width)


__all__ = [
    "SHIELD_FACINGS", "bank_bears", "bank_ready", "Battery", "BankRole", "FireMode", "PDDoctrine", "BattleStats", "DAMAGE_WEIGHT", "Drive", "HelmMode", "KIND_LABEL", "Kind",
    "HULL", "Launcher", "LoadedProbe", "LoadedTorpedo", "Mood", "PhaserBank", "PowerReport", "REPAIR_CLASS",
    "Reactor", "RepairTarget", "repair_words", "Shield", "Ship", "ShipStatus", "Subsystem", "TARGETABLE_GROUPS", "Tube",
]
