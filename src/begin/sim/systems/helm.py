"""Helm: warp acceleration, turning, pursue/elude, movement [R §2]."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ...core.angles import bearing, norm360, turn_delta
from ..terrain import SILENT_WARP
from ..ship import HelmMode, Ship

if TYPE_CHECKING:
    from ..world import World


HIDE_ARRIVED = 1500.0   # [E] 'hide': this close to the deep point counts as there
KEEP_BAND = 0.15     # [E] pursue/elude "at" a range: the share either side of it the helm lets the range drift


def update_helm(world: World, ship: Ship, dt: float) -> None:
    rules = world.rules
    cls = ship.cls

    # pursue / elude re-aim at the (sensor-apparent) target position
    if ship.helm_mode != HelmMode.COURSE and ship.helm_target is not None:
        pos = world.apparent_position(ship.side, ship.helm_target)
        if pos is None:
            ship.helm_mode = HelmMode.COURSE
            ship.helm_target = None
        else:
            b = bearing(pos[0] - ship.x, pos[1] - ship.y)
            keep = ship.helm_keep
            if keep is not None:
                # [E] hold the range: close when beyond the band, open when inside it, and circle her within it
                d = math.hypot(pos[0] - ship.x, pos[1] - ship.y)
                if d > keep * (1.0 + KEEP_BAND):
                    ship.desired_course = b
                elif d < keep * (1.0 - KEEP_BAND):
                    ship.desired_course = norm360(b + 180.0)
                else:
                    left, right = norm360(b - 90.0), norm360(b + 90.0)
                    ship.desired_course = left if abs(turn_delta(ship.course, left)) <= abs(turn_delta(ship.course, right)) \
                        else right
            else:
                ship.desired_course = b if ship.helm_mode == HelmMode.PURSUE else norm360(b + 180.0)

    if ship.hide_at is not None:
        _run_to_cover(world, ship)

    # desired warp clamp [R]: [-1, max attainable]
    maxw = ship.max_attainable_warp
    if world.terrain:
        maxw = world.terrain.speed_cap(ship.x, ship.y, maxw)   # [E] impulse only in a nebula's gas
    if ship.silent:
        maxw = min(maxw, SILENT_WARP)                            # [E] silent running
    desired = max(rules.min_warp if maxw > 0 else 0.0, min(ship.desired_warp, maxw))
    diff = desired - ship.warp
    if abs(diff) < rules.warp_snap:
        ship.warp = desired
    elif desired <= 1.0 and ship.warp <= 1.0:
        # [R] instant below warp 1; [E] we still ramp over one tick-sized step for smooth motion
        ship.warp = desired
    elif diff > 0:
        rate = cls.w1accel / ship.warp if ship.warp >= 1.0 else cls.w1accel
        ship.warp += min(rate * dt, diff)
    else:
        ship.warp -= min(cls.decel * dt, -diff)

    # turning [R]: w1turn / warp per cycle, shortest way.
    # [E] at warp <= 1 Begin snaps instantly; we turn at the warp-1 rate so
    # real-time motion stays continuous (most classes still turn in < 2 s).
    d = turn_delta(ship.course, ship.desired_course)
    if d != 0.0:
        if cls.w1turn <= 0.0:
            return
        rate = cls.w1turn / max(abs(ship.warp), 1.0) * dt
        if abs(d) <= rate:
            ship.course = norm360(ship.desired_course)
        else:
            ship.course = norm360(ship.course + math.copysign(rate, d))


def _run_to_cover(world: World, ship: Ship) -> None:
    """[E] 'hide': steer for the deep point; once there (or deep enough on the way), slow to warp 1 and stop steering."""
    hx, hy = ship.hide_at  # type: ignore[misc]
    deep = world.gas(ship.x, ship.y) >= 1.0
    if deep and (math.hypot(hx - ship.x, hy - ship.y) < HIDE_ARRIVED or world.gas(hx, hy) <= world.gas(ship.x, ship.y)):
        ship.hide_at = None
        ship.desired_warp = min(ship.desired_warp, SILENT_WARP)
        world.say(ship, "We're in deep gas, Captain. Slowing to warp 1.", "info", speaker="Helm")
        return
    ship.desired_course = bearing(hx - ship.x, hy - ship.y)


def move_ship(world: World, ship: Ship, dt: float) -> None:
    if ship.docked_to is not None:
        host = world.ships.get(ship.docked_to)
        if host is not None:
            ship.x, ship.y = host.x, host.y
            ship.warp = 0.0
            return
    v = ship.warp * world.rules.units_per_warp * dt
    r = math.radians(ship.course)
    ship.x += math.sin(r) * v
    ship.y += math.cos(r) * v
