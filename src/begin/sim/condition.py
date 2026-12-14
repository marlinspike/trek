"""What a side can tell of an enemy ship's systems: the picture the Target panel, the map and the officers use [E].

Everything here comes from what the side has actually seen: its latest scan, and the systems its own hits were
seen to damage since (`Assessment.systems`). Nothing reads the enemy ship itself. Between looks, her damage
control is estimated from her class's repair rates and the crew the scan counted, the way a science officer would:
"her engines should be back in about twenty seconds". An estimate is only that, and says so.

A system is *out* when it is wrecked, *damaged* when it is hurt (a hurt phaser bank or tube can't fire until it is
whole; a hurt warp drive gives what is left of it), and *whole* otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..content.schema import ShipClass
from .observation import ContactView, Observation
from .ship import REPAIR_CLASS, TARGETABLE_GROUPS, Kind

# The aim groups the captain picks from, in the order they are listed, with their plain names.
GROUPS: tuple[tuple[str, str], ...] = (
    ("propulsion", "Engines"), ("weapons", "Weapons"), ("shields", "Shields"), ("power", "Warp core"),
    ("sensors", "Sensors"), ("cloak", "Cloak"), ("tractor", "Tractor"), ("crew", "Life support"),
)
GROUP_LABEL = dict(GROUPS)
ENGINES_OUT_HEALTH = 0.25   # what is left of her warp drives, on average, below which she can't run
STALE_SCAN = 60.0           # cycles after which a scan no longer counts at all


@dataclass(frozen=True, slots=True)
class Layout:
    """Where a class's systems sit in her hull (design coordinates), the same for every ship of the class."""

    sid: str
    kind: Kind
    index: int
    pos: tuple[float, float]


@dataclass(frozen=True, slots=True)
class SystemSeen:
    sid: str
    kind: Kind
    pos: tuple[float, float]
    damage: float | None      # estimated damage now, 0..100 (None: never seen)
    seen: int | None          # damage when last seen
    age: float                # cycles since it was last seen
    aimed: bool               # last hurt by our aimed fire: her crews repair it slowly

    @property
    def known(self) -> bool:
        return self.damage is not None

    @property
    def out(self) -> bool:
        return self.damage is not None and self.damage >= 100.0

    @property
    def whole(self) -> bool:
        return self.damage is not None and self.damage <= 0.0


@dataclass(frozen=True, slots=True)
class GroupSeen:
    key: str                  # an aim selector (TARGETABLE_GROUPS)
    label: str                # "Engines"
    total: int
    whole: int
    out: int
    known: int                # how many of its systems we have any word of
    back_in: float | None     # cycles until the first hurt one is whole again, by our estimate
    health: float | None      # average estimated health of its known systems, 0..1

    @property
    def state(self) -> str:
        """'unknown', 'out' (nothing of it works), 'damaged' (some of it hurt), 'whole', or 'seen' (what we have
        seen of it is whole, the rest unseen)."""
        if self.total == 0:
            return "whole"
        if self.known == 0:
            return "unknown"
        if self.known == self.total and self.whole == 0 and (self.out == self.total or self.key == "weapons"):
            return "out"
        if self.whole < self.known:
            return "damaged"
        return "whole" if self.known == self.total else "seen"


@dataclass(frozen=True, slots=True)
class Picture:
    contact_id: int
    systems: tuple[SystemSeen, ...]
    groups: tuple[GroupSeen, ...]
    hull: float | None        # structure fraction
    crew: int | None          # her crew, by the last count
    crew_max: int

    def group(self, key: str) -> GroupSeen | None:
        return next((g for g in self.groups if g.key == key), None)

    @property
    def engines_out(self) -> bool:
        g = self.group("propulsion")
        drives = [s for s in self.systems if s.kind == Kind.DRIVE]
        if g is None or not any(s.known for s in drives):
            return False
        # [E] a drive we haven't seen counts as whole: we never say she can't run on a partial look
        left = [1.0 - min(100.0, s.damage or 0.0) / 100.0 if s.known else 1.0 for s in drives]
        return sum(left) / len(left) < ENGINES_OUT_HEALTH

    @property
    def weapons_out(self) -> bool:
        g = self.group("weapons")
        return g is not None and g.total > 0 and g.known == g.total and g.whole == 0

    @property
    def blind(self) -> bool:
        return any(s.kind == Kind.SENSORS and s.out for s in self.systems)

    @property
    def dead_in_water(self) -> bool:
        """No engines to run with and no weapons to fight with: hers to lose, ours to decide."""
        return self.engines_out and self.weapons_out

    def badges(self) -> list[tuple[str, str]]:
        """Short words for the map: (text, 'alert' | 'caution'), worst first, at most two."""
        if self.dead_in_water:
            return [("DEAD IN THE WATER", "alert")]
        out: list[tuple[str, str]] = []
        if self.engines_out:
            out.append(("ENGINES OUT", "alert"))
        if self.weapons_out:
            out.append(("WEAPONS OUT", "alert"))
        if self.blind:
            out.append(("BLIND", "caution"))
        g = self.group("shields")
        if g is not None and g.out and len(out) < 2:
            out.append((f"{g.out} SHIELD{'S' if g.out > 1 else ''} GONE", "caution"))
        return out[:2]


_LAYOUTS: dict[tuple[str, int], tuple[Layout, ...]] = {}


def layout(cls: ShipClass) -> tuple[Layout, ...]:
    """Her systems where they sit, as any ship of her class is built (sim/factory.py)."""
    key = (cls.id, id(cls))
    got = _LAYOUTS.get(key)
    if got is None:
        from .factory import layout_of

        got = _LAYOUTS[key] = tuple(Layout(s.sid, s.kind, s.index, s.pos) for s in layout_of(cls))
    return got


def _crew(c: ContactView) -> int | None:
    return c.scan.crew if c.scan is not None else None


def picture(obs: Observation, c: ContactView) -> Picture | None:
    """What this side can tell of the contact's systems now; None when she isn't identified."""
    cls = c.cls
    if cls is None:
        return None
    dt = obs.rules.dt
    sc = c.scan if c.scan is not None and (obs.tick - c.scan.tick) * dt < STALE_SCAN else None
    hits = c.assessed.systems if c.assessed is not None else {}
    crew = _crew(c)
    eff = max(0.0, min(1.0, (crew if crew is not None else cls.crew) / max(1, cls.crew)))
    if eff < 0.1:
        eff = 0.0                           # too few hands left to repair anything (sim/systems/repair.py)
    systems: list[SystemSeen] = []
    for lay in layout(cls):
        seen: int | None = None
        tick: int | None = None
        aimed = False
        if sc is not None and lay.sid in sc.subsystems:
            seen, tick = sc.subsystems[lay.sid], sc.tick
        hit = hits.get(lay.sid)
        if hit is not None and (tick is None or hit[1] >= tick):
            seen, tick, aimed = hit[0], hit[1], hit[2]
        if seen is None or tick is None:
            systems.append(SystemSeen(lay.sid, lay.kind, lay.pos, None, None, 0.0, False))
            continue
        age = (obs.tick - tick) * dt
        rate = _rate(obs, cls, lay.kind, aimed) * eff
        est = max(0.0, seen - age * rate) if seen > 0 else 0.0
        systems.append(SystemSeen(lay.sid, lay.kind, lay.pos, est, seen, age, aimed))
    groups = tuple(_group(obs, cls, key, label, systems, eff) for key, label in GROUPS if _has(cls, key))
    hull = None
    if c.assessed is not None and c.assessed.hull is not None and (sc is None or c.assessed.tick >= sc.tick):
        hull = c.assessed.hull
    elif sc is not None:
        hull = sc.structure_frac
    return Picture(c.id, tuple(systems), groups, hull, crew, cls.crew)


def _has(cls: ShipClass, key: str) -> bool:
    if key == "crew":
        return True
    kinds = TARGETABLE_GROUPS[key]
    return any(lay.kind in kinds for lay in layout(cls))


def _rate(obs: Observation, cls: ShipClass, kind: Kind, aimed: bool) -> float:
    """Damage points her crews take off a system per cycle at full strength, as far as we can tell."""
    r = cls.repair.rate(REPAIR_CLASS[kind])
    return r * (obs.rules.aimed_repair if aimed else 1.0)


def _group(obs: Observation, cls: ShipClass, key: str, label: str, systems: list[SystemSeen], eff: float) -> GroupSeen:
    if key == "crew":
        return GroupSeen(key, label, 0, 0, 0, 0, None, None)
    kinds = TARGETABLE_GROUPS[key]
    mine = [s for s in systems if s.kind in kinds]
    known = [s for s in mine if s.known]
    hurt = [s for s in known if not s.whole]
    back = None
    if key == "propulsion" and any(s.kind == Kind.DRIVE for s in hurt):
        hurt = [s for s in hurt if s.kind == Kind.DRIVE]     # she runs on her warp drives: when is one whole again?
    times = [(s.damage or 0.0) / (_rate(obs, cls, s.kind, s.aimed) * eff) for s in hurt
             if eff > 0 and _rate(obs, cls, s.kind, s.aimed) > 0]
    if times:
        back = min(times)                   # (a system her crews can't mend in space never comes back)
    health = sum(1.0 - (s.damage or 0.0) / 100.0 for s in known) / len(known) if known else None
    return GroupSeen(key, label, len(mine), sum(1 for s in known if s.whole), sum(1 for s in known if s.out),
                     len(known), back, health)


__all__ = ["ENGINES_OUT_HEALTH", "GROUPS", "GROUP_LABEL", "GroupSeen", "Layout", "Picture", "SystemSeen", "layout", "picture"]
