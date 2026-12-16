"""Taking stock, drawn on the map [E] (crew/stock.py reads the fight; this draws it).

Space stops the fight and the map itself tells the captain what is going on: a ring and a few words beside each
enemy (red: the most dangerous now, amber: the next), one line at the top left on how the fight is going with a bar
of the damage dealt against the damage taken over the last half minute, and the officers' tactics in a row along
the map's foot. The tactic under the pointer (or the first) is previewed on the map: who goes for whom. Keys 1 to 3,
or a click, choose one; Space (or Esc) goes back to the fight with nothing changed.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import TYPE_CHECKING

import pygame

from . import gfx, theme
from .widgets import UI

if TYPE_CHECKING:
    from ..crew.counsel import Plan
    from ..crew.stock import CheckIn, Mark, Stock, TacticView
    from .camera import Camera

Pose = Mapping[int, tuple[float, ...]]

TONE_COLOR: dict[str, theme.Color] = {"good": theme.GOOD, "caution": theme.CAUTION, "alert": theme.ALERT,
                                     "dim": theme.TEXT_DIM}
LEVEL_COLOR: dict[str, theme.Color] = {"high": theme.ALERT, "mid": theme.CAUTION, "low": theme.TEXT_DIM}
RING = {"high": 30, "mid": 24}       # pixels: the ring round a ship that matters
READ_W = 470
CHIP_H = 72                          # the least a tactic card stands; it grows to hold its officer's whole reason
CHIP_LINES = 6                       # the most reason lines a card holds
REASON_SIZE = 11
FEW = 4                              # up to this many enemies, even the quiet ones get words
STRIP_W = 470
CHECK_W = 620
VEIL = 70                            # how much the map dims while the captain takes stock


def _chip_w(map_rect: pygame.Rect, n: int) -> int:
    return (map_rect.width - 28 - 8 * (n - 1)) // max(1, n)


def _reason(text: str, w: int) -> list[str]:
    lines = theme.wrap(text, REASON_SIZE, w - 48)
    if len(lines) > CHIP_LINES:
        lines = lines[:CHIP_LINES - 1] + [theme.fit(" ".join(lines[CHIP_LINES - 1:]), REASON_SIZE, w - 48)]
    return lines


def _title(plan: Plan, w: int) -> list[str]:
    lines = theme.wrap(plan.title, 14, w - 56 - theme.text_width(plan.name, 11))
    return lines if len(lines) <= 2 else [lines[0], theme.fit(" ".join(lines[1:]), 14, w - 56)]


def _chip_h(plan: Plan, w: int) -> int:
    return 24 + 20 * len(_title(plan, w)) + 16 * len(_reason(plan.reason, w))


def chip_rects(map_rect: pygame.Rect, plans: Sequence[Plan]) -> list[pygame.Rect]:
    """Where the tactics sit: an even row along the map's foot, all as tall as the longest reason needs."""
    n = len(plans)
    if n <= 0:
        return []
    gap, pad = 8, 14
    w = _chip_w(map_rect, n)
    h = max(CHIP_H, max(_chip_h(p, w) for p in plans))
    y = map_rect.bottom - h - 10
    return [pygame.Rect(map_rect.x + pad + i * (w + gap), y, w, h) for i in range(n)]


def chips_top(map_rect: pygame.Rect, stock: Stock) -> int:
    """The top of the tactic row, so other words on the map can keep above it."""
    rects = chip_rects(map_rect, stock.tactics)
    return rects[0].y if rects else map_rect.bottom - 54


def previewed(map_rect: pygame.Rect, plans: Sequence[Plan], mouse: tuple[int, int], chosen: int) -> int:
    """The tactic shown on the map: the one under the pointer, else the one picked by keyboard."""
    n = len(plans)
    for i, r in enumerate(chip_rects(map_rect, plans)):
        if r.collidepoint(mouse):
            return i
    return chosen if 0 <= chosen < n else 0


def draw(surf: pygame.Surface, cam: Camera, stock: Stock, poses: Pose, own_id: int | None, map_rect: pygame.Rect,
         ui: UI, pick: Callable[[int], object], chosen: int, rate: str,
         taken: list[pygame.Rect] | None = None) -> None:
    old = surf.get_clip()
    surf.set_clip(map_rect)
    veil = pygame.Surface(map_rect.size, pygame.SRCALPHA)
    veil.fill((4, 8, 16, VEIL))
    surf.blit(veil, map_rect.topleft)
    shown = previewed(map_rect, stock.tactics, ui.mouse, chosen)
    if 0 <= shown < len(stock.previews):
        _preview(surf, cam, stock.previews[shown], poses, own_id)
    busy = list(taken or [])
    busy.append(_read_rect(map_rect))
    busy.extend(chip_rects(map_rect, stock.tactics))
    quiet = len(stock.notes) > FEW         # a crowded fight: only the ships that matter get words
    for note in sorted(stock.notes, key=lambda n: ("high", "mid", "low").index(n.level)):
        pose = poses.get(note.ship_id)
        if pose is None:
            continue
        x, y = cam.to_screen(pose[0], pose[1])
        if not map_rect.collidepoint(x, y):
            continue
        col = LEVEL_COLOR[note.level]
        if note.level in RING:
            _ring(surf, x, y, RING[note.level], col)
        if quiet and note.level == "low":
            continue
        spot = _tag_spot(x, y, note.words, map_rect, busy)
        if spot is not None:
            _tag(surf, spot, note.words, col)
            busy.append(spot.inflate(4, 4))
    _read(surf, stock, map_rect, rate)
    _chips(surf, stock, map_rect, ui, pick, shown)
    surf.set_clip(old)


def _read_rect(map_rect: pygame.Rect) -> pygame.Rect:
    return pygame.Rect(map_rect.x + 12, map_rect.y + 36, min(READ_W, map_rect.width - 24), 66)


def _read(surf: pygame.Surface, stock: Stock, map_rect: pygame.Rect, rate: str) -> None:
    r = _read_rect(map_rect)
    _panel(surf, r, TONE_COLOR.get(stock.tone, theme.TEXT_DIM))
    theme.label(surf, f"TAKING STOCK · {rate}", (r.x + 14, r.y + 8), theme.TEXT_DIM, 11)
    theme.text(surf, "Space: back to the fight", (r.right - 12, r.y + 7), theme.TEXT_FAINT, 11, anchor="topright")
    head_w = r.width - 28 - (150 if stock.share is not None else 0)
    theme.text(surf, theme.fit(stock.headline, 16, head_w), (r.x + 14, r.y + 26), TONE_COLOR.get(stock.tone, theme.TEXT), 16)
    theme.text(surf, theme.fit(stock.detail, 11, r.width - 28), (r.x + 14, r.y + 48), theme.TEXT_FAINT, 11)
    share = stock.share
    if share is not None:
        bw, bx, by = 130, r.right - 144, r.y + 32
        ours = int(bw * share)
        pygame.draw.rect(surf, theme.FRIEND, (bx, by, ours, 8), border_radius=2)
        pygame.draw.rect(surf, theme.HOSTILE, (bx + ours, by, bw - ours, 8), border_radius=2)


def _chips(surf: pygame.Surface, stock: Stock, map_rect: pygame.Rect, ui: UI, pick: Callable[[int], object],
           shown: int) -> None:
    rects = chip_rects(map_rect, stock.tactics)
    if not rects:
        r = pygame.Rect(map_rect.x + 14, map_rect.bottom - 44, 420, 32)
        _panel(surf, r, theme.BORDER)
        theme.text(surf, "No officer on the bridge to offer a tactic.", (r.x + 12, r.y + 8), theme.TEXT_DIM, 13)
        return
    for i, (plan, r) in enumerate(zip(stock.tactics, rects)):
        on = i == shown
        _panel(surf, r, theme.CAUTION if on else theme.BORDER, 242)
        if on:
            pygame.draw.rect(surf, theme.CAUTION, r, 1, border_radius=4)
        theme.text(surf, str(i + 1), (r.x + 12, r.y + 9), theme.CAUTION, 18)
        theme.text(surf, plan.name, (r.right - 10, r.y + 12), theme.TEXT_FAINT, 11, anchor="topright")
        y = r.y + 9
        for ln in _title(plan, r.width):
            theme.text(surf, ln, (r.x + 36, y), theme.TEXT if on else theme.TEXT_DIM, 14)
            y += 20
        y += 4
        for ln in _reason(plan.reason, r.width):
            theme.text(surf, ln, (r.x + 36, y), theme.TEXT if on else theme.TEXT_DIM, REASON_SIZE)
            y += 16
        ui.add(r, partial(pick, i), "; ".join(plan.lines))


def _preview(surf: pygame.Surface, cam: Camera, marks: tuple[Mark, ...], poses: Pose, own_id: int | None) -> None:
    """The chosen tactic on the map: a dashed arrow from each ship of ours to the enemy she would go for."""
    for m in marks:
        src = m.source if m.source is not None else own_id
        a = poses.get(src) if src is not None else None
        if a is None:
            continue
        ax, ay = cam.to_screen(a[0], a[1])
        b = poses.get(m.to) if m.to is not None else None
        col = theme.CAUTION if m.kind != "hail" else theme.HAIL
        if m.kind == "away":
            if b is not None:
                bx, by = cam.to_screen(b[0], b[1])
                ang = math.atan2(ay - by, ax - bx)
            else:
                ang = -math.pi / 2
            _arrow(surf, (ax, ay), (ax + 150 * math.cos(ang), ay + 150 * math.sin(ang)), col)
        elif b is not None:
            bx, by = cam.to_screen(b[0], b[1])
            d = math.hypot(bx - ax, by - ay)
            if d < 30:
                continue
            k = (d - 22) / d          # stop short of her hull
            _arrow(surf, (ax, ay), (ax + (bx - ax) * k, ay + (by - ay) * k), col)


def _arrow(surf: pygame.Surface, a: tuple[float, float], b: tuple[float, float], col: theme.Color) -> None:
    (x0, y0), (x1, y1) = a, b
    length = math.hypot(x1 - x0, y1 - y0)
    n = max(2, int(length // 12))
    for i in range(0, n, 2):
        p = (x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n)
        q = (x0 + (x1 - x0) * (i + 1) / n, y0 + (y1 - y0) * (i + 1) / n)
        pygame.draw.line(surf, col, p, q, 3)
    ang = math.atan2(y1 - y0, x1 - x0)
    for d in (2.6, -2.6):
        pygame.draw.line(surf, col, (x1, y1), (x1 + 14 * math.cos(ang + d), y1 + 14 * math.sin(ang + d)), 3)


def _ring(surf: pygame.Surface, x: float, y: float, rad: int, col: theme.Color) -> None:
    g = gfx.Surface((rad * 2 + 8, rad * 2 + 8), pygame.SRCALPHA)
    gfx.draw.circle(g, (*col, 16), (rad + 4, rad + 4), rad)
    gfx.draw.circle(g, (*col, 150), (rad + 4, rad + 4), rad, 2)
    surf.blit(g, (x - rad - 4, y - rad - 4))


def _tag_spot(x: float, y: float, words: str, area: pygame.Rect, busy: list[pygame.Rect]) -> pygame.Rect | None:
    """Where her words go: below and right of her, else the other corners, clear of names, cards and other words."""
    w, h = theme.text_width(words, 12) + 12, 20
    for dx, dy in ((16, 12), (16, -34), (-16 - w, 12), (-16 - w, -34), (16, 34), (-16 - w, 34)):
        r = pygame.Rect(int(x + dx), int(y + dy), w, h)
        if area.contains(r) and r.collidelist(busy) < 0:
            return r
    return None


def _tag(surf: pygame.Surface, r: pygame.Rect, words: str, col: theme.Color) -> None:
    back = pygame.Surface(r.size, pygame.SRCALPHA)
    back.fill((*theme.BG, 200))
    surf.blit(back, r.topleft)
    theme.text(surf, words, (r.x + 6, r.y + 2), col, 12)


def _panel(surf: pygame.Surface, r: pygame.Rect, accent: theme.Color, alpha: int = 238) -> None:
    box = pygame.Surface(r.size, pygame.SRCALPHA)
    box.fill((*theme.BG_PANEL, alpha))
    surf.blit(box, r.topleft)
    pygame.draw.rect(surf, theme.BORDER_HI, r, 1, border_radius=4)
    pygame.draw.line(surf, accent, (r.x + 1, r.y + 1), (r.x + 70, r.y + 1), 2)


def draw_strip(surf: pygame.Surface, at: tuple[int, int], width: int, t: TacticView) -> pygame.Rect:
    """The chosen tactic, at the top left of the map: its title, how it is going, and the time to its check-in."""
    r = pygame.Rect(at[0], at[1], min(STRIP_W, width), 62)
    _panel(surf, r, theme.CAUTION)
    theme.label(surf, "TACTIC", (r.x + 14, r.y + 8), theme.TEXT_DIM, 11)
    theme.text(surf, t.officer, (r.x + 72, r.y + 7), theme.TEXT_FAINT, 11)
    right = 150
    theme.text(surf, theme.fit(t.title, 15, r.width - 28 - right), (r.x + 14, r.y + 24), theme.TEXT, 15)
    theme.text(surf, theme.fit(t.words, 11, r.width - 28 - right), (r.x + 14, r.y + 44), theme.GOOD if t.fraction else theme.TEXT_DIM, 11)
    bx, bw = r.right - right, right - 14
    theme.text(surf, f"check-in {t.left:.0f} s", (bx, r.y + 8), theme.TEXT_DIM, 11)
    _bar(surf, bx, r.y + 26, bw, 1.0 - t.left / t.span, theme.TEXT_DIM)
    if t.fraction is not None:
        theme.text(surf, "progress", (bx, r.y + 36), theme.TEXT_FAINT, 10)
        _bar(surf, bx, r.y + 50, bw, t.fraction, theme.GOOD)
    return r


def check_rect(map_rect: pygame.Rect, c: CheckIn) -> pygame.Rect:
    """Where the officer's report stands: low in the middle of the map."""
    w = min(CHECK_W, map_rect.width - 40)
    lines = [ln for line in c.lines for ln in theme.wrap(line, 13, w - 32)]
    r = pygame.Rect(0, 0, w, 76 + 20 * len(lines) + (24 if c.next is not None else 0) + 52)
    r.midbottom = (map_rect.centerx, map_rect.bottom - 24)
    return r


def draw_check(surf: pygame.Surface, map_rect: pygame.Rect, c: CheckIn, ui: UI, on_next: Callable[[], object],
               on_keep: Callable[[], object], on_stock: Callable[[], object], left: float, rate: str) -> pygame.Rect:
    """The officer's report on the tactic, low in the middle of the map, while time runs slow."""
    r = check_rect(map_rect, c)
    w = r.width
    lines = [ln for line in c.lines for ln in theme.wrap(line, 13, w - 32)]
    col = TONE_COLOR.get(c.tone, theme.TEXT)
    _panel(surf, r, col, 246)
    theme.label(surf, f"{c.officer.upper()} · {theme.fit(c.title.upper(), 11, w - 220)}", (r.x + 16, r.y + 10),
                theme.TEXT_DIM, 11)
    theme.text(surf, rate, (r.right - 14, r.y + 9), theme.CAUTION, 11, anchor="topright")
    theme.text(surf, c.headline, (r.x + 16, r.y + 30), col, 18)
    y = r.y + 60
    for ln in lines:
        theme.text(surf, ln, (r.x + 16, y), theme.TEXT, 13)
        y += 20
    if c.next is not None:
        theme.text(surf, f"{c.next.name} suggests next:", (r.x + 16, y + 4), theme.TEXT_DIM, 12)
        y += 24
    x = r.x + 16
    buttons: list[tuple[str, Callable[[], object], theme.Color]] = []
    if c.next is not None:
        buttons.append((f"1  {c.next.title}", on_next, theme.GOOD))
    buttons += [("2  Keep at it", on_keep, theme.TEXT), ("Space  Take stock", on_stock, theme.TEXT)]
    for words, act, bcol in buttons:
        bw = min(theme.text_width(words, 13) + 26, r.right - 16 - x)
        if bw < 60:
            break
        b = pygame.Rect(x, y + 6, bw, 28)
        pygame.draw.rect(surf, theme.BG_PANEL_HI, b, border_radius=3)
        pygame.draw.rect(surf, bcol if bcol != theme.TEXT else theme.BORDER_HI, b, 1, border_radius=3)
        theme.text(surf, theme.fit(words, 13, bw - 20), (b.x + 12, b.y + 6), bcol, 13)
        ui.add(b, act)
        x = b.right + 10
    theme.text(surf, f"carries on as it is in {left:.0f} s", (r.x + 16, r.bottom - 16), theme.TEXT_FAINT, 10)
    return r


def _bar(surf: pygame.Surface, x: int, y: int, w: int, frac: float, col: theme.Color) -> None:
    pygame.draw.rect(surf, theme.GRID_MAJOR, (x, y, w, 6), border_radius=2)
    pygame.draw.rect(surf, col, (x, y, int(w * max(0.0, min(1.0, frac))), 6), border_radius=2)


__all__ = ["check_rect", "chip_rects", "chips_top", "draw", "draw_check", "draw_strip", "previewed"]
