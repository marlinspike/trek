"""Nebulae: clouds of gas a battle can be fought in, around and through [E].

A cloud is a few overlapping soft circles (`Blob`s), laid out once for a battle. Its density runs from 0 at the
outer edge, through a fringe `fringe` units deep, to 1 in the core; every effect scales with it, so nothing
switches on suddenly at a line:

* **Impulse only.** A ship's best speed falls from her own maximum at the edge to `GAS_WARP` in the core
  (`speed_cap`). Nobody can leave the battle from inside a cloud.
* **Sensors.** Ship sensors see nothing of a ship deep in the gas, at any range, and a sensor line that crosses
  dense gas is blocked, so a ship inside is blind to everything outside too (`concealment`). In the thin outer
  fringe a ship shows only as a hazy, unidentified contact. Only a sensor probe close by (`PROBE_SIGHT`) or a
  tachyon burst (`Ship.gas_lit`) sees into the gas (sim/systems/sensors.py).
* **Kind.** `dust` touches sensors and speed only; `ion` (a scenario names it) also holds shields down
  (a later phase).

Both sides play by the same rules: an AI captain sees only what its side's sensors show, so no one cheats
through a cloud. The shapes are plain data (the screens draw them from `Cloud.blobs`), and everything here is
pure arithmetic, cheap enough to ask for every ship and every sensor line each tick.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

KINDS = ("dust", "ion")
GAS_WARP = 3.0              # best speed in the core: impulse ("warp" is the tactical speed scale)
DEFAULT_FRINGE = 5000.0     # how deep the thin outer edge is, in world units
HIDDEN_AT = 0.5             # a ship this deep in the gas (density) is invisible to ship sensors
PROBE_SIGHT = 4000.0        # a sensor probe sees any ship in the gas within this
SILENT_SIGHT = 2000.0       # ... or within this, if she is running silent
PROBE_LISTEN = 120.0        # seconds a sensor probe listens where it stops, then goes dark
PROBE_NOTICE = 1500.0       # an enemy ship notices a stopped (listening) probe only this close
SILENT_WARP = 1.0           # the fastest a ship running silent goes
GLIMPSE_RANGE = 8000.0      # a crew may catch a fleeting fix on a ship hidden in the gas only this close
GLIMPSE_RATE = 0.06         # chance a cycle of a glimpse at point-blank, by the best crew, of a ship at speed
GLIMPSE_CYCLES = 3.0        # how long a glimpse holds: long enough to launch a spread at it
GLIMPSE_SILENT = 0.08       # a silent ship is this much harder to glimpse: next to impossible
BLOCKING_CHORD = 4000.0     # a sensor line through this much dense gas sees nothing beyond it


@dataclass(frozen=True)
class Blob:
    x: float
    y: float
    r: float


@dataclass(frozen=True)
class CloudDef:
    """A cloud as written in a preset, a tour stop or a mission: explicit blobs, or a centre, a size and a seed
    from which the blobs are laid out (the same seed always gives the same cloud)."""

    name: str = "nebula"
    kind: str = "dust"
    blobs: tuple[Blob, ...] = ()
    center: tuple[float, float] = (0.0, 0.0)
    size: float = 80000.0          # roughly how far across, edge to edge
    seed: int = 1
    fringe: float = DEFAULT_FRINGE

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"Unknown nebula kind '{self.kind}' (expected one of {', '.join(KINDS)}).")
        if self.fringe <= 0:
            raise ValueError("A nebula's fringe must be deeper than 0.")

    @staticmethod
    def from_dict(d: dict[str, Any]) -> CloudDef:
        blobs = tuple(Blob(float(b[0]), float(b[1]), float(b[2])) for b in d.get("blobs", ()))
        c = d.get("center", (0.0, 0.0))
        return CloudDef(name=str(d.get("name", "nebula")), kind=str(d.get("kind", "dust")), blobs=blobs,
                        center=(float(c[0]), float(c[1])), size=float(d.get("size", 80000.0)),
                        seed=int(d.get("seed", 1)), fringe=float(d.get("fringe", DEFAULT_FRINGE)))

    def build(self) -> Cloud:
        return Cloud(self.name, self.kind, self.blobs or lay_out(self.center, self.size, self.seed), self.fringe)


def lay_out(center: tuple[float, float], size: float, seed: int) -> tuple[Blob, ...]:
    """A natural-looking cloud about `size` across: one large body and a ring of smaller lobes round it, each
    lobe reaching out a different way, so no two clouds have the same outline."""
    rng = random.Random(seed)
    cx, cy = center
    body = size * 0.30
    out = [Blob(cx, cy, body)]
    lobes = rng.randint(4, 6)
    turn = rng.uniform(0.0, 360.0)
    for i in range(lobes):
        a = math.radians(turn + 360.0 * i / lobes + rng.uniform(-22.0, 22.0))
        r = size * rng.uniform(0.15, 0.22)
        reach = (size / 2.0 - r) * rng.uniform(0.75, 1.0)
        out.append(Blob(cx + math.sin(a) * reach, cy + math.cos(a) * reach, r))
    return tuple(out)


@dataclass
class Cloud:
    name: str
    kind: str
    blobs: tuple[Blob, ...]
    fringe: float = DEFAULT_FRINGE
    _box: tuple[float, float, float, float] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._box = (min(b.x - b.r for b in self.blobs), min(b.y - b.r for b in self.blobs),
                     max(b.x + b.r for b in self.blobs), max(b.y + b.r for b in self.blobs))

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(left, bottom, right, top) in world units: nothing of the cloud lies outside."""
        return self._box

    def depth(self, x: float, y: float, exact: bool = False) -> float:
        """How far inside the cloud the point is, in world units (negative: outside). The blobs join smoothly
        where they overlap, so the edge has no notches where two lobes meet. Outside its bounds the answer is
        only "outside" (-1) unless `exact` asks how far."""
        x0, y0, x1, y1 = self._box
        if not exact and (x < x0 or x > x1 or y < y0 or y > y1):
            return -1.0
        best = -math.inf
        total = 0.0
        k = self.fringe * 0.25   # how softly two lobes melt together where they meet
        for b in self.blobs:
            d = b.r - math.hypot(x - b.x, y - b.y)
            best = max(best, d)
            total += math.exp(d / k)
        return k * math.log(total) if total > 0 else best   # smooth maximum: the lobes melt into each other

    def density(self, x: float, y: float) -> float:
        """0 outside and at the edge, rising across the fringe to 1 in the core."""
        t = self.depth(x, y) / self.fringe
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        return t * t * (3.0 - 2.0 * t)

    def chord(self, ax: float, ay: float, bx: float, by: float) -> float:
        """How much of the line a→b runs through dense gas (past the middle of the fringe), in world units.
        Overlapping lobes count twice: it is all gas either way, and the sum stays cheap."""
        x0, y0, x1, y1 = self._box
        if max(ax, bx) < x0 or min(ax, bx) > x1 or max(ay, by) < y0 or min(ay, by) > y1:
            return 0.0
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length <= 0.0:
            return 0.0
        ux, uy = dx / length, dy / length
        total = 0.0
        for b in self.blobs:
            core = b.r - self.fringe / 2.0
            if core <= 0:
                continue
            t = (b.x - ax) * ux + (b.y - ay) * uy          # along the line to the point nearest the centre
            px, py = ax + ux * t - b.x, ay + uy * t - b.y
            miss2 = px * px + py * py
            if miss2 >= core * core:
                continue
            half = math.sqrt(core * core - miss2)
            lo, hi = max(0.0, t - half), min(length, t + half)
            if hi > lo:
                total += hi - lo
        return total


@dataclass
class Terrain:
    """Every cloud in a battle, and the questions the rest of the simulation asks of them."""

    clouds: list[Cloud] = field(default_factory=list)

    @staticmethod
    def of(defs: Iterable[CloudDef]) -> Terrain:
        return Terrain([d.build() for d in defs])

    def __bool__(self) -> bool:
        return bool(self.clouds)

    def gas(self, x: float, y: float) -> float:
        """Density of the gas at a point: the thickest cloud there (0 in open space)."""
        best = 0.0
        for c in self.clouds:
            d = c.density(x, y)
            if d > best:
                best = d
                if best >= 1.0:
                    break
        return best

    def cloud_at(self, x: float, y: float) -> Cloud | None:
        """The cloud the point is in (its thickest, if two overlap), or None in open space."""
        best, out = 0.0, None
        for c in self.clouds:
            d = c.density(x, y)
            if d > best:
                best, out = d, c
        return out

    def speed_cap(self, x: float, y: float, max_warp: float) -> float:
        """A ship's best speed at a point: her own maximum in open space, falling to `GAS_WARP` in the core."""
        d = self.gas(x, y)
        if d <= 0.0 or max_warp <= GAS_WARP:
            return max_warp
        return max_warp + (GAS_WARP - max_warp) * d

    def opacity(self, ax: float, ay: float, bx: float, by: float) -> float:
        """0..1: how much dense gas lies on the sensor line a→b (1 = it sees nothing through it)."""
        total = 0.0
        for c in self.clouds:
            total += c.chord(ax, ay, bx, by)
            if total >= BLOCKING_CHORD:
                return 1.0
        return total / BLOCKING_CHORD

    def concealment(self, ax: float, ay: float, bx: float, by: float, target_gas: float) -> float:
        """0..1: how well the gas hides a ship at b from ship sensors at a. 1 (deep in the gas, or behind it):
        not seen at all; between: a hazy, unidentified return; 0: the gas plays no part."""
        if target_gas >= HIDDEN_AT:
            return 1.0
        return max(target_gas / HIDDEN_AT, self.opacity(ax, ay, bx, by))


def cloud_defs(items: Sequence[dict[str, Any]] | None) -> tuple[CloudDef, ...]:
    """Clouds from TOML tables (`[[preset.cloud]]` and the like)."""
    return tuple(CloudDef.from_dict(d) for d in (items or ()))


__all__ = ["BLOCKING_CHORD", "Blob", "Cloud", "CloudDef", "GAS_WARP", "HIDDEN_AT", "KINDS", "PROBE_LISTEN", "PROBE_NOTICE",
           "PROBE_SIGHT", "SILENT_SIGHT", "GLIMPSE_RANGE", "GLIMPSE_RATE", "GLIMPSE_CYCLES", "GLIMPSE_SILENT", "SILENT_WARP", "Terrain", "cloud_defs", "lay_out"]
