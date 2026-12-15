"""Close-up: the map draws a knife fight close in, then steps back out when it opens up again [E].

At the zoom a battle starts at, ships a few hundred units apart sit on the same few pixels: their art, names and
fire pile up, and a captain can't tell bow from stern. When an enemy comes inside `CLOSE_RANGE` of our ship, the map
eases in until every enemy that close is framed with room to spare, and eases back to the captain's own zoom once
the fight opens out past `OPEN_RANGE`, after a few seconds' pause so a ship's end is seen close in. It never zooms out further than the captain chose.

The captain's hand always wins: zooming with the wheel or the keys during a close-up hands the camera back to them
until the fight has opened out. It only acts while the map follows our ship, and it can be turned off in Settings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

CLOSE_RANGE = 3000.0      # an enemy this close makes it a knife fight
OPEN_RANGE = 4200.0       # and the close-up ends once every enemy is this far off again (no flicker at the edge)
FRAME_MARGIN = 450.0      # world units of room kept round the farthest enemy framed
MAX_CLOSE_ZOOM = 0.25     # pixels per unit: closer than this the ships' art swamps the gap between them
EASE = 1.6                # how quickly the zoom settles (per second, in log terms)
ZOOM_GAIN = 1.15          # the fight must need at least this much more zoom before the map moves at all
LINGER = 3.0              # seconds the map stays close after the last close enemy is gone: her end is worth seeing
# [E] once close in, the view is held: it widens at once when an enemy would leave the frame, but closes in further
# only when the fight wants clearly more zoom (HOLD_IN) for a while (HOLD_SETTLE). Without this the map breathed
# in and out every few seconds in a crowded fight, as ships wheeled and cards came and went (Reuben, 2026-12-15)
HOLD_IN = 1.35
HOLD_OUT = 0.92           # the fight needs this much less zoom before the view widens (the margin absorbs the rest)
HOLD_SETTLE = 2.5


@dataclass
class CloseUp:
    enabled: bool = True
    active: bool = False            # the map is drawn close in for a knife fight
    base: float | None = None       # the zoom the captain had, to go back to
    released: bool = False          # the captain took the camera during this fight: leave it alone until it opens
    quiet: float = 0.0              # seconds since an enemy was last inside OPEN_RANGE
    held: float | None = None       # the zoom the close-up holds
    closer_for: float = 0.0         # seconds the fight has wanted a clearly closer view

    def want(self, half_w: float, half_h: float, me: tuple[float, float],
             foes: list[tuple[float, float]]) -> tuple[float | None, float]:
        """(the zoom that frames every enemy inside CLOSE_RANGE, or None; the nearest enemy's distance)."""
        if not foes:
            return None, math.inf
        dists = [math.hypot(x - me[0], y - me[1]) for x, y in foes]
        nearest = min(dists)
        close = [(x, y) for (x, y), d in zip(foes, dists) if d <= CLOSE_RANGE]
        if not close:
            return None, nearest
        reach_x = max(abs(x - me[0]) for x, _ in close) + FRAME_MARGIN
        reach_y = max(abs(y - me[1]) for _, y in close) + FRAME_MARGIN
        return min(MAX_CLOSE_ZOOM, half_w / reach_x, half_h / reach_y), nearest

    def step(self, zoom: float, dt: float, half_w: float, half_h: float, me: tuple[float, float] | None,
             foes: list[tuple[float, float]]) -> float:
        """The zoom to draw this frame, given the one drawn last frame."""
        if not self.enabled or me is None:
            return self._ease_home(zoom, dt)
        want, nearest = self.want(half_w, half_h, me, foes)
        self.quiet = self.quiet + dt if nearest > OPEN_RANGE else 0.0
        if nearest > OPEN_RANGE:
            self.released = False
        if self.released:
            return zoom
        if not self.active:
            if want is None or want < zoom * ZOOM_GAIN:
                return zoom
            self.active, self.base = True, zoom
        if want is None and nearest > OPEN_RANGE:
            if self.quiet < LINGER:
                return zoom                 # [E] she has just died (or broken away): hold the view on the moment
            return self._ease_home(zoom, dt)
        need = max(self.base or zoom, want if want is not None else (self.held or zoom))
        return _ease(zoom, self._hold(need, dt), dt)

    def _hold(self, need: float, dt: float) -> float:
        """The zoom to hold, given what the fight needs this frame (see HOLD_IN)."""
        if self.held is None or need < self.held * HOLD_OUT:
            self.held, self.closer_for = need, 0.0
        elif need > self.held * HOLD_IN:
            self.closer_for += dt
            if self.closer_for >= HOLD_SETTLE:
                self.held, self.closer_for = need, 0.0
        else:
            self.closer_for = 0.0
        return self.held

    def captain_zoomed(self, zoom: float) -> None:
        """The captain zoomed by hand: during a close-up, the camera is theirs until the fight opens out."""
        if self.active:
            self.active, self.base, self.released, self.held = False, None, True, None

    def _ease_home(self, zoom: float, dt: float) -> float:
        self.held, self.closer_for = None, 0.0
        if not self.active or self.base is None:
            self.active = False
            return zoom
        z = _ease(zoom, self.base, dt)
        if abs(math.log(z / self.base)) < 0.01:
            z, self.active, self.base = self.base, False, None
        return z


def _ease(zoom: float, target: float, dt: float) -> float:
    k = min(1.0, dt * EASE)
    return math.exp(math.log(zoom) + (math.log(target) - math.log(zoom)) * k)


__all__ = ["CLOSE_RANGE", "CloseUp", "OPEN_RANGE"]
