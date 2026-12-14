"""Facts the simulation reports after they happen.

Events never mutate state. Renderers, the message log, AI memory, the
debrief and replays consume them. Each event carries the tick on which it
happened; `visible_to` is the set of sides allowed to learn about it
(None = public, e.g. an explosion anyone could see).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Tone(str, Enum):
    INFO = "info"
    GOOD = "good"
    CAUTION = "caution"
    ALERT = "alert"
    CREW = "crew"


@dataclass(slots=True)
class Event:
    tick: int


@dataclass(slots=True)
class Message(Event):
    text: str
    tone: Tone = Tone.INFO
    speaker: str = ""
    ship_id: int | None = None
    visible_to: frozenset[int] | None = None


@dataclass(slots=True)
class CommandRejected(Event):
    ship_id: int
    command: str
    reason: str
    issuer: str


@dataclass(slots=True)
class PhaserFired(Event):
    ship_id: int
    bank: int
    origin: tuple[float, float]
    facing: float          # world bearing of the beam axis
    spread: float
    range: float
    hits: list[int] = field(default_factory=list)          # ship ids hit
    end: tuple[float, float] = (0.0, 0.0)                  # where the beam visibly ends
    defensive: bool = False
    power: float = 1.0     # the bank's charge as a share of a full one: how heavy the shot looks and sounds


@dataclass(slots=True)
class TorpedoLaunched(Event):
    ship_id: int
    torpedo_id: int
    tube: int
    count: int
    ordnance: str


@dataclass(slots=True)
class ProbeLaunched(Event):
    ship_id: int
    probe_id: int
    code: str


@dataclass(slots=True)
class Detonation(Event):
    x: float
    y: float
    radius: float
    source: str            # "torpedo", "probe", "ship", "destruct"
    yield_: float
    owner: int | None = None   # whose weapon it was
    cause: str = ""        # torpedoes: "proximity" (fused on a ship), "fuse" (burst where it was sent),
                           # "intercepted" (set off by a phaser before it got there) [E]


@dataclass(slots=True)
class OrdnanceDestroyed(Event):
    x: float
    y: float
    kind: str              # "torpedo" | "probe"
    by_ship: int | None


@dataclass(slots=True)
class ShieldHit(Event):
    ship_id: int
    sector: int
    absorbed: float
    penetrated: float
    collapsed: bool
    attacker: int | None = None
    strength: float = 0.0  # what the shield can still absorb afterwards, % of design (0 when it has no power)


@dataclass(slots=True)
class HullHit(Event):
    ship_id: int
    amount: float
    crew_lost: int
    attacker: int | None


@dataclass(slots=True)
class SubsystemDamaged(Event):
    ship_id: int
    sid: str
    label: str
    damage: int
    destroyed: bool
    targeted: bool


@dataclass(slots=True)
class Beamed(Event):
    """A boarding party beamed across to an enemy ship [E] (drones have HiveEvent 'beamed')."""
    ship_id: int
    target: int
    count: int


@dataclass(slots=True)
class SubsystemRepaired(Event):
    ship_id: int
    sid: str
    label: str


@dataclass(slots=True)
class HullRepaired(Event):
    """Another quarter of the hull restored, or the repair work finished [E]."""

    ship_id: int
    fraction: float
    done: bool


@dataclass(slots=True)
class MoraleShift(Event):
    """A ship's morale crossed into another band (each 20 points) [E]."""

    ship_id: int
    morale: float
    rising: bool
    cause: str = ""


@dataclass(slots=True)
class ShipStatusChanged(Event):
    ship_id: int
    status: str
    cause: str
    by_ship: int | None = None
    from_side: int | None = None   # [E] a captured ship's old side: she is already on her new one


@dataclass(slots=True)
class ContactChanged(Event):
    side: int
    ship_id: int
    acquired: bool


@dataclass(slots=True)
class CloakFlash(Event):
    """[E] A ship that can fire from her cloak fired: everyone saw the flash at (x, y), and nothing after."""

    ship_id: int
    x: float
    y: float


@dataclass(slots=True)
class ScanCompleted(Event):
    ship_id: int
    target_id: int
    by: str = ""            # the officer who ran it ("" the captain) [E]: officers' own scans stay off the screen


@dataclass(slots=True)
class SeekerLock(Event):
    """[E] A plasma-seeker hit the ship whose trail it flew: `side` has a firing solution on her for `cycles`."""

    ship_id: int           # who fired the seeker
    target: int
    side: int
    cycles: float


@dataclass(slots=True)
class DeflectorPulsed(Event):
    ship_id: int
    x: float
    y: float
    facing: float          # compass bearing of the cone's centre
    arc: float             # full width, degrees
    range: float
    found: int             # cloaked ships lit up


@dataclass(slots=True)
class ObjectiveEnded(Event):
    ship_id: int
    officer: str
    goal: str
    group: str
    targets: tuple[int, ...]
    outcome: str           # "done" | "impossible" | "cancelled"
    reason: str = ""


@dataclass(slots=True)
class EngineBoostEnded(Event):
    ship_id: int
    lost: bool = False     # cut short: no drive left to nurse


@dataclass(slots=True)
class ProjectCompleted(Event):
    ship_id: int
    project: str
    tube: int | None       # where a designed round was loaded


@dataclass(slots=True)
class ShipArrived(Event):
    """A ship dropped out of warp into the battle: a wave of attackers or reinforcements [E]."""
    ship_id: int
    kind: str              # "wave" | "reinforcement"
    origin: tuple[float, float] = (0.0, 0.0)   # where the warp streak starts


@dataclass(slots=True)
class HailAnswered(Event):
    """An enemy captain's answer to a hail [E] (sim/systems/disposition.py). The words are the comms layer's."""

    ship_id: int           # who hailed
    target: int            # who answered
    intent: str            # surrender | withdraw | threat | bluff | taunt | talk
    outcome: str           # surrender | withdraw | refuse | defy | waver | silence | talk
    mood: str              # how they sound: calm | shaken | enraged | wavering | broken
    reason: str = ""       # why, in a few words, for the officers and the log


@dataclass(slots=True)
class CaptainMood(Event):
    """An AI captain was shaken or enraged by what they watched happen to their side [E]."""

    ship_id: int
    mood: str              # shaken | enraged | wavering | betrayed | helpless (dead in the water [E])
    cause: str = ""        # the ally they saw lost or battered, by name
    blame: int | None = None   # the enemy ship they hold responsible


@dataclass(slots=True)
class HiveEvent(Event):
    """Something the Borg did, or something done to them [E] (sim/collective.py, sim/away.py).

    kind: adapted (a weapon family crossed a threshold; detail "phaser:0.5"), shift (they retuned their beams
    against our shields), beamed (drones beamed aboard `target`), seized (drones took a system; detail its label),
    repelled (the last drones aboard were beaten), dormant / waking (a ship's drones put to sleep and waking),
    chain (a destroyed core set off a chain reaction), surveyed (a scan added to what we know; detail "weak" or
    "code" when it found the weak point or cracked the code), harmonics / noticed (stolen harmonics working, and
    the moment the hive notices), remodulated (our phasers changed frequency), assimilated (a ship was taken), struck (a strike through an
    opening in her shields wrecked a system; detail its label), held (her tractor beam has `target` and is
    draining its shields), released (her overheated emitter let `target` go).
    """

    ship_id: int
    kind: str
    target: int | None = None
    detail: str = ""
