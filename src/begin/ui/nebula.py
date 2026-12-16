"""Nebulae on the tactical map: one quiet shape of glowing gas under everything else [E] (sim/terrain.py).

Each cloud's art is painted once per battle, in world space at `UNITS` world units to a texel: the cloud's own
density (so the picture and the rules agree on where the gas is), made ragged at the edge by a little noise, laid
over the baked gas of its kind (assets/nebula, from tools/render_nebula.py: drifting colour, faint filaments and
lanes of dust). It is added to the frame (it glows; it never hides the
stars or a ship), above the backdrop and the grid and below every trail, round, ring and hull.

Drawing it costs one blit a frame. The visible part of the cloud is scaled to the screen with a margin all
round and kept: it is rebuilt only when the zoom settles at a new value or the view pans past the margin (a ship
followed across the map at impulse takes many seconds to use it up). While the zoom moves, the last picture is
stretched instead, so zooming stays smooth. The art itself is painted before the battle's first frame.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import pygame

from ..sim.terrain import Cloud, Terrain
from . import gfx, theme
from .camera import Camera

UNITS = 125.0             # world units per texel of a cloud's art and its gas (a tile spans 128,000 units)
SHAPE_UNITS = 1000.0      # world units per sample of the cloud's shape (scaled up smoothly to UNITS)
MARGIN = 0.3              # × the map's size: the part of the cloud scaled beyond each edge of the view
SETTLE_FRAMES = 4         # while the zoom moves the last picture is stretched; it is rescaled once the zoom holds
HIDE_DEPTH = 0.5          # × a fringe: the depth where the gas hides a ship (its density there is HIDDEN_AT)
TEXTURE_DIR = Path(__file__).resolve().parent.parent / "assets" / "nebula"   # baked by tools/render_nebula.py
# the gas is added to the dark map: its texture is scaled by GLOW, so ships and words still stand out on it
GLOW = (212, 212, 212)
PLAIN_GLOW = (50, 32, 64)
BRIGHT_ZOOM = 0.01         # zoomed out to here or further, the gas glows at full strength
DIM_ZOOM = 0.05            # zoomed in to here or closer, it glows at CLOSE_LIGHT of that
CLOSE_LIGHT = 0.5
# close in, faint puffs of brighter gas hang in two layers that drift past at different rates as the view moves:
# depth. They are big and soft (gas, not stars)
MOTE_CELL = 2600.0         # world units: each cell of the sky holds a puff or two (fixed, so they stay put)
MOTE_TURNS = 6             # the puffs are stretched along one of this many directions
MOTE_ZOOM = (0.04, 0.08)   # the motes fade in across these zooms (map ranges of about 9,000 to 4,500)
MOTE_DEPTHS = (0.8, 1.25)  # far motes drift slower than the map, near ones faster: × the map's own motion
MOTE_MIN_GAS = 0.15        # motes only where there is this much gas
MOTE_TINT = {"dust": (150, 112, 176), "ion": (104, 156, 196)}
MOTE_LEVELS = 4            # brightnesses a mote is drawn at (sprites made once each)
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
    gas = _texture(cloud.kind)
    art = pygame.Surface(size)
    if gas is None:                               # no baked texture: a plain glow
        art.fill(PLAIN_GLOW)
    else:
        art.blit(_tiled(gas, size, rng), (0, 0))      # each cloud shows its own part of the gas
    art.fill(GLOW, special_flags=pygame.BLEND_RGB_MULT)
    art.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_MULT)   # the cloud's own shape: gas only where it is
    return art, x0, y1


def _tiled(tile: pygame.Surface, size: tuple[int, int], rng: random.Random) -> pygame.Surface:
    """`tile` repeated over a surface of `size`, from a random point of it."""
    out = pygame.Surface(size)
    tw, th = tile.get_size()
    ox, oy = rng.randrange(tw), rng.randrange(th)
    for ty in range(-oy, size[1], th):
        for tx in range(-ox, size[0], tw):
            out.blit(tile, (tx, ty))
    return out


_TEXTURES: dict[str, pygame.Surface | None] = {}


def _texture(kind: str) -> pygame.Surface | None:
    """The baked gas of a kind of cloud (tools/render_nebula.py): a seamless tile, or None if it is missing."""
    if kind not in _TEXTURES:
        try:
            _TEXTURES[kind] = pygame.image.load(str(TEXTURE_DIR / f"{kind}.png"))
        except (FileNotFoundError, pygame.error, OSError):
            _TEXTURES[kind] = None
    return _TEXTURES[kind]


class NebulaLayer:
    """The clouds of one battle, drawn on the tactical map."""

    def __init__(self) -> None:
        self._for: Terrain | None = None
        self._art: list[tuple[Cloud, tuple[pygame.Surface, float, float]]] = []
        # cloud index -> the last scaled picture: (zoom, its top-left in world units, the world rect it serves
        # (left, top, right, bottom; unbounded on a side where it reaches the cloud's edge), the picture)
        self._view: dict[int, tuple[float, tuple[float, float], tuple[float, float, float, float], pygame.Surface]] = {}
        self.builds = 0           # how often a picture was rescaled (the tests and the frame counters read it)
        self._zoom = 0.0          # the zoom of the last frame drawn, and for how many frames it has held
        self._cells: dict[tuple[int, int, int], list[tuple[float, float, int, float]]] = {}   # motes by cell
        self._sprites: dict[tuple[str, int, int, int, int], pygame.Surface] = {}
        self._still = 0

    def _ready(self, terrain: Terrain) -> None:
        if self._for is not terrain:
            self._for = terrain
            self._art = [(c, paint(c, i)) for i, c in enumerate(terrain.clouds)]
            self._view = {}
            self._cells = {}

    def prepare(self, terrain: Terrain) -> None:
        """Paint the clouds now (a fraction of a second), so the battle's first frame does not wait on it."""
        if terrain:
            self._ready(terrain)

    def draw(self, surf: pygame.Surface, cam: Camera, terrain: Terrain) -> None:
        """Add every cloud in view to the map."""
        if not terrain:
            return
        self._ready(terrain)
        self._still = self._still + 1 if cam.zoom == self._zoom else 0
        self._zoom = cam.zoom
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
            covered = got is not None and _inside(view, got[2])
            if got is not None and got[0] != cam.zoom and covered and self._still < SETTLE_FRAMES:
                self._stretch(surf, cam, got)       # mid-zoom: the last picture stretched; rescaled once it settles
                continue
            if got is None or got[0] != cam.zoom or not covered:
                got = self._view[i] = self._rescale(cloud, art, cam.zoom, view)
            _, (left, top), _, pic = got
            sx, sy = cam.to_screen(left, top)
            surf.blit(pic, (round(sx), round(sy)), special_flags=pygame.BLEND_RGB_ADD)
        self._motes(surf, cam, terrain)

    def _motes(self, surf: pygame.Surface, cam: Camera, terrain: Terrain) -> None:
        """Close in: motes of gas in two layers at different depths, brighter where the gas is thicker."""
        lo, hi = MOTE_ZOOM
        fade = max(0.0, min(1.0, (cam.zoom - lo) / (hi - lo)))
        if fade <= 0.0:
            return
        fade = fade * fade * (3.0 - 2.0 * fade)
        r = cam.rect
        kind = terrain.clouds[0].kind if terrain.clouds else "dust"
        for layer, depth in enumerate(MOTE_DEPTHS):
            k = cam.zoom * depth                     # screen pixels per world unit, for this layer
            i0, i1 = math.floor((cam.cx - r.width / 2 / k) / MOTE_CELL), math.floor((cam.cx + r.width / 2 / k) / MOTE_CELL)
            j0, j1 = math.floor((cam.cy - r.height / 2 / k) / MOTE_CELL), math.floor((cam.cy + r.height / 2 / k) / MOTE_CELL)
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    for x, y, size, gas in self._cell(layer, i, j, terrain):
                        level = min(MOTE_LEVELS - 1, int(gas * fade * MOTE_LEVELS))
                        if gas * fade < 0.12:
                            continue
                        img = self._sprite(kind, layer, size, level, (i * 7 + j * 3 + layer) % MOTE_TURNS)
                        sx = r.centerx + (x - cam.cx) * k
                        sy = r.centery - (y - cam.cy) * k
                        surf.blit(img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2),
                                  special_flags=pygame.BLEND_RGB_ADD)

    def _cell(self, layer: int, i: int, j: int, terrain: Terrain) -> list[tuple[float, float, int, float]]:
        """The motes of one cell of one layer: (x, y, size 0-2, gas there), the same every time."""
        key = (layer, i, j)
        got = self._cells.get(key)
        if got is None:
            if len(self._cells) > 20000:
                self._cells.clear()
            rng = random.Random(i * 73856093 ^ j * 19349663 ^ layer * 83492791)
            got = []
            for _ in range(rng.choice((0, 1, 1, 2))):
                x, y = (i + rng.random()) * MOTE_CELL, (j + rng.random()) * MOTE_CELL
                gas = terrain.gas(x, y)
                if gas >= MOTE_MIN_GAS:
                    got.append((x, y, rng.choice((0, 0, 1, 1, 2)) if layer else rng.choice((0, 0, 0, 1)), gas))
            self._cells[key] = got
        return got

    def _sprite(self, kind: str, layer: int, size: int, level: int, turn: int) -> pygame.Surface:
        """A puff of gas: a soft glow stretched along one of MOTE_TURNS directions, fainter on the far layer."""
        key = (kind, layer, size, level, turn)
        img = self._sprites.get(key)
        if img is None:
            rad = (44, 64, 90)[size] + 16 * layer
            tint = MOTE_TINT.get(kind, MOTE_TINT["dust"])
            strength = (0.10 if layer == 0 else 0.16) * (level + 1) / MOTE_LEVELS
            ball = pygame.Surface((2 * rad + 2, 2 * rad + 2))
            c = rad + 1
            for n in range(rad, 0, -1):            # outer rings faint, the centre brightest
                f = strength * (1.0 - (n - 1) / rad) ** 2
                gfx.draw.circle(ball, tuple(int(v * f) for v in tint), (c, c), n)
            long = pygame.transform.smoothscale(ball, (ball.get_width() * 2, ball.get_height()))
            img = gfx.hires(pygame.transform.rotate(long, turn * 180.0 / MOTE_TURNS))
            self._sprites[key] = img
        return img

    def _stretch(self, surf: pygame.Surface, cam: Camera,
                 got: tuple[float, tuple[float, float], tuple[float, float, float, float], pygame.Surface]) -> None:
        """The last picture, stretched to the zoom the view has now: only the part under the view, and at the
        nearest pixel (cheap, and soft gas shows no difference while the view moves)."""
        zoom0, (left, top), _, pic = got
        f = cam.zoom / zoom0
        sx, sy = cam.to_screen(left, top)
        pw, ph = pic.get_size()
        vis = pygame.Rect(round(sx), round(sy), max(1, round(pw * f)), max(1, round(ph * f))).clip(cam.rect)
        if vis.width <= 0 or vis.height <= 0:
            return
        ps = getattr(pic, "density", 1.0)        # physical pixels per logical pixel, picture and screen
        ss = getattr(surf, "density", 1.0)
        x0, y0 = (vis.left - sx) / f, (vis.top - sy) / f          # the view's corners in the picture (logical)
        x1, y1 = (vis.right - sx) / f, (vis.bottom - sy) / f
        full = pygame.Surface.get_rect(pic)
        src = pygame.Rect(int(x0 * ps), int(y0 * ps), math.ceil((x1 - x0) * ps), math.ceil((y1 - y0) * ps)).clip(full)
        if src.width <= 0 or src.height <= 0:
            return
        dx, dy = sx + src.x / ps * f, sy + src.y / ps * f             # where that part lands (logical)
        size = (max(1, round(src.width / ps * f * ss)), max(1, round(src.height / ps * f * ss)))
        part = pygame.transform.scale(pygame.Surface.subsurface(pic, src), size)
        pygame.Surface.blit(surf, part, (round(dx * ss), round(dy * ss)), None, pygame.BLEND_RGB_ADD)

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
        pic = _scaled(crop, size)
        lit = round(255 * close_light(zoom))
        if lit < 255:                   # close in the gas fills the view: dimmer, so ships and words hold on it
            pic.fill((lit, lit, lit), special_flags=pygame.BLEND_RGB_MULT)
        return zoom, (left, top), serves, pic


def close_light(zoom: float) -> float:
    """How bright the gas is drawn at `zoom`: full from afar, easing to CLOSE_LIGHT close in."""
    if zoom <= BRIGHT_ZOOM:
        return 1.0
    t = min(1.0, math.log(zoom / BRIGHT_ZOOM) / math.log(DIM_ZOOM / BRIGHT_ZOOM))
    return 1.0 - (1.0 - CLOSE_LIGHT) * t * t * (3.0 - 2.0 * t)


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
