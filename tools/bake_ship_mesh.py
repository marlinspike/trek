"""Bake the heavy cruiser's 3D model for the Godot warp scenes: `python tools/bake_ship_mesh.py`.

The same design as the menu's showpiece sprite (tools/render_ship.py): each part's height field becomes the top
of a closed solid, and a bottom is shaped beneath it (the saucer a shallow lens, the hull, neck and nacelles
round, the pylons thin blades). The paint is the design's own, seen from above and wrapped down the sides:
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

import numpy as np
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_ship import X0, X1, Y0, Y1, _blur, design  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "src" / "begin" / "assets" / "ships" / "model"
STEP = 0.25            # hull units between the mesh's grid points
TEX_PX = 12            # texels per hull unit
SCALE = 0.15           # Godot units per hull unit
CENTRE = (0.0, -0.75, 7.0)   # hull units (x, y, height) at the model's origin: mid-length, about mid-height
EDGE = 0.6             # hull units over which a part's solid closes to its edge

# each part's shape below its top: (middle height, how far the bottom sits below the middle as a share of the
# top's height above it, where the middle sits in the model, how much taller the part stands than its height
# field). The sprite's heights only shade a view from above; in the round the parts are set at the heights of a
# Federation starship: the nacelles high on their pylons, the saucer above the engineering hull on its neck.
# None: the pylons, blades of fixed thickness sweeping up from the hull to the nacelles.
PROFILE: dict[int, tuple[float, float, float, float] | None] = {
    1: (7.4, 0.5, 10.5, 1.0),     # saucer: a lens, flatter beneath
    2: (5.0, 1.0, 6.2, 1.9),      # neck: up from the hull's back into the saucer's belly
    3: (4.0, 1.0, 1.0, 1.0),      # engineering hull
    4: None,                      # pylons
    5: (7.0, 1.0, 9.6, 1.0),      # nacelles
}
PYLON_FROM = (4.5, 2.6)  # where the pylons leave the hull (|x|, height) ...
PYLON_TO = (16.0, 9.6)   # ... and meet the nacelles
BLADE = 0.35             # half the pylons' thickness, hull units
SAUCER_DEEP = 3.0       # the most the saucer's lens goes below its rim (the bridge dome has no twin beneath)


def _solid(x: np.ndarray, y: np.ndarray, mask: np.ndarray, h: np.ndarray, pid: int) -> tuple[np.ndarray, ...]:
    """Top and bottom heights of one part over the grid: equal (closed) outside its mask and at its edge."""
    inside = _blur(mask.astype(float), max(1, int(EDGE / STEP)))
    f = np.clip(inside * 2.0 - 1.0, 0.0, 1.0) ** 0.5 * mask
    prof = PROFILE[pid]
    if prof is None:
        t = np.clip((np.abs(x) - PYLON_FROM[0]) / (PYLON_TO[0] - PYLON_FROM[0]), 0.0, 1.0)
        mid = PYLON_FROM[1] + (PYLON_TO[1] - PYLON_FROM[1]) * t
        return mid + BLADE * f, mid - BLADE * f
    m, k, at, tall = prof
    up = np.clip(np.where(mask, h, m) - m, 0.0, None) * f
    down = np.minimum(up, SAUCER_DEEP) if pid == 1 else up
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


def bake() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    d = design(STEP)
    x, y = d.x, d.y
    positions: list[np.ndarray] = []
    tris: list[np.ndarray] = []
    n = 0
    for pid, (mask, h) in sorted(d.shapes.items()):
        ring = _blur(mask.astype(float), 1) > 0.0          # the part and the closing ring round it
        top, bottom = _solid(x, y, mask, h, pid)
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
    uv = np.stack([(pos[:, 0] - X0) / (X1 - X0), (Y1 - pos[:, 1]) / (Y1 - Y0)], axis=-1)
    # to Godot: x starboard, y up, z aft (forward is −Z)
    cx, cy, cz = CENTRE
    gpos = np.stack([(pos[:, 0] - cx), (pos[:, 2] - cz), -(pos[:, 1] - cy)], axis=-1) * SCALE
    gnrm = np.stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]], axis=-1)
    # a turn of the axes keeps the winding: Godot draws counter-clockwise front faces, so turn every triangle
    return gpos.astype("<f4"), gnrm.astype("<f4"), uv.astype("<f4"), idx[:, ::-1].astype("<i4")


def paint() -> dict[str, np.ndarray]:
    d = design(1.0 / TEX_PX)
    ship = d.part > 0
    albedo = np.clip(d.base, 0, 1)
    # off the ship, the plating's own tone, so a texel at the edge never bleeds black
    albedo[~ship] = (0.72, 0.75, 0.78)
    em = np.clip(d.em, 0, 1)
    warp = np.where(d.warp[..., None], em, 0.0)
    light = np.where(d.warp[..., None], 0.0, em)
    return {"albedo": albedo, "light": light, "warp": warp}


def _save(rgb: np.ndarray, path: Path) -> None:
    out = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    surf = pygame.image.frombuffer(np.ascontiguousarray(out).tobytes(), (out.shape[1], out.shape[0]), "RGB")
    pygame.image.save(surf, str(path))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pos, nrm, uv, idx = bake()
    blob = (np.array([len(pos), idx.size], "<i4").tobytes() + pos.tobytes() + nrm.tobytes() + uv.tobytes()
            + idx.tobytes())
    (OUT / "mesh.bin.gz").write_bytes(gzip.compress(blob, 9, mtime=0))
    print("mesh:", len(pos), "vertices,", len(idx), "triangles")
    for name, rgb in paint().items():
        _save(rgb, OUT / f"{name}.png")
        print("wrote", name, rgb.shape[1], "x", rgb.shape[0])


if __name__ == "__main__":
    main()
