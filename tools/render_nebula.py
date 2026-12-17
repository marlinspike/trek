"""Bake the nebula gas textures: `python tools/render_nebula.py`.

Writes src/begin/assets/nebula/<kind>.png for each kind of cloud (sim/terrain.KINDS): a 1024 × 1024 RGB picture
of glowing gas that tiles seamlessly, with soft clumps, a drift of colour across it, bright filaments and dark
dust lanes. The game masks it with each cloud's own shape (ui/nebula.py), so the rules and the picture agree on
where the gas is; this only says what the gas looks like. At the map's 125 world units to a texel one tile spans
128,000 units, more than a whole cloud, so no repeat shows.

Every layer is white noise shaped in Fourier space (power falling as 1 / f^β), which tiles by construction.
Needs numpy, which the game itself does not.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "src" / "begin" / "assets" / "nebula"
SIZE = 1024

# Each kind: three colours the gas drifts between, the filaments' colour, and the glow it is scaled to. The
# glow is low (the gas is added to the dark map and ships and words must stand out on it): the mean texel
# comes out near `mean`, and nothing in the gas is darker than `floor` × that.
PALETTES: dict[str, dict[str, object]] = {
    "dust": {"colours": ((130, 52, 112), (86, 52, 150), (52, 64, 150)), "filament": (236, 178, 236),
             "mean": 64.0, "floor": 0.5, "seed": 11},
    "ion": {"colours": ((44, 120, 150), (54, 78, 170), (96, 84, 178)), "filament": (180, 226, 255),
            "mean": 62.0, "floor": 0.5, "seed": 23},
}


def spectral(rng: np.random.Generator, beta: float, low: int = 1, soft: float = 0.0) -> np.ndarray:
    """Tileable noise, 0..1: white noise with its power shaped to 1 / f^beta (wavelengths longer than a
    tile / `low` left out; with `soft`, wavelengths shorter than SIZE / soft fade out, so nothing is grainy)."""
    w = rng.standard_normal((SIZE, SIZE))
    f = np.fft.fftfreq(SIZE) * SIZE
    k = np.sqrt(f[None, :] ** 2 + f[:, None] ** 2)
    shape = np.where(k >= low, 1.0 / np.maximum(k, 1.0) ** (beta / 2.0), 0.0)
    if soft:
        shape = shape * np.exp(-((k / soft) ** 2))
    out = np.real(np.fft.ifft2(np.fft.fft2(w) * shape))
    lo, hi = np.percentile(out, 0.5), np.percentile(out, 99.5)
    return np.clip((out - lo) / (hi - lo), 0.0, 1.0)


def smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def bake(kind: str) -> np.ndarray:
    """The gas of one kind: an RGB array, SIZE × SIZE, uint8."""
    p = PALETTES[kind]
    rng = np.random.default_rng(int(p["seed"]))           # type: ignore[call-overload]
    body = spectral(rng, 3.2, 2)                           # soft clumps
    fine = spectral(rng, 2.6, 6, 160.0)                    # the clumps' grain, seen close in
    dust = spectral(rng, 3.2, 3, 140.0)                    # dark lanes of dust
    hue = spectral(rng, 3.6, 1)                            # the slow drift of colour
    # filaments: the ridges of two noises (1 - |2n - 1|), sharpened into thin bright strands
    strands = np.zeros((SIZE, SIZE))
    for beta, low, weight in ((3.4, 2, 1.0), (3.1, 4, 0.4)):
        n = spectral(rng, beta, low, 90.0)
        strands += weight * (1.0 - np.abs(2.0 * n - 1.0)) ** 4
    strands *= smoothstep(0.25, 0.75, body)                # strands live in the thicker gas
    light = 0.30 + 0.70 * body ** 1.6 + 0.10 * (fine - 0.5)
    light *= 1.0 - 0.62 * smoothstep(0.58, 0.86, dust)     # lanes of dust cross it, darker
    c0, c1, c2 = (np.array(c, dtype=float) for c in p["colours"])   # type: ignore[attr-defined]
    h = hue[..., None]
    colour = np.where(h < 0.5, c0 + (c1 - c0) * (h / 0.5), c1 + (c2 - c1) * ((h - 0.5) / 0.5))
    rgb = colour * light[..., None] + np.array(p["filament"], dtype=float) * (0.26 * strands)[..., None]  # type: ignore[arg-type]
    mean = float(p["mean"])                                 # type: ignore[arg-type]
    rgb *= mean / rgb.mean()
    rgb = np.maximum(rgb, colour / colour.mean() * mean * float(p["floor"]))  # type: ignore[arg-type]
    return np.clip(rgb, 0, 255).astype(np.uint8)


def main(argv: list[str]) -> int:
    import pygame

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for kind in argv or list(PALETTES):
        rgb = bake(kind)
        surf = pygame.Surface((SIZE, SIZE))
        pygame.surfarray.blit_array(surf, rgb.transpose(1, 0, 2))
        pygame.image.save(surf, str(OUT_DIR / f"{kind}.png"))
        print(f"{kind}: mean {rgb.reshape(-1, 3).mean(axis=0).round(1)}, max {rgb.reshape(-1, 3).max(axis=0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
