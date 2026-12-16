"""Where a card on the map goes [E]: an officer's spoken line or proposal sits low and centred on the map unless
that would cover a ship or the scale bar, and then it moves to the next calm spot that covers less.

The spots, in order of preference: low in the middle, low to the right, low to the left, high in the middle.
Covering our own ship or her target costs far more than covering any other ship, so a card never hides those
two while any spot is clear of them; and the first spot that covers nothing wins, so a card does not wander
about while the ships move round it.
"""

from __future__ import annotations

from collections.abc import Sequence

import pygame

MUST = 100.0          # the cost of covering our ship or her target, against 1 for any other ship
CLEARANCE = 26        # pixels kept between a card and the centre of what it keeps clear of (a hull, not a point)
LOW = 18              # a low card's gap above the map's bottom edge
HIGH = 84             # a high card's gap below the map's top edge (clear of the banners there)


def spots(size: tuple[int, int], area: pygame.Rect) -> list[pygame.Rect]:
    """The places a card of `size` may sit in `area`, best first."""
    w, h = size
    out = []
    for kind in ("mid", "right", "left", "top"):
        box = pygame.Rect(0, 0, w, h)
        if kind == "mid":
            box.midbottom = (area.centerx, area.bottom - LOW)
        elif kind == "right":
            box.bottomright = (area.right - LOW, area.bottom - LOW)
        elif kind == "left":
            box.bottomleft = (area.left + LOW, area.bottom - LOW)
        else:
            box.midtop = (area.centerx, area.y + HIGH)
        out.append(box)
    return out


def place(size: tuple[int, int], area: pygame.Rect, must: Sequence[tuple[float, float]],
          ships: Sequence[tuple[float, float]] = (), avoid: Sequence[pygame.Rect] = ()) -> pygame.Rect:
    """The best spot for a card: `must` are screen points it may never cover if it can help it (our ship, her
    target), `ships` the other ships, `avoid` rects such as the scale bar."""
    best: pygame.Rect | None = None
    best_cost = float("inf")
    for box in spots(size, area):
        room = box.inflate(2 * CLEARANCE, 2 * CLEARANCE)
        cost = (MUST * sum(room.collidepoint(p) for p in must) + sum(room.collidepoint(p) for p in ships)
                + sum(1 for r in avoid if room.colliderect(r)))
        if cost == 0:
            return box
        if cost < best_cost:
            best, best_cost = box, cost
    assert best is not None
    return best
