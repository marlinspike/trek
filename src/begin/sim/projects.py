"""Crew projects: something the officers design or build over a few cycles [E].

A project is started with the `StartProject` command (console `design <project>`,
or by asking the officers who run it) and finishes on its own; `update_projects`
advances it each tick. Who works on a project and what they say about it lives
in `crew/collaborations.py`; this module only knows what a project takes and
what it produces, so the simulation stays the same with or without officers.

To add a project: add a `ProjectDef` to `PROJECTS` with what finishing it does.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .events import Message, ProjectCompleted, Tone
from .ship import LoadedTorpedo, Ship, Tube

if TYPE_CHECKING:
    from .world import World


@dataclass(frozen=True)
class ProjectDef:
    id: str
    title: str
    cycles: float                                          # working time with a full crew
    finish: Callable[[World, Ship, ProjectDef], int | None]  # does the work; returns a tube index if it loaded one
    ordnance: str = ""                                     # the special round it produces, if any
    needs_tubes: bool = False
    hint: str = ""                                         # how to use the result, told when it is done
    use: str = ""                                          # console command that uses a lasting result
    is_ready: Callable[[Ship], bool] | None = None         # a lasting result is already in place
    can_start: Callable[[World, Ship], str | None] | None = None   # why it can't be started now (None: it can)
    rounds: int = 1                                        # special rounds it loads

    @property
    def loaded_line(self) -> str:
        """What the crew says when its rounds are in the tubes."""
        return f"The {self.title} {'are' if self.rounds > 1 else 'is'} loaded"


TACHYON_ROUNDS = 3          # [E] detectors Spock and Seven load at once, one to a tube, to fan where she may be
SPREAD_STEP = 1.4           # [E] × the burst radius between the bursts of a spread: they overlap, with no gap between


def _free_tube(ship: Ship, ordnance: str) -> Tube | None:
    """The tube a special round goes into: an empty one first, else one holding an ordinary torpedo."""
    usable = [t for t in ship.tubes if t.intact and t.enabled]
    for t in usable:
        if t.loaded is None and t.charge <= 0.0:
            return t
    for t in usable:
        if t.loaded is None:
            return t
    for t in usable:
        if t.loaded is not None and t.loaded.ordnance != ordnance:
            return t
    return None


def load_special_round(world: World, ship: Ship, proj: ProjectDef) -> int | None:
    """Put one designed round in a tube. A torpedo already there goes back to the magazine.

    The tube's own autoload setting is untouched, so once the round is fired the
    tube goes back to loading ordinary torpedoes.
    """
    spec = world.content.torpedoes[proj.ordnance]
    tube = _free_tube(ship, proj.ordnance)
    if tube is None:
        return None
    if tube.loaded is not None:
        ship.torps_remaining += 1
    elif tube.charge > 0.0:
        tube.charge = 0.0
    tube.loaded = LoadedTorpedo(spec.id, spec.max_prox)
    tube.charge = 100.0
    return tube.index


def configure_deflector(world: World, ship: Ship, proj: ProjectDef) -> int | None:
    """Set the deflector dish up for tachyon pulses; it stays set up for the rest of the battle."""
    ship.deflector_ready = True
    return None


def load_rounds(world: World, ship: Ship, proj: ProjectDef) -> int | None:
    """Several designed rounds, one to a tube; returns the first tube loaded."""
    first: int | None = None
    for _ in range(proj.rounds):
        i = load_special_round(world, ship, proj)
        if i is None:
            break
        first = i if first is None else first
    return first


def _needs_harmonics(world: World, ship: Ship) -> str | None:
    ins = world.insight.get(ship.side)
    if ins is None or not any(ins.has_code(sid) for sid in ins.surveys):
        return ("We don't have any Borg ship's shield harmonics yet. Scan them until Seven has resolved one "
                "('seven, scan for their harmonics').")
    if not any(t.intact for t in ship.tubes):
        return "The harmonic torpedoes need a working tube."
    return None


def _needs_boarders_or_hive(world: World, ship: Ship) -> str | None:
    from . import collective

    if not any(collective.is_hive(world, s) for s in world.ships.values() if s.side != ship.side):
        return "There are no Borg here, Captain."
    return None


def _needs_drones_aboard(world: World, ship: Ship) -> str | None:
    if ship.boarders <= 0:
        return "There are no drones aboard to cut off."
    return None


def _inoculate(world: World, ship: Ship, proj: ProjectDef) -> int | None:
    ship.inoculated = True
    return None


def _encrypt(world: World, ship: Ship, proj: ProjectDef) -> int | None:
    ship.encrypted = True
    return None


def _sever(world: World, ship: Ship, proj: ProjectDef) -> int | None:
    ship.severed = ship.boarders > 0
    return None


def _earned(advance: str, what: str) -> Callable[[World, Ship], str | None]:
    """Seven can bring an advancement online only once the tour has given her the Borg technology for it [E]."""
    def check(world: World, ship: Ship) -> str | None:
        from . import collective

        ins = world.insight.get(ship.side)
        if ins is None or advance not in ins.advances:
            return (f"Seven has nothing to build {what} from yet, Captain. She needs Borg technology taken in "
                    f"battle: on The Collective tour, the probes give her sensors and torpedo guidance, the sphere "
                    f"adaptive shields.")
        if not any(collective.is_hive(world, s) for s in world.ships.values() if s.side != ship.side and s.alive):
            return "There are no Borg here, Captain: Seven's advancements are tuned to the Collective."
        return None
    return check


def _fit(advance: str) -> Callable[[World, Ship, ProjectDef], int | None]:
    def finish(world: World, ship: Ship, proj: ProjectDef) -> int | None:
        from . import collective

        ship.borg_tech.add(advance)
        if advance == "adaptive":                      # her transporters can't lock on from the moment it's up
            ship.tuning = max(ship.tuning, collective.TUNE_BLOCKS_BEAMING)
        return None
    return finish


PROJECTS: dict[str, ProjectDef] = {
    "deflector": ProjectDef("deflector", "deflector tachyon pulse", 12.0, configure_deflector,
                            hint="Sweep ahead of the ship with 'pulse'.", use="pulse",
                            is_ready=lambda ship: ship.deflector_ready),
    "tachyon": ProjectDef("tachyon", "tachyon detector torpedoes", 20.0, load_rounds,
                          ordnance="tachyon", needs_tubes=True, rounds=TACHYON_ROUNDS,
                          hint="Fan them where she may be with 'tachyon spread <ship>', or burst one with "
                               "'tachyon <bearing> <range>' or 'tachyon <ship>'."),
    "seeker": ProjectDef("seeker", "plasma-seeker torpedo", 18.0, load_special_round, ordnance="seeker",
                         needs_tubes=True,
                         hint="Fire it down a plasma trail with 'seeker <ship>' (or 'seeker' for the nearest)."),
    # the Borg [E] (sim/collective.py)
    "harmonic": ProjectDef("harmonic", "harmonic torpedoes", 16.0, load_rounds, ordnance="harmonic", needs_tubes=True,
                           rounds=3, can_start=_needs_harmonics,
                           hint="They go with your next torpedo volley, straight through the shields of any Borg "
                                "ship whose harmonics we hold."),
    "inoculate": ProjectDef("inoculate", "counter-nanoprobe inoculation", 26.0, lambda w, s, p: _inoculate(w, s, p),
                            can_start=_needs_boarders_or_hive, is_ready=lambda ship: ship.inoculated,
                            hint="Crew the drones beat now die rather than turn."),
    "encrypt": ProjectDef("encrypt", "computer lockout", 14.0, lambda w, s, p: _encrypt(w, s, p),
                          can_start=_needs_boarders_or_hive, is_ready=lambda ship: ship.encrypted,
                          hint="The drones can't seize any more of the ship's systems."),
    "sever": ProjectDef("sever", "link to the hive cut", 6.0, lambda w, s, p: _sever(w, s, p),
                        can_start=_needs_drones_aboard, is_ready=lambda ship: ship.severed,
                        hint="The drones aboard fight alone now: slower, and they seize nothing."),
    # Seven's advancements [E]: earned on The Collective tour, brought online one battle at a time
    "sensors": ProjectDef("sensors", "Borg sensor array", 10.0, _fit("sensors"),
                          can_start=_earned("sensors", "a Borg sensor array"),
                          is_ready=lambda ship: "sensors" in ship.borg_tech,
                          hint="Every scan of a Borg ship now tells us twice as much: her relay and her harmonics "
                               "come in half the time."),
    "guided": ProjectDef("guided", "Borg-tuned torpedo guidance", 12.0, _fit("guided"),
                         can_start=_earned("guided", "Borg-tuned torpedo guidance"),
                         is_ready=lambda ship: "guided" in ship.borg_tech,
                         hint="Our torpedoes fly half as fast again at any Borg ship, hit half as hard "
                              "again, and the hive is slow to learn them: a sphere can't outrun them."),
    "adaptive": ProjectDef("adaptive", "adaptive shield harmonics", 14.0, _fit("adaptive"),
                           can_start=_earned("adaptive", "adaptive shield harmonics"),
                           is_ready=lambda ship: "adaptive" in ship.borg_tech,
                           hint="The shields are tuned against their transporters now, tune three times as fast, "
                                "and keep most of their tuning when the hive shifts its beams."),
}


def spread_points(x: float, y: float, course: float, n: int, radius: float,
                  toward: tuple[float, float] | None = None) -> list[tuple[float, float]]:
    """[E] Where to burst `n` detector rounds around a lost ship's dead-reckoned position (x, y), heading `course`:
    the first on it, then out to each side of her track (she may have turned), then ahead and behind it (she may
    have changed speed). Neighbouring bursts overlap, so the spread leaves no gap.

    `toward` (our own position) is for a ship that stalks under her cloak, as a Romulan does: she comes for us,
    so the track that matters runs from where she vanished to us. The rounds go down that corridor first, one
    on her position and the next a step nearer us (never closer than half a burst to us), then to each side."""
    import math

    step = radius * SPREAD_STEP
    if toward is not None and math.hypot(toward[0] - x, toward[1] - y) > radius:
        gap = math.hypot(toward[0] - x, toward[1] - y)
        course = math.degrees(math.atan2(toward[0] - x, toward[1] - y))
        offsets = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (0.0, -1.0), (1.0, 1.0), (1.0, -1.0), (-1.0, 0.0)]
        reach = max(0.0, (gap - radius * 0.5) / step)      # in steps: the furthest a round goes toward us
        offsets = [(min(along, reach), across) for along, across in offsets]
    else:
        offsets = [(0.0, 0.0), (0.0, 1.0), (0.0, -1.0), (1.0, 0.0), (-1.0, 0.0), (1.0, 1.0), (1.0, -1.0)]
    a = math.radians(course)
    fx, fy = math.sin(a), math.cos(a)          # along her heading
    px, py = fy, -fx                           # across it
    out = []
    for along, across in offsets[:max(0, n)]:
        out.append((x + step * (along * fx + across * px), y + step * (along * fy + across * py)))
    return out


def stalks(content: object, cls: object) -> bool:
    """[E] Whether a ship of this class comes for us under her cloak: her navy's doctrine is patient (the
    Romulans). Unknown ships are not assumed to."""
    if cls is None:
        return False
    fac = getattr(content, "factions", {}).get(getattr(cls, "faction", ""))
    doc = getattr(fac, "doctrine", None)
    return doc is not None and doc.patience > 0


def project_loaded(ship: Ship, proj: ProjectDef) -> int | None:
    """Index of a tube already holding this project's round, if any."""
    return next((t.index for t in ship.tubes if t.loaded is not None and t.loaded.ordnance == proj.ordnance), None)


def _tubes_holding(ship: Ship, ordnance: str, first: int) -> str:
    """'tube 2', or 'tubes 1, 2 and 4' when a project loaded several."""
    held = [t.index + 1 for t in ship.tubes if t.loaded is not None and t.loaded.ordnance == ordnance] or [first + 1]
    if len(held) == 1:
        return f"tube {held[0]}"
    return "tubes " + ", ".join(map(str, held[:-1])) + f" and {held[-1]}"


def update_projects(world: World, ship: Ship, dt: float) -> None:
    if not ship.projects or ship.crew <= 0 or not ship.alive:
        return
    rate = max(0.25, ship.crew / max(1, ship.cls.crew))  # fewer hands, slower work
    for pid in list(ship.projects):
        ship.projects[pid] -= dt * rate
        if ship.projects[pid] > 0:
            continue
        del ship.projects[pid]
        proj = PROJECTS[pid]
        tube = proj.finish(world, ship, proj)
        world.emit(ProjectCompleted(world.tick, ship.id, pid, tube))
        if proj.ordnance and tube is None:
            text = f"The {proj.title} is ready, but no tube can take it."
        elif tube is not None:
            text = f"{proj.loaded_line} in {_tubes_holding(ship, proj.ordnance, tube)}. {proj.hint}".strip()
        else:
            text = f"The {proj.title} is ready. {proj.hint}".strip()
        world.emit(Message(world.tick, text, Tone.GOOD, ship_id=ship.id, visible_to=frozenset({ship.side})))


__all__ = ["PROJECTS", "ProjectDef", "load_special_round", "project_loaded", "update_projects"]
