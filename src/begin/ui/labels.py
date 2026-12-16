"""Where ships' names go on the map, so a crowded fight stays readable [E].

Every name on the map asks for a spot beside its ship; once every hull is drawn, the asks are placed in order
of how much they matter: our own ship, the target and the selected ally first, then the rest, nearest to us
first. Each name tries the places round its ship (right, left, the four corners, then a row further out) and
takes the first that covers no other name, no other ship and none of the map's own writing. Every name whose
place from last frame is still clear holds it before any name looks for a new one, and a name that must move
would rather stay on the same side of its ship, so names don't hop about as ships move. A name with
nowhere clear to go is left out (its ship is still drawn, and the contacts list has it), except the ones that
matter most, which are pushed down a row at a time until they fit.

Pure geometry: no drawing, so it is quick to test.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import pygame

GAP = 2                # pixels kept between two names
EDGE = 4               # pixels kept from the map's edge
NAME_ROW = 8           # a name sits this far above its ship's centre line
HULL_COST = 1.0        # a name over another ship's hull
OWN_COST = 3.0         # a name over its own ship (only when pushed in by the map's edge)
SLOT_COST = 0.02       # a little for each place further down the list, so the first clear one wins
KEEP_BONUS = 1.5       # the place a name had last frame, while it is still clear: worth a hull passing under it
EDGE_SLACK = 40        # [E] pixels a named ship may stray past the map's edge or under a card before her name goes
SETTLE_FRAMES = 20     # [E] a name that has just moved stays put this many frames while its place is clear
SIDE_COST = 0.6        # [E] a name that must move would rather stay on the same side of its ship than swap sides


@dataclass(frozen=True, slots=True)
class Ask:
    """A name that wants a place. `x`, `y`: her centre on screen; `clear`: how far from her centre the name
    must start to clear her art; `reach`: the right-most member of her group, if she names one."""
    key: int
    x: float
    y: float
    clear: float
    w: int
    h: int
    rank: tuple[float, ...] = (9.0,)
    must: bool = False
    reach: float | None = None


@dataclass(frozen=True, slots=True)
class Spot:
    x: int
    y: int
    w: int
    h: int
    slot: int

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, self.y, self.w, self.h)

    @property
    def right_side(self) -> bool:
        return _right(self.slot)


def _right(slot: int) -> bool:
    """Whether a place (by its number in `slots`) is on the right of its ship."""
    return slot in (0, 2, 3, 6, 7, 10)


def slots(a: Ask) -> list[tuple[int, float, float]]:
    """The places a name may go, in the order it tries them, by a fixed number (so a name can keep its place)."""
    c, w, h = a.clear, a.w, a.h
    rx = max(a.x, a.reach if a.reach is not None else a.x) + c        # right of her (and of her group)
    lx = a.x - c - w
    top = a.y - NAME_ROW
    d = c * 0.7
    step = h + GAP
    return [(0, rx, top), (1, lx, top),
            (2, a.x + d, a.y - d - h), (3, a.x + d, a.y + d), (4, a.x - d - w, a.y - d - h), (5, a.x - d - w, a.y + d),
            (6, rx, top + step), (7, rx, top - step), (8, lx, top + step), (9, lx, top - step),
            (10, rx, top + 2 * step), (11, lx, top + 2 * step)]


def _hull_hit(r: pygame.Rect, x: float, y: float, rad: float) -> bool:
    nx = min(max(x, r.left), r.right)
    ny = min(max(y, r.top), r.bottom)
    return (nx - x) ** 2 + (ny - y) ** 2 < rad * rad


@dataclass
class Placer:
    """Places a frame's names; remembers where each went, so it can keep its place next frame."""
    last: dict[int, int] = field(default_factory=dict)
    moved: dict[int, int] = field(default_factory=dict)    # [E] the frame each name last changed its place
    frame: int = 0

    def place(self, asks: list[Ask], area: pygame.Rect, hulls: list[tuple[int, float, float, float]],
              keep_out: Sequence[pygame.Rect] = ()) -> dict[int, Spot]:
        """A spot for each name that has one. `hulls`: (key, x, y, radius) of every ship drawn."""
        placed: dict[int, Spot] = {}
        taken: list[pygame.Rect] = []
        self.frame += 1
        # [E] a name already on the map keeps its claim before a name that wasn't: in a crowded fight names came
        # and went about twice a second as ships wheeled past each other (Reuben, 2026-12-15)
        order = sorted(asks, key=lambda a: (not a.must, a.key not in self.last, a.rank, a.key))
        order = [a for a in order if self._on_map(a, area, keep_out)]
        # [E] then every name whose place is still clear holds it, before any name looks for a new one: else a
        # name that had to move took the place of one that didn't, and that one moved too (a chain of hops)
        for a in order:
            spot = self._kept(a, area, hulls, keep_out, taken)
            if spot is not None:
                placed[a.key] = spot
                taken.append(spot.rect.inflate(GAP, GAP))
        for a in order:
            if a.key in placed:
                continue
            spot = self._best(a, area, hulls, keep_out, taken)
            if spot is None and a.must:
                spot = self._pushed(a, area, taken + list(keep_out))
            if spot is None:
                continue
            placed[a.key] = spot
            taken.append(spot.rect.inflate(GAP, GAP))
        for k, sp in placed.items():
            if self.last.get(k) != sp.slot:
                self.moved[k] = self.frame
        self.last = {k: s.slot for k, s in placed.items()}
        return placed

    def _on_map(self, a: Ask, area: pygame.Rect, keep_out: Sequence[pygame.Rect]) -> bool:
        """Whether her name may show at all: her ship is on the map and not under a card. A name already on the
        map goes only once its ship is clearly gone [E]."""
        slack = -EDGE_SLACK if a.key in self.last else 0
        if not area.inflate(-2 * slack, -2 * slack).collidepoint(a.x, a.y):
            return False                     # off the map: no half a name cut by its edge
        return not any(k.inflate(2 * slack, 2 * slack).collidepoint(a.x, a.y) for k in keep_out)

    def _kept(self, a: Ask, area: pygame.Rect, hulls: list[tuple[int, float, float, float]],
              keep_out: Sequence[pygame.Rect], taken: list[pygame.Rect]) -> Spot | None:
        """The place her name had last frame, if it is still clear of names, cards and her own ship, with at
        most one other hull under it (one passing ship is not worth a hop) [E]."""
        kept = self.last.get(a.key)
        if kept is None:
            return None
        slot, x, y = next(t for t in slots(a) if t[0] == kept)
        r = _fit(pygame.Rect(int(x), int(y), a.w, a.h), area)
        if r.collidelist(taken) >= 0 or r.collidelist(keep_out) >= 0:
            return None
        under = [key for key, hx, hy, hr in hulls if _hull_hit(r, hx, hy, hr)]
        if a.key in under or len(under) > 1:
            return None
        return Spot(r.x, r.y, r.w, r.h, slot)

    def _best(self, a: Ask, area: pygame.Rect, hulls: list[tuple[int, float, float, float]],
              keep_out: Sequence[pygame.Rect], taken: list[pygame.Rect]) -> Spot | None:
        best: tuple[float, Spot] | None = None
        kept = self.last.get(a.key)
        settling = kept is not None and self.frame - self.moved.get(a.key, -SETTLE_FRAMES) < SETTLE_FRAMES
        for i, (slot, x, y) in enumerate(slots(a)):
            r = _fit(pygame.Rect(int(x), int(y), a.w, a.h), area)
            if r.collidelist(taken) >= 0 or r.collidelist(keep_out) >= 0:
                continue                     # never over another name, nor over a card or the map's writing
            if settling and slot == kept:
                return Spot(r.x, r.y, r.w, r.h, slot)     # it has only just moved: hold it while it is clear
            cost = i * SLOT_COST - (KEEP_BONUS if slot == kept else 0.0)
            if kept is not None and _right(slot) != _right(kept):
                cost += SIDE_COST
            for key, hx, hy, hr in hulls:
                if _hull_hit(r, hx, hy, hr):
                    cost += OWN_COST if key == a.key else HULL_COST
            if best is None or cost < best[0]:
                best = (cost, Spot(r.x, r.y, r.w, r.h, slot))
        return best[1] if best is not None else None

    @staticmethod
    def _pushed(a: Ask, area: pygame.Rect, taken: list[pygame.Rect]) -> Spot | None:
        """A name that must show: on her right, pushed down past the names and cards in the way (or up, at the
        map's foot). None when there is no clear line for it at all."""
        slot, x, y = slots(a)[0]
        r = _fit(pygame.Rect(int(x), int(y), a.w, a.h), area)
        for _ in range(16):
            hit = r.collidelist(taken)
            if hit < 0:
                break
            r.top = taken[hit].bottom + 1
        if r.bottom > area.bottom - GAP:
            r.bottom = area.bottom - GAP
            for _ in range(16):
                hit = r.collidelist(taken)
                if hit < 0:
                    break
                r.bottom = taken[hit].top - 1
        if r.collidelist(taken) >= 0 or not area.contains(r):
            return None
        return Spot(r.x, r.y, r.w, r.h, slot)


def _fit(r: pygame.Rect, area: pygame.Rect) -> pygame.Rect:
    r.left = max(area.left + EDGE, min(r.left, area.right - EDGE - r.width))
    r.top = max(area.top + GAP, min(r.top, area.bottom - GAP - r.height))
    return r


def fade(n_names: int, distance: float, must: bool, near: float, far: float) -> float:
    """How much a name fades (0 none, up to `FADE_MAX`): only in a crowded fight, and more the farther the ship
    is from ours. A quiet map, and the names that matter most, never fade."""
    if must:
        return 0.0
    crowd = min(1.0, max(0.0, (n_names - CROWD_FROM) / CROWD_SPAN))
    away = min(1.0, max(0.0, (distance - near) / max(1.0, far - near)))
    return FADE_MAX * crowd * away


CROWD_FROM = 6        # names on the map before any of them fade
CROWD_SPAN = 6        # ... and how many more before distant ones fade fully
FADE_MAX = 0.55


__all__ = ["Ask", "Placer", "Spot", "fade", "slots"]
