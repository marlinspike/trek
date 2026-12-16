"""Nebulae on the tactical map: one quiet shape of glowing gas under everything else [E] (sim/terrain.py).

Each cloud's art is painted once per battle, in world space at `UNITS` world units to a texel: the cloud's own
density (so the picture and the rules agree on where the gas is), made ragged at the edge by a little noise, with
the softly tiled texture of brighter wisps through it. It is added to the frame (it glows; it never hides the
stars or a ship), above the backdrop and the grid and below every trail, round, ring and hull.

Drawing it costs one blit a frame. The visible part of the cloud is scaled to the screen with a margin all
round and kept: it is rebuilt only when the zoom changes or the view pans past the margin (a ship followed
across the map at impulse takes many seconds to use it up).
"""

from __future__ import annotations

import math
import random

import pygame

from ..sim.terrain import Cloud, Terrain
from . import gfx, theme
from .camera import Camera
from .starfield import _soft_noise

UNITS = 250.0             # world units per texel of a cloud's art
SHAPE_UNITS = 1000.0      # world units per sample of the cloud's shape (scaled up smoothly to UNITS)
MARGIN = 0.3              # × the map's size: the part of the cloud scaled beyond each edge of the view
DETAIL_TILE = 256         # texels: the wisps' texture repeats at this size
HIDE_DEPTH = 0.5          # × a fringe: the depth where the gas hides a ship (its density there is HIDDEN_AT)
# the gas's glow at full density, added to the dark backdrop: low, so ships and words stand out against it
TINTS = {"dust": ((50, 32, 64), (46, 30, 34)), "ion": ((24, 38, 70), (22, 38, 58))}   # (body, wisps)
NAME_COLOUR = (150, 128, 168)


def _edge_noise(rng: random.Random, w: int, h: int, cell: int) -> list[list[float]]:
    """Smooth random values, 0..1, on a w × h grid: corners every `cell` samples, eased between."""
    gw, gh = w // cell + 2, h // cell + 2
    grid = [[rng.random() for _ in range(gw)] for _ in range(gh)]
    out = []
    for y in range(h):
        fy = y / cell
        y0 = int(fy)
        ty = (1 - math.cos((fy - y0) * math.pi)) / 2
        r0, r1 = grid[y0], grid[y0 + 1]
        row = []
        for x in range(w):
            fx = x / cell
            x0 = int(fx)
            tx = (1 - math.cos((fx - x0) * math.pi)) / 2
            a = r0[x0] + (r0[x0 + 1] - r0[x0]) * tx
            b = r1[x0] + (r1[x0 + 1] - r1[x0]) * tx
            row.append(a + (b - a) * ty)
        out.append(row)
    return out


def paint(cloud: Cloud, seed: int = 0) -> tuple[pygame.Surface, float, float]:
    """A cloud's art: an RGB surface, black where there is no gas, `UNITS` world units to a texel, and the world
    point its top-left corner sits on. It reaches a fringe's depth beyond the cloud's bounds, for the wisps."""
    bx0, by0, bx1, by1 = cloud.bounds
    pad = cloud.fringe
    x0, y0, x1, y1 = bx0 - pad, by0 - pad, bx1 + pad, by1 + pad
    w, h = max(2, int((x1 - x0) / SHAPE_UNITS) + 2), max(2, int((y1 - y0) / SHAPE_UNITS) + 2)
    rng = random.Random(f"{cloud.name}:{seed}")
    coarse = _edge_noise(rng, w, h, 6)
    fine = _edge_noise(rng, w, h, 2)
    shape = pygame.Surface((w, h))
    reach = cloud.fringe * 1.2
    for j in range(h):
        wy = y1 - j * SHAPE_UNITS
        for i in range(w):
            wx = x0 + i * SHAPE_UNITS
            # the edge wanders in and out by up to a fringe's depth, so the outline is ragged, not drawn by compass;
            # it never wanders in past where a ship starts to hide, so gas that hides her is always drawn as gas
            depth = cloud.depth(wx, wy, exact=True)
            wander = (coarse[j][i] - 0.5) * reach + (fine[j][i] - 0.5) * reach * 0.4
            if wander < 0:
                wander *= max(0.0, 1.0 - max(0.0, depth) / (cloud.fringe * HIDE_DEPTH))
            depth += wander
            t = max(0.0, min(1.0, depth / cloud.fringe))
            v = int(255 * t * t * (3 - 2 * t))
            shape.set_at((i, j), (v, v, v))
    size = (max(1, int((x1 - x0) / UNITS)), max(1, int((y1 - y0) / UNITS)))
    big = pygame.transform.smoothscale(shape, size)
    blur = getattr(pygame.transform, "gaussian_blur", None)
    if blur is not None:
        big = blur(big, 3)
    body_tint, wisp_tint = TINTS.get(cloud.kind, TINTS["dust"])
    detail = _detail(rng)
    art = pygame.Surface(size)
    art.fill(body_tint)
    art.blit(big, (0, 0), special_flags=pygame.BLEND_MULT)
    texture = pygame.Surface(size)
    for ty in range(0, size[1], DETAIL_TILE):
        for tx in range(0, size[0], DETAIL_TILE):
            texture.blit(detail, (tx, ty))
    wisps = texture.copy()
    texture.fill((70, 70, 70), special_flags=pygame.BLEND_RGB_ADD)   # the body: never fully dark inside
    art.blit(texture, (0, 0), special_flags=pygame.BLEND_MULT)
    wisps.blit(big, (0, 0), special_flags=pygame.BLEND_MULT)            # brighter wisps, only where there is gas
    wisps.fill(wisp_tint, special_flags=pygame.BLEND_MULT)
    art.blit(wisps, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    return art, x0, y1


def _detail(rng: random.Random) -> pygame.Surface:
    """A tiling grey texture of soft clumps and finer wisps."""
    a = _soft_noise(rng, 5, DETAIL_TILE)
    b = _soft_noise(rng, 13, DETAIL_TILE)
    b.fill((140, 140, 140), special_flags=pygame.BLEND_MULT)
    a.blit(b, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    return a


class NebulaLayer:
    """The clouds of one battle, drawn on the tactical map."""

    def __init__(self) -> None:
        self._for: Terrain | None = None
        self._art: list[tuple[Cloud, tuple[pygame.Surface, float, float]]] = []
        # cloud index -> the last scaled picture: (zoom, its top-left in world units, the world rect it serves
        # (left, top, right, bottom; unbounded on a side where it reaches the cloud's edge), the picture)
        self._view: dict[int, tuple[float, tuple[float, float], tuple[float, float, float, float], pygame.Surface]] = {}
        self.builds = 0           # how often a picture was rescaled (the tests and the frame counters read it)

    def _ready(self, terrain: Terrain) -> None:
        if self._for is not terrain:
            self._for = terrain
            self._art = [(c, paint(c, i)) for i, c in enumerate(terrain.clouds)]
            self._view = {}

    def draw(self, surf: pygame.Surface, cam: Camera, terrain: Terrain) -> None:
        """Add every cloud in view to the map."""
        if not terrain:
            return
        self._ready(terrain)
        r = cam.rect
        vx0, vy1 = cam.to_world(r.left, r.top)
        vx1, vy0 = cam.to_world(r.right, r.bottom)
        view = (vx0, vy1, vx1, vy0)
        for i, (cloud, art) in enumerate(self._art):
            pic0, ax0, ay1 = art
            ax1, ay0 = ax0 + pic0.get_width() * UNITS, ay1 - pic0.get_height() * UNITS
            if ax1 < vx0 or ax0 > vx1 or ay1 < vy0 or ay0 > vy1:
                continue
            got = self._view.get(i)
            if got is None or got[0] != cam.zoom or not _inside(view, got[2]):
                got = self._view[i] = self._rescale(cloud, art, cam.zoom, view)
            _, (left, top), _, pic = got
            sx, sy = cam.to_screen(left, top)
            surf.blit(pic, (round(sx), round(sy)), special_flags=pygame.BLEND_RGB_ADD)

    def _rescale(self, cloud: Cloud, painted: tuple[pygame.Surface, float, float], zoom: float,
                 view: tuple[float, float, float, float]
                 ) -> tuple[float, tuple[float, float], tuple[float, float, float, float], pygame.Surface]:
        """The part of the cloud's art under the view and a margin round it, scaled to this zoom."""
        self.builds += 1
        art, bx0, by1 = painted
        aw, ah = art.get_size()
        vx0, vy1, vx1, vy0 = view
        mx, my = (vx1 - vx0) * MARGIN, (vy1 - vy0) * MARGIN
        i0 = max(0, math.floor((vx0 - mx - bx0) / UNITS))       # the art's top-left is the cloud's (left, top)
        i1 = min(aw, math.ceil((vx1 + mx - bx0) / UNITS))
        j0 = max(0, math.floor((by1 - (vy1 + my)) / UNITS))
        j1 = min(ah, math.ceil((by1 - (vy0 - my)) / UNITS))
        left, top = bx0 + i0 * UNITS, by1 - j0 * UNITS
        right, bottom = bx0 + i1 * UNITS, by1 - j1 * UNITS
        serves = (left if i0 > 0 else -math.inf, top if j0 > 0 else math.inf,
                  right if i1 < aw else math.inf, bottom if j1 < ah else -math.inf)
        size = (max(1, round((right - left) * zoom)), max(1, round((top - bottom) * zoom)))
        if i1 <= i0 or j1 <= j0:
            return zoom, (left, top), serves, gfx.Surface((1, 1))
        crop = art.subsurface((i0, j0, i1 - i0, j1 - j0))
        return zoom, (left, top), serves, _scaled(crop, size)


def _scaled(img: pygame.Surface, size: tuple[int, int]) -> pygame.Surface:
    """`img` stretched smoothly to `size` logical pixels, straight to the screen's density (one resampling)."""
    s = gfx.SCALE
    if s <= 1.0:
        return pygame.transform.smoothscale(img, size)
    phys = pygame.transform.smoothscale(img, (max(1, math.ceil(size[0] * s)), max(1, math.ceil(size[1] * s))))
    return gfx.adopt(phys, s)


def _inside(view: tuple[float, float, float, float], have: tuple[float, float, float, float]) -> bool:
    vx0, vy1, vx1, vy0 = view
    left, top, right, bottom = have
    return vx0 >= left and vx1 <= right and vy1 <= top and vy0 >= bottom


def name_position(cloud: Cloud) -> tuple[float, float]:
    """Where a cloud's name sits: just inside its top edge, above its middle (world units)."""
    x0, _, x1, y1 = cloud.bounds
    cx = (x0 + x1) / 2
    y = y1
    while y > cloud.bounds[1] and cloud.density(cx, y) < 0.3:
        y -= 500.0
    return cx, y + 1500.0


def draw_names(surf: pygame.Surface, cam: Camera, terrain: Terrain) -> list[pygame.Rect]:
    """Each cloud's name, once, at its top edge: like a note on a chart. Returns where they were written, for
    the ships' names to keep off."""
    out = []
    for c in terrain.clouds:
        x, y = name_position(c)
        if not cam.visible(x, y, 0):
            continue
        sx, sy = cam.to_screen(x, y)
        w = theme.text_width(c.name, 13, "display", "semibold")
        theme.text(surf, c.name, (sx - w / 2, sy - 8), NAME_COLOUR, 13, "display", "semibold")
        out.append(pygame.Rect(int(sx - w / 2) - 4, int(sy - 10), w + 8, 22))
    return out


__all__ = ["NebulaLayer", "UNITS", "draw_names", "name_position", "paint"]
