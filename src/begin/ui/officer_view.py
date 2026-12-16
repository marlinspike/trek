"""What the officers are doing, made visible [E].

Two pieces, both drawn by `BattleScene` while any officer is flying the ship
or working an objective:

- the activity panel, top left of the map: one block per officer with the job
  (conn, helm, or the objective), the current step in plain words, and how
  the job stands ("Wraith 3/6 shields out, weakest up 15%");
- intent on the map: the course the helm officer has chosen (amber while
  dodging torpedoes, with the torpedoes being dodged marked), the weapons
  officer's target bracketed and labelled with the system she is after, and
  the ring of bursts from her last salvo, which fades over a few seconds.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import pygame

from ..crew.helm import incoming
from ..crew.officers import Activity
from ..sim.observation import Observation
from ..sim.ship import Ship
from . import theme
from .camera import Camera
from . import gfx

PANEL_W = 470
AIM_FADE = 4.0          # seconds a salvo's ring stays on the map
HELM_SECONDS = 5.0      # how far ahead the helm officer's course is drawn

GAUGE_W = 84               # pixels: the bar of a long job's progress [E]
ROLE_WORDS = {"conn": "has the conn", "helm": "at the helm", "evasive": "evasive manoeuvres"}
TAKE_BACK = "click to take it back"     # the conn's block: the card is the button that hands the bridge back


def _fit(s: str, size: int, width: int) -> str:
    if theme.text_width(s, size) <= width:
        return s
    while s and theme.text_width(s + "…", size) > width:
        s = s[:-1]
    return s + "…"


def draw_panel(surf: pygame.Surface, top_left: tuple[int, int], acts: list[Activity],
               name_of: Callable[[str], str], tick: int, tpc: int, speaking: str | None = None) -> pygame.Rect | None:
    """The activity panel; returns the area it covers. The block of the officer who is speaking (`speaking`, an
    officer id) is lit, so the captain sees who is talking without a portrait on the screen."""
    if not acts:
        return None
    x, y = top_left
    rows: list[tuple[str, theme.Color, int, str, float | None]] = []     # text, colour, size, weight, gauge
    conn_row = None
    for a in acts:
        head = f"{name_of(a.officer_id).upper()}  ·  {ROLE_WORDS.get(a.role, a.role)}"
        if a.role == "conn":            # who has the bridge says so on its own card, not in a banner over the map
            head = f"{name_of(a.officer_id).upper()} HAS THE CONN"
            conn_row = len(rows)
        rows.append((head, theme.TEXT if speaking == a.officer_id else theme.CREW, 12, "semibold", None))
        fresh = (tick - a.since) < 2 * tpc
        col = theme.CAUTION if a.kind == "evade" else (theme.TEXT if fresh else theme.TEXT_DIM)
        rows.append((a.doing, col, 13, "regular", None))
        if a.progress or a.gauge is not None:
            rows.append((a.progress, theme.TEXT_DIM, 12, "regular", a.gauge))
    h = sum(size + 6 for _, _, size, _, _ in rows) + 12 + 6 * (len(acts) - 1)
    box = pygame.Rect(x, y, PANEL_W, h)
    theme.shadow(surf, box)
    gfx.draw.rect(surf, theme.BG_PANEL_HI, box, border_radius=4)
    gfx.draw.rect(surf, theme.dim(theme.CREW, 0.6), box, 1, border_radius=4)
    if speaking is not None and any(a.officer_id == speaking for a in acts):
        gfx.draw.rect(surf, theme.CREW, box, 2, border_radius=4)
    cy = y + 7
    for i, (s, col, size, weight, gauge) in enumerate(rows):
        if i and weight == "semibold":
            cy += 6
        tx = x + 10
        if gauge is not None:              # a long job's progress [E]: a bar, then what it means
            bar = pygame.Rect(tx, cy + 4, GAUGE_W, 6)
            theme.bar(surf, bar, gauge, theme.CREW, bg=theme.dim(theme.CREW, 0.22))
            tx = bar.right + 8
        right = x + PANEL_W - 10
        if i == conn_row:
            hint = theme.text(surf, TAKE_BACK, (right, cy + 1), theme.TEXT_FAINT, 11, anchor="topright")
            right = hint.left - 12
        theme.text(surf, _fit(s, size, right - tx), (tx, cy), col, size, weight=weight)
        cy += size + 6
    return box


def draw_intent(surf: pygame.Surface, cam: Camera, obs: Observation, ship: Ship | None, acts: list[Activity],
                name_of: Callable[[str], str]) -> None:
    """The helm's chosen course, the torpedoes it is dodging, and the weapons officer's aim."""
    if ship is None:
        return
    upw = obs.rules.units_per_warp
    for a in acts:
        if a.plan is not None:
            col = theme.CAUTION if a.kind == "evade" else theme.CREW
            r = math.radians(a.plan.course)
            reach = max(600.0, max(1.0, a.plan.warp) * upw * HELM_SECONDS)
            p0 = cam.to_screen(ship.x, ship.y)
            p1 = cam.to_screen(ship.x + math.sin(r) * reach, ship.y + math.cos(r) * reach)
            _dashed(surf, theme.dim(col, 0.9), p0, p1, 8, 5)
            _arrow_head(surf, col, p0, p1)
            theme.text(surf, name_of(a.officer_id), (p1[0] + 6, p1[1] - 8), col, 11, weight="medium")
            if a.kind == "evade":
                for t in incoming(obs, ship):
                    tr = math.radians(t.course)
                    q0 = cam.to_screen(t.x, t.y)
                    q1 = cam.to_screen(t.x + math.sin(tr) * t.speed * 2.0, t.y + math.cos(tr) * t.speed * 2.0)
                    _dashed(surf, theme.dim(theme.HOSTILE, 0.8), q0, q1, 4, 4)
                    gfx.draw.circle(surf, theme.HOSTILE, (int(q0[0]), int(q0[1])), 5, 1)
            continue
        if a.target is not None:
            c = obs.contact(a.target)
            if c is not None and c.visible and c.solution <= 0:   # [E] lit by our seeker: its own brackets show
                sx, sy = cam.to_screen(c.x, c.y)
                _brackets(surf, theme.CREW, (sx, sy), 20)
                what = a.role.split(" on ")[0].lower() if " on " in a.role else a.role.lower()
                # under her brackets, clear of the name and the state line beside her
                theme.text(surf, f"{name_of(a.officer_id)}: {what}", (sx, sy + 24), theme.CREW, 11, weight="medium",
                           anchor="midtop")
        if a.aim is not None:
            ax, ay, spread, tick = a.aim
            age = (obs.tick - tick) / obs.rules.ticks_per_cycle
            if 0 <= age < AIM_FADE:
                k = 1.0 - age / AIM_FADE
                sx, sy = cam.to_screen(ax, ay)
                rr = max(6.0, spread * cam.zoom)
                _dashed_circle(surf, theme.dim(theme.CREW, 0.4 + 0.6 * k), (sx, sy), rr)
                gfx.draw.line(surf, theme.dim(theme.CREW, k), (sx - 5, sy), (sx + 5, sy))
                gfx.draw.line(surf, theme.dim(theme.CREW, k), (sx, sy - 5), (sx, sy + 5))


def _brackets(surf: pygame.Surface, col: theme.Color, c: tuple[float, float], r: float) -> None:
    x, y = c
    k = r * 0.45
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        cx, cy = x + sx * r, y + sy * r
        gfx.draw.line(surf, col, (cx, cy), (cx - sx * k, cy), 2)
        gfx.draw.line(surf, col, (cx, cy), (cx, cy - sy * k), 2)


def _arrow_head(surf: pygame.Surface, col: theme.Color, a: tuple[float, float], b: tuple[float, float]) -> None:
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for d in (2.6, -2.6):
        gfx.draw.line(surf, col, b, (b[0] + math.cos(ang + d) * 9, b[1] + math.sin(ang + d) * 9), 2)


def _dashed(surf: pygame.Surface, col: theme.Color, a: tuple[float, float], b: tuple[float, float],
            on: float, off: float) -> None:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1:
        return
    ux, uy = dx / length, dy / length
    t = 0.0
    while t < length:
        e = min(length, t + on)
        gfx.draw.line(surf, col, (a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e), 2)
        t += on + off


def _dashed_circle(surf: pygame.Surface, col: theme.Color, c: tuple[float, float], r: float) -> None:
    n = max(16, min(96, int(r / 5)))
    for i in range(0, n, 2):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        gfx.draw.line(surf, col, (c[0] + math.cos(a0) * r, c[1] + math.sin(a0) * r),
                         (c[0] + math.cos(a1) * r, c[1] + math.sin(a1) * r), 1)


__all__ = ["draw_intent", "draw_panel"]
