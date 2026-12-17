"""Palette, fonts and small drawing helpers for the tactical console.

A restrained, programmatic look: deep navy field, cyan for our side, muted
red for hostiles, amber for caution, teal for healthy systems.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pygame
from . import gfx

Color = tuple[int, int, int]

BG = (9, 16, 31)
BG_PANEL = (13, 22, 41)
BG_PANEL_HI = (19, 31, 56)
BG_INPUT = (7, 12, 24)
GRID = (22, 36, 62)
GRID_MAJOR = (30, 49, 82)
BORDER = (38, 58, 92)
BORDER_HI = (66, 98, 146)

TEXT = (206, 219, 236)
TEXT_DIM = (124, 142, 170)
TEXT_FAINT = (104, 122, 154)   # still quiet, but readable on the panels (about 4.5:1)

FRIEND = (79, 209, 232)       # Federation / own side cyan
FRIEND_DIM = (44, 120, 140)
ALLY = (128, 196, 255)
HOSTILE = (201, 86, 79)       # muted red
HOSTILE_DIM = (120, 56, 56)
UNKNOWN = (190, 170, 120)
CAUTION = (232, 170, 64)      # amber
ALERT = (236, 98, 82)
GOOD = (64, 196, 168)         # teal: healthy systems
CREW = (178, 160, 230)
HAIL = (238, 196, 120)         # an enemy captain's voice over the comms [E]
PHASER = (255, 170, 90)
PHASER_FRIEND = (130, 230, 255)
TORPEDO = (255, 120, 80)
TORPEDO_FRIEND = (120, 210, 255)
PLASMA = (140, 255, 120)
EXHAUST = (236, 128, 212)      # warp plasma vented from a damaged drive [E]
CLOAK = (128, 232, 204)        # our own ship under her cloak [E]
HIVE = (110, 236, 130)         # the Borg: their ships' light, adaptation, the hive's marks [E]
PROBE = (230, 200, 120)
BLAST = (255, 200, 140)
SHIELD = (96, 170, 255)
REPAIR = (120, 220, 255)      # systems the repair crews are working on

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


def health_color(health: float, destroyed: bool = False) -> Color:
    """Teal → amber → red as a system degrades; grey when destroyed."""
    if destroyed:
        return (70, 74, 86)
    if health >= 0.999:
        return GOOD
    if health >= 0.5:
        t = (health - 0.5) / 0.5
        return _mix(CAUTION, GOOD, t)
    return _mix(ALERT, CAUTION, health / 0.5)


def _mix(a: Color, b: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def mix(a: Color, b: Color, t: float) -> Color:
    return _mix(a, b, t)


def dim(c: Color, f: float) -> Color:
    return (int(c[0] * f), int(c[1] * f), int(c[2] * f))


_FONT_FILES = {
    ("ui", "regular"): "Inter-Regular.ttf",
    ("ui", "medium"): "Inter-Medium.ttf",
    ("ui", "semibold"): "Inter-SemiBold.ttf",
    ("mono", "regular"): "JetBrainsMono-Regular.ttf",
    ("mono", "medium"): "JetBrainsMono-Medium.ttf",
    ("display", "regular"): "Exo2-Medium.ttf",
    ("display", "medium"): "Exo2-Medium.ttf",
    ("display", "semibold"): "Exo2-SemiBold.ttf",
    ("title", "regular"): "Goldman-Bold.ttf",
}
# Exo 2, the display face for headings, menus and short buttons, is spaced out a little, console-style.
# Goldman is only for the game's title, drawn as metal lettering by `title_art`.
_SCALE: dict[str, float] = {}
_TRACK = {"display": 0.06, "title": 0.06}       # extra space between letters, as a fraction of the size


def _usable(f: pygame.font.Font) -> bool:
    """Some SDL_ttf/FreeType builds load a font but measure every glyph as zero width."""
    try:
        return f.size("Ag")[0] > 0 and f.render("Ag", True, TEXT).get_width() > 0
    except pygame.error:
        return False


@lru_cache(maxsize=64)
def _fallback(size: int) -> pygame.font.Font:
    return pygame.font.Font(None, int(size * 1.3))


@lru_cache(maxsize=64)
def font(size: int, family: str = "ui", weight: str = "regular") -> pygame.font.Font:
    """Bundled fonts (Inter for text, JetBrains Mono for figures, Exo 2 for headings and buttons, Goldman for the title),
    falling back to pygame's default."""
    name = _FONT_FILES.get((family, weight)) or _FONT_FILES[(family, "regular")]
    try:
        f = pygame.font.Font(str(FONT_DIR / name), round(size * _SCALE.get(family, 1.0)))
        if _usable(f):
            return f
    except (OSError, pygame.error):
        pass
    return _fallback(size)


def _has_glyphs(f: pygame.font.Font, s: str) -> bool:
    """The display face covers Latin text and punctuation, but no arrows or symbols (U+2190 on); SDL
    draws a box for a missing glyph rather than saying so, hence the range check."""
    return all(ord(c) < 0x2190 for c in s)


@lru_cache(maxsize=1024)
def _tracked(s: str, color: Color, size: int, family: str, weight: str) -> pygame.Surface:
    """A line drawn a letter at a time with extra space between the letters."""
    f = font(size, family, weight)
    gap = round(size * _TRACK[family])
    glyphs = [f.render(c, True, color) for c in s]
    w = sum(g.get_width() for g in glyphs) + gap * max(0, len(s) - 1)
    out = pygame.Surface((max(1, w), f.get_height()), pygame.SRCALPHA)   # at the size asked: plain pixels
    x = 0
    for g in glyphs:
        out.blit(g, (x, 0))
        x += g.get_width() + gap
    return out


def render(s: str, color: Color, size: int = 14, family: str = "ui", weight: str = "regular") -> pygame.Surface:
    """Render a line of text, never raising: a string the font can't measure falls back to the default font.

    The same labels are drawn every frame, so finished lines are cached; callers must not draw on the result."""
    return _render_cached(s, tuple(color), size, family, weight, gfx.SCALE)    # type: ignore[arg-type]


@lru_cache(maxsize=2048)
def _render_cached(s: str, color: Color, size: int, family: str, weight: str, scale: float = 1.0) -> pygame.Surface:
    """At a density above 1 the line is set in a font `scale` times the size and handed over as a Canvas of
    the logical size, so the letters are drawn with every pixel the screen has."""
    if scale > 1.0:
        return gfx.adopt(_render_plain(s, color, max(1, round(size * scale)), family, weight), scale)
    return _render_plain(s, color, size, family, weight)


def _render_plain(s: str, color: Color, size: int, family: str, weight: str) -> pygame.Surface:
    f = font(size, family, weight)
    if family == "display" and not _has_glyphs(f, s):
        f = font(size, "ui", weight)              # a symbol the display face lacks: the whole label in Inter
    elif family in _TRACK and f is not _fallback(size):
        try:
            return _tracked(s, tuple(color), size, family, weight)    # type: ignore[arg-type]
        except pygame.error:
            pass
    try:
        return f.render(s, True, color)
    except pygame.error:
        pass
    try:
        return _fallback(size).render(s, True, color)
    except pygame.error:
        return pygame.Surface((0, f.get_height()), pygame.SRCALPHA)


def text(surf: pygame.Surface, s: str, pos: tuple[float, float], color: Color = TEXT, size: int = 14,
         family: str = "ui", weight: str = "regular", anchor: str = "topleft") -> pygame.Rect:
    img = render(s, color, size, family, weight)
    r = img.get_rect()
    setattr(r, anchor, (int(pos[0]), int(pos[1])))
    surf.blit(img, r)
    if _ink is not None:
        _ink.append(Ink("text", s, r.copy(), surf, surf.get_clip()))
    return r


def label(surf: pygame.Surface, s: str, pos: tuple[float, float], color: Color = TEXT, size: int = 12,
          family: str = "ui", weight: str = "medium", anchor: str = "topleft") -> pygame.Rect:
    """Text on the map: the letters ringed by a soft dark edge, so a name stays legible over stars, grid
    lines, shield rings and torpedo bursts. Same placement as `text` (the edge hangs a pixel outside)."""
    img = _haloed(s, tuple(color), size, family, weight)    # type: ignore[arg-type]
    r = img.get_rect().inflate(-2, -2)
    setattr(r, anchor, (int(pos[0]), int(pos[1])))
    surf.blit(img, (r.x - 1, r.y - 1))
    if _ink is not None:
        _ink.append(Ink("label", s, r.copy(), surf, surf.get_clip()))
    return r


def _haloed(s: str, color: Color, size: int, family: str, weight: str) -> pygame.Surface:
    return _haloed_at(s, color, size, family, weight, gfx.SCALE)


@lru_cache(maxsize=512)
def _haloed_at(s: str, color: Color, size: int, family: str, weight: str, scale: float) -> pygame.Surface:
    fg = render(s, color, size, family, weight)
    edge = render(s, (2, 5, 12), size, family, weight).copy()
    edge.set_alpha(150)
    out = gfx.Surface((fg.get_width() + 2, fg.get_height() + 2), pygame.SRCALPHA)
    for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2), (0, 0), (2, 2), (0, 2), (2, 0)):
        out.blit(edge, (dx, dy))
    out.blit(fg, (1, 1))
    return out


def text_width(s: str, size: int = 14, family: str = "ui", weight: str = "regular") -> int:
    """How wide `render` will draw the line, in logical pixels (at a high density, measured in the font the
    line is really set in, so words laid out side by side keep their spacing)."""
    return _text_width_at(s, size, family, weight, gfx.SCALE)


@lru_cache(maxsize=4096)
def _text_width_at(s: str, size: int, family: str, weight: str, scale: float) -> int:
    if scale > 1.0:
        return gfx._ceil(_text_width_at(s, max(1, round(size * scale)), family, weight, 1.0) / scale)
    try:
        f = font(size, family, weight)
        if family == "display" and not _has_glyphs(f, s):
            f = font(size, "ui", weight)
        elif family in _TRACK:
            return f.size(s)[0] + round(size * _TRACK[family]) * max(0, len(s) - 1)
        return f.size(s)[0]
    except pygame.error:
        return _fallback(size).size(s)[0]


def wrap(s: str, size: int, width: int, family: str = "ui", weight: str = "regular") -> list[str]:
    """The lines of `s` that fit `width` pixels, broken between words; a line break in `s` starts a new line,
    and a single word too long for the width is broken between its letters rather than left to run over.
    Words joined by a no-break space ("3\u00a0×\u00a0Dreadnought") stay on one line."""
    out: list[str] = []
    for para in s.split("\n"):
        line = ""
        for word in (w for w in para.split(" ") if w):     # a no-break space (U+00A0) keeps words together
            trial = f"{line} {word}" if line else word
            if text_width(trial, size, family, weight) <= width:
                line = trial
                continue
            if line:
                out.append(line)
            line = word
            while len(line) > 1 and text_width(line, size, family, weight) > width:
                cut = len(line) - 1
                while cut > 1 and text_width(line[:cut], size, family, weight) > width:
                    cut -= 1
                out.append(line[:cut])
                line = line[cut:]
        out.append(line)
    return out


def fit(s: str, size: int, width: int, family: str = "ui", weight: str = "regular") -> str:
    """`s` as it is if it fits `width` pixels, otherwise cut short with an ellipsis so it does."""
    if text_width(s, size, family, weight) <= width:
        return s
    while s and text_width(s.rstrip() + "…", size, family, weight) > width:
        s = s[:-1]
    return s.rstrip() + "…" if s else ""


def clip_lines(lines: list[str], most: int, size: int, width: int, family: str = "ui",
               weight: str = "regular") -> list[str]:
    """At most `most` of `lines`; if some are left out the last one kept ends with an ellipsis."""
    if most <= 0:
        return []
    if len(lines) <= most:
        return lines
    kept = lines[:most]
    kept[-1] = fit(kept[-1] + " " + lines[most], size, width, family, weight)
    if not kept[-1].endswith("…"):
        kept[-1] = fit(kept[-1].rstrip() + "…", size, width, family, weight)
    return kept


def para(surf: pygame.Surface, s: str, pos: tuple[float, float], width: int, color: Color = TEXT, size: int = 14,
         line_h: int | None = None, family: str = "ui", weight: str = "regular", bottom: float | None = None) -> int:
    """Draw `s` wrapped to `width` pixels from `pos` down; with `bottom`, lines that would pass it are left
    out and the last one shown ends with an ellipsis. Returns the y just below the last line."""
    step = line_h or round(size * 1.6)
    x, y = int(pos[0]), int(pos[1])
    lines = wrap(s, size, width, family, weight)
    if bottom is not None:
        lines = clip_lines(lines, max(1, int((bottom - y) // step)), size, width, family, weight)
    for ln in lines:
        text(surf, ln, (x, y), color, size, family, weight)
        y += step
    return y


# ------------------------------------------------------------------ the text-fits check

@dataclass
class Ink:
    """One thing drawn while `watching`: a line of text or a panel, and the surface it went on."""
    kind: str                  # "text", "label" or "panel"
    text: str
    rect: pygame.Rect
    surf: pygame.Surface
    clip: pygame.Rect          # the surface's clip when it was drawn (a scrolling list clips to its view)


_ink: list[Ink] | None = None


@contextmanager
def watching() -> Iterator[list[Ink]]:
    """Record every line of text and every panel drawn inside the block, so a test can check that no words
    run past their panel or off the screen (tests/test_text_fits.py). Costs nothing when not in use."""
    global _ink
    before, _ink = _ink, []
    try:
        yield _ink
    finally:
        _ink = before


def frame(surf: pygame.Surface, rect: pygame.Rect) -> None:
    """Tell `watching` that `rect` on `surf` is a panel whose words must stay inside it."""
    if _ink is not None:
        _ink.append(Ink("panel", "", pygame.Rect(rect), surf, surf.get_clip()))


def bar(surf: pygame.Surface, rect: pygame.Rect, frac: float, color: Color, bg: Color = (24, 36, 60)) -> None:
    gfx.draw.rect(surf, bg, rect, border_radius=2)
    frac = max(0.0, min(1.0, frac))
    if frac > 0:
        r = rect.copy()
        r.width = max(1, int(rect.width * frac))
        gfx.draw.rect(surf, color, r, border_radius=2)


_alert = 0.0      # 0..1: how far panel borders are tinted red this frame (red alert)


def set_alert(level: float) -> None:
    """Red alert: the panels' borders take on this much of the alert colour (0 = none)."""
    global _alert
    _alert = max(0.0, min(1.0, level))


def border() -> Color:
    return mix(BORDER, ALERT, _alert) if _alert > 0 else BORDER


SHADOW_REACH = 10          # pixels a card's shadow spreads past its edge
SHADOW_DROP = 4            # pixels it falls below the card
SHADOW_ALPHA = 150         # how dark it is under the card


def shadow(surf: pygame.Surface, rect: pygame.Rect, radius: int = 4) -> None:
    """A soft shadow under a card, so it sits above the map rather than painted on it (off with the lighting
    switch on the Display page). Only the rim that shows past the card is drawn: the card covers the rest."""
    frame(surf, rect)
    if not gfx.LIGHTING or rect.w <= 0 or rect.h <= 0:
        return
    img = _shadow(rect.w, rect.h, radius, gfx.SCALE)
    pad, top = SHADOW_REACH, SHADOW_REACH - SHADOW_DROP      # where the card sits in the shadow image
    iw, ih = img.get_size()
    x0, y0 = rect.x - pad, rect.y - top
    inset = radius + 2                                       # the card's rounded corners let a little show
    for area in (pygame.Rect(0, 0, iw, top + inset), pygame.Rect(0, top + rect.h - inset, iw, ih - top - rect.h + inset),
                 pygame.Rect(0, top + inset, pad + inset, rect.h - 2 * inset),
                 pygame.Rect(pad + rect.w - inset, top + inset, iw - pad - rect.w + inset, rect.h - 2 * inset)):
        if area.w > 0 and area.h > 0:
            surf.blit(img, (x0 + area.x, y0 + area.y), area)


@lru_cache(maxsize=16)
def _blurred_card(w: int, h: int, radius: int, scale: float) -> pygame.Surface:
    """The shadow of a `w` × `h` card, blurred (the slow part: a card's worth of gaussian blur)."""
    pad = SHADOW_REACH
    img = gfx.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
    img.fill((0, 0, 0, 0))
    gfx.draw.rect(img, (0, 0, 0, SHADOW_ALPHA), pygame.Rect(pad, pad, w, h), border_radius=radius + 2)
    return gfx.transform.gaussian_blur(img, pad // 2)


@lru_cache(maxsize=128)
def _shadow(w: int, h: int, radius: int, scale: float) -> pygame.Surface:
    """A card's shadow, any size: cut from one blurred square (corners as they are, edges stretched), so a card of
    a new size costs a few blits, not a blur [E]. A card too small for that is blurred whole."""
    pad = SHADOW_REACH
    core = 4 * pad                           # the square card blurred once: its edges are even across the middle
    c = 2 * pad + radius + 2                 # each corner piece (logical pixels): clear of the blur's reach
    if w < core or h < core or 2 * c > core + 2 * pad:
        return _blurred_card(w, h, radius, scale)
    base = _blurred_card(core, core, radius, scale)
    s = getattr(base, "density", 1.0)
    bw, bh = pygame.Surface.get_size(base)
    k = round(c * s)
    ow, oh = round((w + 2 * pad) * s), round((h + 2 * pad) * s)
    out = pygame.Surface((ow, oh), pygame.SRCALPHA)
    out.fill((0, 0, 0, 0))

    def piece(x: int, y: int, pw: int, ph: int, to: tuple[int, int], size: tuple[int, int]) -> None:
        part = pygame.Surface.subsurface(base, pygame.Rect(x, y, pw, ph))
        if size != (pw, ph):
            part = pygame.transform.scale(part, size)
        pygame.Surface.blit(out, part, to)

    mw, mh = ow - 2 * k, oh - 2 * k          # the stretched middle, across and down
    piece(0, 0, k, k, (0, 0), (k, k))
    piece(bw - k, 0, k, k, (ow - k, 0), (k, k))
    piece(0, bh - k, k, k, (0, oh - k), (k, k))
    piece(bw - k, bh - k, k, k, (ow - k, oh - k), (k, k))
    piece(k, 0, bw - 2 * k, k, (k, 0), (mw, k))
    piece(k, bh - k, bw - 2 * k, k, (k, oh - k), (mw, k))
    piece(0, k, k, bh - 2 * k, (0, k), (k, mh))
    piece(bw - k, k, k, bh - 2 * k, (ow - k, k), (k, mh))
    piece(k, k, bw - 2 * k, bh - 2 * k, (k, k), (mw, mh))
    return gfx.adopt(out, s) if s > 1.0 else out


def panel(surf: pygame.Surface, rect: pygame.Rect, title: str | None = None, accent: Color = FRIEND) -> int:
    """Draw a panel frame (`shadow` notes it for `watching`); returns the y where content should start."""
    shadow(surf, rect)
    gfx.draw.rect(surf, BG_PANEL, rect, border_radius=4)
    gfx.draw.rect(surf, border(), rect, 1, border_radius=4)
    if title:
        gfx.draw.line(surf, accent, (rect.x + 10, rect.y + 1), (rect.x + 34, rect.y + 1), 2)
        text(surf, title.upper(), (rect.x + 10, rect.y + 5), TEXT_DIM, 11, "display", weight="medium")
        return rect.y + 26
    return rect.y + 8


GOLD_METAL = ((0.0, (255, 244, 190)), (0.45, (240, 190, 80)), (0.55, (170, 110, 30)), (1.0, (250, 210, 110)))


@lru_cache(maxsize=8)
def title_art(s: str, size: int, lean: float = 0.15) -> pygame.Surface:
    """The game's title as metal lettering: a gold sheen banded across the middle, a bevelled top edge,
    a dark outline and a warm glow. The surface has a margin of `size // 3` round the letters."""
    m = render(s, (255, 255, 255), size, "title")
    w, h = m.get_size()
    if lean:                                     # sheared a row at a time into a forward lean
        sheared = gfx.Surface((w + int(h * lean), h), pygame.SRCALPHA)
        for y in range(h):
            sheared.blit(m, (int((h - y) * lean), y), pygame.Rect(0, y, w, 1))
        m = sheared
        w = m.get_width()
    fill = gfx.Surface((w, h), pygame.SRCALPHA)
    stops = GOLD_METAL
    for y in range(h):
        t = y / max(1, h - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                gfx.draw.line(fill, (*_mix(c0, c1, (t - t0) / (t1 - t0)), 255), (0, y), (w, y))
                break
    fill.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)        # the sheen, cut to the letters
    pad = size // 3
    out = gfx.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
    glow = gfx.Surface(out.get_size(), pygame.SRCALPHA)
    glow.blit(m, (pad, pad))
    glow.fill((255, 150, 60, 255), special_flags=pygame.BLEND_RGBA_MULT)
    glow = gfx.transform.gaussian_blur(glow, max(4, h // 10))
    glow.fill((255, 255, 255, 150), special_flags=pygame.BLEND_RGBA_MULT)
    out.blit(glow, (0, 0))
    edge = m.copy()                              # a dark outline a few pixels thick
    edge.fill((10, 20, 40, 255), special_flags=pygame.BLEND_RGBA_MULT)
    r = max(2, size // 26)
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + 1:
                out.blit(edge, (pad + dx, pad + dy))
    out.blit(fill, (pad, pad))
    bevel = m.copy()                             # light catching the top edges of the letters
    bevel.fill((255, 255, 255, 90), special_flags=pygame.BLEND_RGBA_MULT)
    bevel.blit(m, (0, max(1, size // 40)), special_flags=pygame.BLEND_RGBA_SUB)
    out.blit(bevel, (pad, pad))
    return out


__all__ = [n for n in dir() if n.isupper()] + ["Ink", "bar", "border", "clip_lines", "set_alert", "dim", "fit", "font",
                                                "frame", "health_color", "mix", "panel", "para", "render", "text",
                                                "text_width", "title_art", "watching", "wrap"]
