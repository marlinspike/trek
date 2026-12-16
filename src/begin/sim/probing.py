"""[E] Where sensor probes and a hiding ship should go in a nebula: points worked out from public facts only.

Everything here reads what a side may know, the clouds (public) and its own contacts' last fixes, so the console
parser, the officers and the enemy AI can all share it. Nothing here sees a ship that is hidden.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Protocol

from .terrain import GAS_WARP, Cloud, Terrain

FAN_SPACING = 7000.0     # sensor probes fanned across a cloud stay this far apart (they see 4,000 each)
FAN_COUNT = 3            # probes in a fan ('probe the nebula')
PICKET_ABEAM = 1500.0    # a picket probe parks this far off our beam
HIDE_DEPTH = 1.4         # 'hide' runs this many fringe-depths into the gas (core = past one)
MIN_FAN_GAS = 0.5        # a lost contact whose last fix is at least this deep counts as lost in the gas
LEAD = 12.0              # cycles ahead of now a probe aims, for the time it takes to get there
RECKON_MAX = 60.0        # cycles at most that a lost ship is reckoned along her track
UNITS_PER_WARP = 100.0   # rules.units_per_warp: a ship's speed in world units a cycle, per warp

Point = tuple[float, float]


class Fix(Protocol):
    """A contact as one side knows it: what `ContactView` and the sim's own `Contact` both offer."""

    @property
    def x(self) -> float: ...
    @property
    def y(self) -> float: ...
    @property
    def visible(self) -> bool: ...
    @property
    def vx(self) -> float: ...
    @property
    def vy(self) -> float: ...
    @property
    def age(self) -> float: ...


def at_bearing(x: float, y: float, brg: float, rng: float) -> Point:
    """The point `rng` away on compass bearing `brg` from (x, y)."""
    a = math.radians(brg)
    return x + math.sin(a) * rng, y + math.cos(a) * rng


def picket_point(x: float, y: float, course: float, side: float = -1.0) -> Point:
    """Where a picket probe parks: `PICKET_ABEAM` off the beam (port by default), so it hears what we can't."""
    return at_bearing(x, y, course + 90.0 * side, PICKET_ABEAM)


def nearest_cloud(terrain: Terrain, x: float, y: float) -> Cloud | None:
    """The cloud we are in, else the one whose edge is closest."""
    if not terrain:
        return None
    inside = terrain.cloud_at(x, y)
    if inside is not None:
        return inside
    return max(terrain.clouds, key=lambda c: c.depth(x, y, exact=True))


def reckon(terrain: Terrain, c: Fix, ahead: float = LEAD) -> Point:
    """Where a ship lost in the gas should be by now (and `ahead` cycles on): along her track from her last fix, at
    her speed then, but no faster than the gas allows, for no longer than `RECKON_MAX`. She may have turned, so a
    search fans out round this point."""
    v = math.hypot(c.vx, c.vy)
    if v <= 1e-6:
        return c.x, c.y
    cap = GAS_WARP * UNITS_PER_WARP
    k = min(v, cap) / v * min(RECKON_MAX, c.age + ahead)
    px, py = c.x + c.vx * k, c.y + c.vy * k
    while terrain.gas(px, py) <= 0.0 and k > 0:          # she went in to hide: she stays in the gas
        k *= 0.7
        px, py = c.x + c.vx * k, c.y + c.vy * k
    return px, py


def lost_in_gas(terrain: Terrain, contacts: Iterable[Fix], x: float, y: float) -> list[Fix]:
    """Contacts we have lost in (or into) the gas, nearest first."""
    if not terrain:
        return []
    lost = [c for c in contacts if not c.visible and terrain.gas(c.x, c.y) > 0.0]
    return sorted(lost, key=lambda c: math.hypot(c.x - x, c.y - y))


def search_points(terrain: Terrain, c: Fix, spacing: float = FAN_SPACING) -> list[Point]:
    """[E] Three probes for one lost ship: where she should be, and out to each side of her track."""
    px, py = reckon(terrain, c)
    track = math.degrees(math.atan2(c.vx, c.vy)) if math.hypot(c.vx, c.vy) > 1e-6 else 0.0
    sides = [at_bearing(px, py, track + a, spacing) for a in (90.0, -90.0)]
    return [(px, py), *(q for q in sides if terrain.gas(*q) > 0.0)]


def _spaced(points: Iterable[Point], chosen: list[Point], n: int, spacing: float) -> list[Point]:
    for p in points:
        if len(chosen) >= n:
            break
        if all(math.hypot(p[0] - q[0], p[1] - q[1]) >= spacing for q in chosen):
            chosen.append(p)
    return chosen


def fan_points(terrain: Terrain, contacts: Iterable[Fix], x: float, y: float,
               n: int = FAN_COUNT, spacing: float = FAN_SPACING) -> list[Point]:
    """Where to send `n` sensor probes to search the nearest cloud: the last fixes of ships lost in the gas first,
    then the thick gas nearest us (the cores of the cloud's lobes and a ring round each), each at least `spacing`
    from the others: a ship that dives in is most often close to where she went in."""
    lost = lost_in_gas(terrain, contacts, x, y)
    chosen = _spaced([p for c in lost for p in search_points(terrain, c, spacing)], [], n, spacing)
    cloud = nearest_cloud(terrain, x, y)
    if cloud is None or len(chosen) >= n:
        return chosen
    cores = [(b.x, b.y) for b in cloud.blobs if b.r > cloud.fringe] or [(cloud.blobs[0].x, cloud.blobs[0].y)]
    ring = [at_bearing(cx, cy, k * 60.0, spacing) for cx, cy in cores for k in range(6)]
    deep = [p for p in [*cores, *ring] if cloud.density(*p) >= MIN_FAN_GAS]
    _spaced(sorted(deep, key=lambda p: math.hypot(p[0] - x, p[1] - y)), chosen, n, spacing)
    return chosen


def deep_point(terrain: Terrain, x: float, y: float) -> Point | None:
    """The nearest point at least `HIDE_DEPTH` fringes into gas, for 'hide': where we already are, if deep enough."""
    if not terrain:
        return None
    best: Point | None = None
    best_d = math.inf
    for cloud in terrain.clouds:
        want = cloud.fringe * HIDE_DEPTH
        if cloud.depth(x, y) >= want:
            return (x, y)
        for b in cloud.blobs:
            if b.r <= want:
                continue
            d = math.hypot(b.x - x, b.y - y)
            run = max(0.0, d - (b.r - want))          # straight in toward the lobe's centre
            p = (b.x, b.y) if d <= 1e-6 else (x + (b.x - x) * run / d, y + (b.y - y) * run / d)
            if run < best_d and cloud.depth(*p) >= want * 0.95:
                best, best_d = p, run
    return best


__all__ = [
    "FAN_COUNT", "FAN_SPACING", "HIDE_DEPTH", "MIN_FAN_GAS", "PICKET_ABEAM", "at_bearing", "deep_point",
    "fan_points", "lost_in_gas", "nearest_cloud", "picket_point", "reckon", "search_points",
]
