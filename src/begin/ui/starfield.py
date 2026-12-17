"""Faint stars far beyond the battle, as seen from our own ship.

The stars never slide as the map pans or follows a ship: they turn as we turn, drift back past us with the square
of our warp (still at low warp), stretch into streaks from warp 5, and after a run at streaking speed we are
somewhere else, so a new sky fades in under the streaks. The Godot screen's sky (godot/scenes/battle.gd `_sky`,
shaders/nebula.gdshader) moves by the same numbers.
"""

from __future__ import annotations

import math
import random

import pygame
from . import gfx

STAR_TILE = 512           # pixels: the starfield repeats at this size
STAR_LAYERS = ((0.004, 110, 0.4), (0.009, 50, 0.6), (0.016, 20, 0.85))   # (parallax px/unit, stars per tile, brightness)
NEBULA_TILE = 1024        # pixels: the faint gas behind the stars repeats at this size
NEBULA_PARALLAX = 0.002   # it is further off than any star: it hardly moves as the view pans
NEBULA_SEED = 1764
_NEBULAE: dict[tuple[int, int, int], pygame.Surface] = {}   # built once, shared
# (cells across the tile, tint at full density): broad clouds of two colours, and finer wisps through them
NEBULA_LAYERS = ((5, (11, 4, 19)), (7, (2, 12, 16)), (19, (5, 5, 10)))


def _soft_noise(rng: random.Random, cells: int, size: int) -> pygame.Surface:
    """Grey cloud that tiles seamlessly: a `cells` × `cells` random grid, smoothly interpolated with wrap-round
    at an eighth of the size, then blown up as a ring of copies and cut from the middle (a whole number of
    pixels per sample, so the cut edges line up exactly with the copies beside them)."""
    grid = [[rng.random() ** 2.2 for _ in range(cells)] for _ in range(cells)]   # mostly dark, the odd bright patch
    n = size // 8
    small = gfx.Surface((n, n))
    for y in range(n):
        fy = y * cells / n
        y0 = int(fy)
        ty = (1 - math.cos((fy - y0) * math.pi)) / 2
        row0, row1 = grid[y0 % cells], grid[(y0 + 1) % cells]
        for x in range(n):
            fx = x * cells / n
            x0 = int(fx)
            tx = (1 - math.cos((fx - x0) * math.pi)) / 2
            a = row0[x0 % cells] + (row0[(x0 + 1) % cells] - row0[x0 % cells]) * tx
            b = row1[x0 % cells] + (row1[(x0 + 1) % cells] - row1[x0 % cells]) * tx
            v = int(255 * (a + (b - a) * ty))
            small.set_at((x, y), (v, v, v))
    ring = gfx.Surface((n * 3, n * 3))
    for gy in range(3):
        for gx in range(3):
            ring.blit(small, (gx * n, gy * n))
    blur = getattr(pygame.transform, "gaussian_blur", None)    # pygame-ce 2.2+: rounds off the grid's corners
    if blur is not None:
        ring = blur(ring, max(2, n // cells // 2))
    big = gfx.transform.smoothscale(ring, (size * 3, size * 3))
    return big.subsurface((size, size, size, size)).copy()


SKY_DRIFT = 0.0006       # screen heights a cycle at warp 1 for the nearest stars (× warp²)
SKY_STREAK = 0.035       # the nearest stars' tails at warp 9, screen heights
SKY_EASE = 1.5           # how quickly the sky takes up a change of warp, per cycle
SKY_TURN = 4.0           # how closely it follows our course through a turn, per cycle
SKY_JUMP = 4.0           # cycles of streaking before we are somewhere else
SKY_FADE = 2.0           # cycles the new sky takes to fade in
SKY_DEPTH = (0.17, 0.42, 1.0)   # far, middle and near layers: how much of the near layer's drift and tail each has


def _smoothstep(a: float, b: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _copies(v: float, reach: float) -> list[float]:
    """Where a coordinate in [0, 1) repeats within ±reach."""
    return [v + k for k in range(math.ceil(-reach - v), math.floor(reach - v) + 1)]


class SkyMotion:
    """Where the sky stands as seen from our ship: its turn, how far it has drifted back past us, its tails, and
    which sky we are in. Fed our warp and course and the game clock each frame; a paused clock holds it."""

    def __init__(self) -> None:
        self._restart()

    def _restart(self) -> None:
        self.warp = 0.0
        self.turn = 0.0          # our course as the sky shows it, radians
        self.travel = 0.0        # screen heights the nearest stars have gone back past us
        self.sky = 0             # which sky we are in; `next` fades in over it after a warp run
        self.next = 0
        self.fade = 0.0
        self._run = 0.0
        self._clock: float | None = None

    @property
    def streak(self) -> float:
        return SKY_STREAK * _smoothstep(5.0, 9.0, self.warp)

    def update(self, warp: float, course: float, clock: float) -> None:
        aim = math.radians(course)
        if self._clock is None or clock < self._clock:          # a new battle in the same view
            self._restart()
            self.turn, self._clock = aim, clock
            return
        cycles = clock - self._clock
        self._clock = clock
        if cycles <= 0:
            return
        self.warp += (abs(warp) - self.warp) * (1 - math.exp(-cycles * SKY_EASE))
        gap = (aim - self.turn + math.pi) % (2 * math.pi) - math.pi
        self.turn += gap * (1 - math.exp(-cycles * SKY_TURN))
        self.travel += SKY_DRIFT * self.warp * self.warp * cycles
        self._run = self._run + cycles if _smoothstep(5.0, 9.0, self.warp) > 0.6 else 0.0
        if self._run >= SKY_JUMP and self.fade <= 0.0:
            self.next, self.fade, self._run = self.sky + 1, 1e-4, -1e9   # one new sky a run
        if self.fade > 0.0:
            self.fade += cycles / SKY_FADE
            if self.fade >= 1.0:
                self.sky, self.fade = self.next, 0.0


class Starfield:
    def __init__(self, seed: int = 1701) -> None:
        self.seed = seed
        self._tiles: list[pygame.Surface] = []
        self._skies: dict[int, list[list[tuple[float, float, tuple[int, int, int]]]]] = {}
        self.motion = SkyMotion()

    def nebula(self, base: tuple[int, int, int]) -> pygame.Surface:
        """The backdrop tile: the field's own colour with faint clouds of gas through it. Built once per
        colour, the first time it is drawn (under half a second), and shared by every starfield after."""
        tile = _NEBULAE.get(base)
        if tile is None:
            rng = random.Random(NEBULA_SEED)
            tile = gfx.Surface((NEBULA_TILE, NEBULA_TILE))
            tile.fill(base)
            for cells, tint in NEBULA_LAYERS:
                cloud = _soft_noise(rng, cells, NEBULA_TILE)
                cloud.fill(tint, special_flags=pygame.BLEND_MULT)   # 255 grey → the full tint, black → nothing
                tile.blit(cloud, (0, 0), special_flags=pygame.BLEND_ADD)
            _NEBULAE[base] = tile = tile.convert() if pygame.display.get_surface() is not None else tile
        return tile

    def prepare(self, base: tuple[int, int, int]) -> None:
        """Build the backdrop and the stars now, not on the first frame drawn (the menu usually has already)."""
        self.nebula(base)
        if not self._tiles:
            self._make()

    def backdrop(self, surf: pygame.Surface, rect: pygame.Rect, cx: float, cy: float, base: tuple[int, int, int]) -> None:
        """Paint `rect` with the backdrop as seen from world point (cx, cy): it replaces a plain fill."""
        tile = self.nebula(base)
        ox = int(-cx * NEBULA_PARALLAX) % NEBULA_TILE
        oy = int(cy * NEBULA_PARALLAX) % NEBULA_TILE
        y = rect.top - NEBULA_TILE + oy
        while y < rect.bottom:
            x = rect.left - NEBULA_TILE + ox
            while x < rect.right:
                surf.blit(tile, (x, y))
                x += NEBULA_TILE
            y += NEBULA_TILE

    def _make(self) -> None:
        rng = random.Random(self.seed)
        for _, count, bright in STAR_LAYERS:
            tile = gfx.Surface((STAR_TILE, STAR_TILE))
            for _ in range(count):
                level = bright * rng.uniform(0.35, 1.0)
                tint = rng.choice(((200, 215, 255), (255, 240, 220), (230, 235, 255)))
                col = tuple(int(c * level * 0.8) for c in tint)
                x, y = rng.randrange(STAR_TILE), rng.randrange(STAR_TILE)
                tile.set_at((x, y), col)
                if level > 0.7:
                    dim = tuple(c // 3 for c in col)
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        tile.set_at(((x + dx) % STAR_TILE, (y + dy) % STAR_TILE), dim)
            tile.set_colorkey((0, 0, 0), pygame.RLEACCEL)   # mostly empty: blits skip the dark runs
            self._tiles.append(tile)

    def draw(self, surf: pygame.Surface, rect: pygame.Rect, cx: float, cy: float) -> None:
        """The stars as seen from world point (cx, cy): each layer offset by its own parallax."""
        if not self._tiles:
            self._make()
        for (parallax, _, _), tile in zip(STAR_LAYERS, self._tiles):
            ox = int(-cx * parallax) % STAR_TILE
            oy = int(cy * parallax) % STAR_TILE
            y = rect.top - STAR_TILE + oy
            while y < rect.bottom:
                x = rect.left - STAR_TILE + ox
                while x < rect.right:
                    surf.blit(tile, (x, y))
                    x += STAR_TILE
                y += STAR_TILE


    def _sky_stars(self, sky: int) -> list[list[tuple[float, float, tuple[int, int, int]]]]:
        """A sky's stars by layer, as (x, y, colour) in a square of one screen height a side that repeats."""
        layers = self._skies.get(sky)
        if layers is None:
            rng = random.Random(self.seed * 7919 + sky)
            layers = []
            for _, count, bright in STAR_LAYERS:
                pts: list[tuple[float, float, tuple[int, int, int]]] = []
                for _ in range(count * 3):            # a tile's stars over (screen height / tile)² ≈ 3 tiles
                    k = bright * rng.uniform(0.35, 1.0) * 0.8
                    r, g, b = rng.choice(((200, 215, 255), (255, 240, 220), (230, 235, 255)))
                    pts.append((rng.random(), rng.random(), (int(r * k), int(g * k), int(b * k))))
                layers.append(pts)
            if len(self._skies) > 4:
                self._skies.clear()
            self._skies[sky] = layers
        return layers

    def sky(self, surf: pygame.Surface, rect: pygame.Rect) -> None:
        """The stars as seen from our ship (`motion`): turned to our course, drifted back past us, streaked at
        high warp, the new sky fading in over the old after a warp run."""
        m = self.motion
        h = float(rect.height)
        cx, cy = rect.centerx, rect.centery
        c, s = math.cos(m.turn), math.sin(m.turn)
        reach = math.hypot(rect.width, rect.height) / 2 / h     # half the diagonal, screen heights
        for sky, weight in ((m.sky, 1.0 - m.fade), (m.next, m.fade)):
            if weight <= 0.01:
                continue
            for depth, pts in zip(SKY_DEPTH, self._sky_stars(sky)):
                back = m.travel * depth
                tail = m.streak * depth * h
                for x0, y0, col in pts:
                    qy0 = (y0 + back) % 1.0
                    colour = col if weight >= 0.99 else (int(col[0] * weight), int(col[1] * weight), int(col[2] * weight))
                    for qx in _copies(x0, reach):
                        for qy in _copies(qy0, reach):
                            sx = cx + (qx * c - qy * s) * h     # q is the sky with our course up
                            sy = cy + (qx * s + qy * c) * h
                            if not rect.collidepoint(sx, sy):
                                continue
                            if tail >= 1.5:
                                ex, ey = sx + s * tail, sy - c * tail    # where it was: ahead of us
                                gfx.draw.line(surf, (colour[0] * 3 // 5, colour[1] * 3 // 5, colour[2] * 3 // 5),
                                              (sx, sy), (ex, ey), 1)
                            surf.set_at((int(sx), int(sy)), colour)


__all__ = ["NEBULA_TILE", "SKY_DRIFT", "SKY_STREAK", "STAR_LAYERS", "STAR_TILE", "SkyMotion", "Starfield"]
