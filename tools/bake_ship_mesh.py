"""Bake the 3D starships for the Godot screen: `python tools/bake_ship_mesh.py`.

The heavy cruiser (the warp scenes' and the title screen's Enterprise) from the menu's showpiece sprite's design
(tools/render_ship.py), into ships/model; and the Klingon battle cruiser the title screen's fight meets, from its
sprite's design (tools/render_klingon.py), into ships/model-klingon. Each part's height field becomes the top
of a closed solid, and a bottom is shaped beneath it (the saucer a shallow lens, the hull, neck and nacelles
round, the pylons (or the Klingon's wings) thin blades). The paint is the design's own, seen from above and wrapped down the sides:
plating, panel lines and windows in `albedo.png`, the ship's own light in `light.png`, and the warp drive's (the
nacelle grilles and bussard caps, which brighten at warp) in `warp.png`.

The mesh goes in `mesh.bin.gz`, read by godot/world/starship_model.gd: little-endian int32 vertex count and index
count, then float32 positions (xyz), normals (xyz) and uvs (uv) per vertex, then int32 triangle indices, gzipped.
Godot units: x to starboard, y up, forward −Z; SCALE Godot units per hull unit. Needs numpy, as render_ship does.
"""

from __future__ import annotations

import gzip
import sys
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_klingon  # noqa: E402
import render_ship  # noqa: E402
from render_ship import Design, _blur  # noqa: E402

SHIPS = Path(__file__).resolve().parent.parent / "src" / "begin" / "assets" / "ships"
STEP = 0.25            # hull units between the mesh's grid points
TEX_PX = 12            # texels per hull unit
SCALE = 0.15           # Godot units per hull unit: both ships at one scale, so the Klingon is the smaller
EDGE = 0.6             # hull units over which a part's solid closes to its edge

Profile = tuple[float, float, float, float] | None



class Hull(NamedTuple):
    """One ship to bake: her design, where it goes, and how her parts stand in the round."""
    out: Path
    design: Callable[[float], Design]
    bounds: tuple[float, float, float, float]   # the design's canvas: X0, X1, Y0, Y1 (hull units)
    centre: tuple[float, float, float]          # hull units (x, y, height) at the model's origin
    # each part's shape below its top: (middle height, how far the bottom sits below the middle as a share of the
    # top's height above it, where the middle sits in the model, how much taller the part stands than its height
    # field). The sprites' heights only shade a view from above; in the round the parts are set at heights that
    # read as the ship. None: a blade of fixed thickness (the pylons, the wings) sweeping between two points.
    profile: dict[int, Profile]
    blade_from: tuple[float, float]             # where a blade leaves the hull (|x|, height) ...
    blade_to: tuple[float, float]               # ... and where it ends
    blade: float                                # half a blade's thickness, hull units
    deep: dict[int, float]                      # parts whose underside goes at most this far below the middle
    plating: tuple[float, float, float]         # the paint off the ship, so a texel at the edge never bleeds black


# the heavy cruiser: the nacelles high on their pylons, the saucer above the engineering hull on its neck, the
# saucer a lens flatter beneath (the bridge dome has no twin below)
ENTERPRISE = Hull(
    out=SHIPS / "model", design=render_ship.design,
    bounds=(render_ship.X0, render_ship.X1, render_ship.Y0, render_ship.Y1), centre=(0.0, -0.75, 7.0),
    profile={
        1: (7.4, 0.5, 10.5, 1.0),     # saucer
        2: (5.0, 1.0, 6.2, 1.9),      # neck: up from the hull's back into the saucer's belly
        3: (4.0, 1.0, 1.0, 1.0),      # engineering hull
        4: None,                      # pylons
        5: (7.0, 1.0, 9.6, 1.0),      # nacelles
    },
    blade_from=(4.5, 2.6), blade_to=(16.0, 9.6), blade=0.35, deep={1: 3.0}, plating=(0.72, 0.75, 0.78))

# the battle cruiser: the command pod out on its boom, a little above the engine hull, and the wings swept down
# from the hull to the nacelles at their tips
KLINGON = Hull(
    out=SHIPS / "model-klingon", design=render_klingon.design,
    bounds=(render_klingon.X0, render_klingon.X1, render_klingon.Y0, render_klingon.Y1), centre=(0.0, 5.0, 5.0),
    profile={
        1: (6.4, 0.7, 6.4, 1.2),      # command pod
        2: (6.0, 1.0, 5.9, 1.5),      # boom
        3: (4.6, 0.9, 4.4, 1.15),     # engine hull
        4: None,                      # wings
        5: (4.2, 1.0, 1.2, 0.85),     # nacelles
    },
    blade_from=(5.0, 4.6), blade_to=(26.0, 1.6), blade=0.45, deep={}, plating=(0.42, 0.5, 0.45))
HULLS = (ENTERPRISE, KLINGON)


def _solid(hull: Hull, x: np.ndarray, y: np.ndarray, mask: np.ndarray, h: np.ndarray, pid: int) -> tuple[np.ndarray, ...]:
    """Top and bottom heights of one part over the grid: equal (closed) outside its mask and at its edge."""
    inside = _blur(mask.astype(float), max(1, int(EDGE / STEP)))
    f = np.clip(inside * 2.0 - 1.0, 0.0, 1.0) ** 0.5 * mask
    prof = hull.profile[pid]
    if prof is None:
        (x0, h0), (x1, h1) = hull.blade_from, hull.blade_to
        t = np.clip((np.abs(x) - x0) / (x1 - x0), 0.0, 1.0)
        mid = h0 + (h1 - h0) * t
        return mid + hull.blade * f, mid - hull.blade * f
    m, k, at, tall = prof
    up = np.clip(np.where(mask, h, m) - m, 0.0, None) * f
    down = np.minimum(up, hull.deep[pid]) if pid in hull.deep else up
    return at + up * tall, at - k * down * tall


def _surface(x: np.ndarray, y: np.ndarray, z: np.ndarray, keep: np.ndarray, flip: bool,
             base: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The grid's kept points as vertices (hull units) and the cells with all four corners kept as triangles."""
    ids = -np.ones(keep.shape, np.int64)
    ids[keep] = np.arange(int(keep.sum())) + base
    pos = np.stack([x[keep], y[keep], z[keep]], axis=-1)
    a, b = ids[:-1, :-1], ids[:-1, 1:]
    c, d = ids[1:, :-1], ids[1:, 1:]
    cell = (a >= 0) & (b >= 0) & (c >= 0) & (d >= 0)
    a, b, c, d = a[cell], b[cell], c[cell], d[cell]
    # rows run toward −y (aft), columns toward +x: seen from above, a→b→c turns clockwise
    t1, t2 = np.stack([a, c, b], -1), np.stack([b, c, d], -1)
    if flip:
        t1, t2 = t1[:, ::-1], t2[:, ::-1]
    return pos, np.concatenate([t1, t2]), keep


def bake(hull: Hull) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    d = hull.design(STEP)
    x, y = d.x, d.y
    positions: list[np.ndarray] = []
    tris: list[np.ndarray] = []
    n = 0
    for pid, (mask, h) in sorted(d.shapes.items()):
        ring = _blur(mask.astype(float), 1) > 0.0          # the part and the closing ring round it
        top, bottom = _solid(hull, x, y, mask, h, pid)
        for z, flip in ((top, False), (bottom, True)):
            pos, tri, _ = _surface(x, y, z, ring, flip, n)
            positions.append(pos)
            tris.append(tri)
            n += len(pos)
    pos = np.concatenate(positions)
    idx = np.concatenate(tris)
    # smooth normals, from the faces round each vertex (hull units: x, y forward, z up)
    v0, v1, v2 = pos[idx[:, 0]], pos[idx[:, 1]], pos[idx[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    nrm = np.zeros_like(pos)
    for k in range(3):
        np.add.at(nrm, idx[:, k], fn)
    nrm /= np.maximum(1e-9, np.linalg.norm(nrm, axis=1, keepdims=True))
    x0, x1, y0, y1 = hull.bounds
    uv = np.stack([(pos[:, 0] - x0) / (x1 - x0), (y1 - pos[:, 1]) / (y1 - y0)], axis=-1)
    # to Godot: x starboard, y up, z aft (forward is −Z)
    cx, cy, cz = hull.centre
    gpos = np.stack([(pos[:, 0] - cx), (pos[:, 2] - cz), -(pos[:, 1] - cy)], axis=-1) * SCALE
    gnrm = np.stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]], axis=-1)
    # a turn of the axes keeps the winding: Godot draws counter-clockwise front faces, so turn every triangle
    return gpos.astype("<f4"), gnrm.astype("<f4"), uv.astype("<f4"), idx[:, ::-1].astype("<i4")


def paint(hull: Hull) -> dict[str, np.ndarray]:
    d = hull.design(1.0 / TEX_PX)
    ship = d.part > 0
    albedo = np.clip(d.base, 0, 1)
    albedo[~ship] = hull.plating
    em = np.clip(d.em, 0, 1)
    warp = np.where(d.warp[..., None], em, 0.0)
    light = np.where(d.warp[..., None], 0.0, em)
    return {"albedo": albedo, "light": light, "warp": warp}


def _save(rgb: np.ndarray, path: Path) -> None:
    out = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    surf = pygame.image.frombuffer(np.ascontiguousarray(out).tobytes(), (out.shape[1], out.shape[0]), "RGB")
    pygame.image.save(surf, str(path))


def main() -> None:
    for hull in HULLS:
        hull.out.mkdir(parents=True, exist_ok=True)
        pos, nrm, uv, idx = bake(hull)
        blob = (np.array([len(pos), idx.size], "<i4").tobytes() + pos.tobytes() + nrm.tobytes() + uv.tobytes()
                + idx.tobytes())
        (hull.out / "mesh.bin.gz").write_bytes(gzip.compress(blob, 9, mtime=0))
        print(hull.out.name, "mesh:", len(pos), "vertices,", len(idx), "triangles")
        for name, rgb in paint(hull).items():
            _save(rgb, hull.out / f"{name}.png")
            print("wrote", name, rgb.shape[1], "x", rgb.shape[0])


if __name__ == "__main__":
    main()
