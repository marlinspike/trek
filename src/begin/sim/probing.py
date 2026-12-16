"""[E] Where sensor probes and a hiding ship should go in a nebula: points worked out from public facts only.

Everything here reads what a side may know, the clouds (public) and its own contacts' last fixes, so the console
parser, the officers and the enemy AI can all share it. Nothing here sees a ship that is hidden.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Protocol

from .terrain import Cloud, Terrain

FAN_SPACING = 7000.0     # sensor probes fanned across a cloud stay this far apart (they see 4,000 each)
FAN_COUNT = 3            # probes in a fan ('probe the nebula')
PICKET_ABEAM = 1500.0    # a picket probe parks this far off our beam
HIDE_DEPTH = 1.4         # 'hide' runs this many fringe-depths into the gas (core = past one)
MIN_FAN_GAS = 0.5        # a lost contact whose last fix is at least this deep counts as lost in the gas

Point = tuple[float, float]


class Fix(Protocol):
    """A contact as one side knows it: what `ContactView` and the sim's own `Contact` both offer."""

    @property
    def x(self) -> float: ...
    @property
    def y(self) -> float: ...
    @property
    def visible(self) -> bool: ...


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


def lost_in_gas(terrain: Terrain, contacts: Iterable[Fix], x: float, y: float) -> list[Point]:
    """Last fixes of contacts we have lost inside gas, nearest first."""
    if not terrain:
        return []
    pts = [(c.x, c.y) for c in contacts if not c.visible and terrain.gas(c.x, c.y) >= MIN_FAN_GAS]
    return sorted(pts, key=lambda p: math.hypot(p[0] - x, p[1] - y))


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
    chosen = _spaced(lost_in_gas(terrain, contacts, x, y), [], n, spacing)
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
    "fan_points", "lost_in_gas", "nearest_cloud", "picket_point",
]
