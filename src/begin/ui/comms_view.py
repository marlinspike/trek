"""The comms card and the enemy captains' moods on the map [E].

When the captain hails a ship, or an enemy captain hails us, a card in the top
right of the map shows who is on the channel: their race's emblem, name, ship
and class, their mood as a coloured chip, our officers' read of their resolve,
fear and anger, and the last few words exchanged. Buttons under it make the
common demands in one click, or take a surrendered ship.

On the map, a channel being opened draws a pulse of rings travelling from our
ship to theirs; every enemy captain we have heard from wears a small mark by
their ship: a flame when enraged, a falling chevron when shaken, a wave when
wavering, a white flag once they have surrendered, an arrow while they leave.
Each mark has its own shape as well as its own colour, so they can be told
apart without colour. In a crowded fight the usual moods (rage, wavering,
calm) shrink to a small dot, except on the target and the captain on the
channel, so a fleet of angry Klingons doesn't bury the map in flames.
"""

from __future__ import annotations

import math
from functools import partial
from typing import TYPE_CHECKING, Callable

import pygame

from ..crew.hails import Channel, Comms, mood_label
from . import theme
from .camera import Camera
from .tour_art import wrap
from . import gfx

if TYPE_CHECKING:
    from ..sim.observation import Observation
    from .widgets import UI

Where = Callable[[int], 'tuple[float, float] | None']   # a ship's position as drawn this frame

CARD_W = 360
SHOW_CYCLES = 45.0          # a quiet channel stays on the card this long
WAVE_SECONDS = 2.4          # how long a caller's waves show after a channel opens
WAVE_ARCS = 3               # arcs beside the caller, like a wifi sign
WAVE_SPREAD = 0.6           # half the angle of each arc (radians)
WAVE_GAP = 6.0              # pixels between the arcs
WAVE_CLEAR = 32.0           # the first arc sits this far from the caller, clear of her art and shield ring
WAVE_BEAT = 1.2             # seconds for the arcs to light up, inner to outer, once

MOOD_COLOR: dict[str, theme.Color] = {
    "enraged": (238, 92, 70),
    "headlong": (255, 112, 64),
    "shaken": (236, 176, 70),
    "broken": (236, 150, 90),
    "wavering": (120, 176, 255),
    "calm": (150, 170, 196),
    "surrendered": (236, 240, 246),
    "withdrawing": (140, 200, 180),
    "unknown": (120, 136, 160),
}
FACTION_ACCENT: dict[str, theme.Color] = {
    "klingon": (214, 74, 60), "romulan": (70, 196, 150), "orion": (200, 110, 230), "federation": (90, 170, 255),
}
DEMANDS = (
    ("Demand surrender", "Lower your shields and prepare to be boarded. Your crew will be treated as prisoners of war."),
    ("Order them off", "Leave this sector now and we will hold our fire."),
)


def mood_color(mood: str) -> theme.Color:
    return MOOD_COLOR.get(mood, MOOD_COLOR["unknown"])


# ------------------------------------------------------------------ marks

def mood_mark(surf: pygame.Surface, mood: str, x: float, y: float, s: float = 7.0, t: float = 0.0) -> None:
    """A small mark for a captain's mood, centred on (x, y): its shape alone tells the moods apart."""
    col = mood_color(mood)
    if mood == "headlong":           # a flame running forward: blood up, coming straight in
        for k in (0.0, 0.55):
            ox = x - s * (1.2 + k)
            gfx.draw.lines(surf, col, False, [(ox - s * 0.35, y - s * 0.5), (ox, y), (ox - s * 0.35, y + s * 0.5)], 2)
        mood_mark(surf, "enraged", x + s * 0.2, y, s * 0.85, t * 1.6)
    elif mood == "enraged":          # a flame
        flick = 1.0 + 0.12 * math.sin(t * 9.0)
        pts = [(x, y - s * 1.3 * flick), (x + s * 0.8, y + s * 0.2), (x + s * 0.45, y + s), (x - s * 0.45, y + s),
               (x - s * 0.8, y + s * 0.2)]
        gfx.draw.polygon(surf, col, pts)
        gfx.draw.polygon(surf, (255, 214, 140), [(x, y - s * 0.3), (x + s * 0.35, y + s * 0.6), (x - s * 0.35, y + s * 0.6)])
    elif mood in ("shaken", "broken"):   # a falling chevron
        for k in (0.0, 0.7) if mood == "broken" else (0.0,):
            oy = y + k * s
            gfx.draw.lines(surf, col, False, [(x - s, oy - s * 0.5), (x, oy + s * 0.4), (x + s, oy - s * 0.5)], 3)
    elif mood == "wavering":          # a wave
        pts = [(x - s + i * s / 4, y + math.sin(i * 1.3 + t * 3.0) * s * 0.45) for i in range(9)]
        gfx.draw.lines(surf, col, False, pts, 2)
    elif mood == "surrendered":      # a white flag
        gfx.draw.line(surf, (200, 206, 216), (x - s * 0.7, y - s * 1.2), (x - s * 0.7, y + s * 1.1), 2)
        wave = math.sin(t * 4.0) * s * 0.15
        gfx.draw.polygon(surf, col, [(x - s * 0.6, y - s * 1.2), (x + s, y - s * 0.95 + wave), (x + s * 0.9, y - s * 0.2 + wave),
                                        (x - s * 0.6, y - s * 0.35)])
    elif mood == "withdrawing":      # an arrow away
        gfx.draw.line(surf, col, (x - s, y), (x + s * 0.6, y), 2)
        gfx.draw.polygon(surf, col, [(x + s, y), (x + s * 0.3, y - s * 0.6), (x + s * 0.3, y + s * 0.6)])
    else:                             # composed: a steady ring
        gfx.draw.circle(surf, col, (int(x), int(y)), int(s * 0.7), 2)


QUIET_MOODS = ("enraged", "wavering", "calm")    # a fight's usual moods: in a crowd, only a small dot
CROWD_MARKS = 3             # more marks than this on the map and the usual moods shrink to dots
MARK_HALO = 15              # pixels: half the size of a full mark's halo


def mood_marks(obs: Observation, cam: Camera, comms: Comms, clip: pygame.Rect,
               target_id: int | None = None, where: Where | None = None) -> list[tuple[float, float, str, bool]]:
    """Where the mood marks go: (x, y, mood, full). In a crowded fight the usual moods (rage, wavering, calm) shrink
    to a small dot, except on the target and the captain on the channel; a mood the captain can act on (shaken,
    broken, withdrawing, surrendered) always shows in full."""
    found: list[tuple[float, float, str, int]] = []
    for c in obs.contacts().values():
        if not c.visible or c.side == obs.side:
            continue
        ch = comms.channels.get(c.id)
        # a captain's mood shows in how they fight, so our officers can tell when it is strong; once we have
        # spoken with them we know them better
        mood = obs.demeanour(c.id) or (ch.mood if ch is not None else "")
        if not mood or mood in ("captured", "destroyed", "gone", "adrift", "unknown"):
            continue
        sx, sy = cam.to_screen(*_at(c.id, (c.x, c.y), where))
        if not clip.collidepoint(sx, sy):
            continue
        r = 18 + max(0.0, 40 * cam.zoom * 2.0)
        found.append((sx - r - 12, sy - r - 6, mood, c.id))
    crowd = len(found) > CROWD_MARKS
    return [(x, y, mood, not crowd or mood not in QUIET_MOODS or sid in (target_id, comms.focus))
            for x, y, mood, sid in found]


def _at(sid: int, latest: tuple[float, float], where: Where | None) -> tuple[float, float]:
    """Where a ship is drawn this frame (between sensor ticks), so a mark by her stays by her; else her latest."""
    p = where(sid) if where is not None else None
    return p if p is not None else latest


def mark_rects(marks: list[tuple[float, float, str, bool]]) -> list[pygame.Rect]:
    """The room each mood mark takes, so ships' names keep off them."""
    out = []
    for x, y, _, full in marks:
        if full:
            out.append(pygame.Rect(int(x - MARK_HALO), int(y - MARK_HALO), 2 * MARK_HALO, 2 * MARK_HALO))
        else:
            out.append(pygame.Rect(int(x + 4), int(y + 4), 8, 8))
    return out


def draw_map(surf: pygame.Surface, cam: Camera, obs: Observation, player_id: int | None, comms: Comms,
             now: float, clip: pygame.Rect, target_id: int | None = None, where: Where | None = None) -> None:
    """Mood marks by the enemy ships we have heard from, and the rings of a channel being opened."""
    old = surf.get_clip()
    surf.set_clip(clip)
    for mx, my, mood, full in mood_marks(obs, cam, comms, clip, target_id, where):
        if not full:
            gfx.draw.circle(surf, theme.dim(mood_color(mood), 0.8), (int(mx + 8), int(my + 8)), 3)
            continue
        halo = gfx.Surface((30, 30), pygame.SRCALPHA)
        gfx.draw.circle(halo, (*theme.BG, 170), (15, 15), 13)
        gfx.draw.circle(halo, (*mood_color(mood), 110), (15, 15), 13, 1)
        surf.blit(halo, (mx - 15, my - 15))
        mood_mark(surf, mood, mx, my, 6.0, now)
    # a call going out: wifi waves beside whoever is calling, facing who they call; ours keep sending while we
    # wait on an answer
    call = _call(obs, cam, player_id, comms, now, where)
    if call is not None:
        hail_marks(surf, *call)
    surf.set_clip(old)


def _call(obs: Observation, cam: Camera, player_id: int | None, comms: Comms, now: float,
          where: Where | None) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    """The call being made, if one shows on the map: (caller on screen, the ship called, seconds since it began)."""
    me = obs.own(player_id) if player_id is not None else None
    focus = comms.channels.get(comms.focus) if comms.focus is not None else None
    if me is None or focus is None:
        return None
    t = obs.contact(focus.ship_id)
    if t is None or not t.visible:
        return None
    age = now - comms.opened_at
    waiting = focus.status == "hailing"
    if not (waiting or age < WAVE_SECONDS):
        return None
    ours = waiting or (bool(focus.lines) and focus.lines[-1][0] == "us")
    a = cam.to_screen(*_at(me.id, (me.x, me.y), where))
    b = cam.to_screen(*_at(focus.ship_id, (t.x, t.y), where))
    return (a, b, age) if ours else (b, a, age)


def wave_room(obs: Observation, cam: Camera, player_id: int | None, comms: Comms, now: float,
              where: Where | None = None) -> list[pygame.Rect]:
    """The room a call's waves take, so ships' names keep off them."""
    call = _call(obs, cam, player_id, comms, now, where)
    if call is None:
        return []
    pts = _arc_points(call[0], call[1], WAVE_CLEAR + (WAVE_ARCS - 1) * WAVE_GAP)
    pts += _arc_points(call[0], call[1], WAVE_CLEAR)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [pygame.Rect(int(min(xs)) - 4, int(min(ys)) - 4, int(max(xs) - min(xs)) + 9, int(max(ys) - min(ys)) + 9)]


def _arc_points(caller: tuple[float, float], toward: tuple[float, float], r: float) -> list[tuple[float, float]]:
    ang = math.atan2(toward[1] - caller[1], toward[0] - caller[0])
    return [(caller[0] + r * math.cos(ang + WAVE_SPREAD * (j / 4 - 1)),
             caller[1] + r * math.sin(ang + WAVE_SPREAD * (j / 4 - 1))) for j in range(9)]


def wave_arcs(age: float) -> list[tuple[float, float]]:
    """The caller's waves `age` seconds into the call: (radius, light 0-1) of each arc, inner first. They light up
    one after another from the ship outward and fade, over and over, like a wifi sign sending."""
    out: list[tuple[float, float]] = []
    beat = (age % WAVE_BEAT) / WAVE_BEAT
    for k in range(WAVE_ARCS):
        since = (beat - k / (WAVE_ARCS + 1)) % 1.0             # time since this arc last lit, as a share of a beat
        out.append((WAVE_CLEAR + k * WAVE_GAP, 0.4 + 0.6 * max(0.0, 1.0 - since * 2.2)))
    return out


def hail_marks(surf: pygame.Surface, caller: tuple[float, float], toward: tuple[float, float], age: float) -> None:
    """A call going out: wifi waves just beside the ship sending it, facing the ship she is calling. Nothing is
    drawn across the map, and nothing that moves like a round in flight."""
    col = theme.HAIL
    for r, light in wave_arcs(age):
        pts = _arc_points(caller, toward, r)
        gfx.draw.lines(surf, theme.mix(theme.BG, theme.mix(col, (255, 255, 255), 0.2 * light), light), False, pts, 2)


# ------------------------------------------------------------------ the card

def emblem(surf: pygame.Surface, faction: str, cx: int, cy: int, r: int) -> None:
    """A plain geometric badge for the race (not any studio's insignia)."""
    acc = FACTION_ACCENT.get(faction, (160, 170, 190))
    gfx.draw.circle(surf, theme.mix(theme.BG, acc, 0.22), (cx, cy), r)
    gfx.draw.circle(surf, acc, (cx, cy), r, 2)
    k = r * 0.62
    if faction == "klingon":           # three blades
        for i in range(3):
            a = math.radians(90 + i * 120)
            tip = (cx + math.cos(a) * k, cy - math.sin(a) * k)
            l = (cx + math.cos(a + 2.6) * k * 0.35, cy - math.sin(a + 2.6) * k * 0.35)
            rr = (cx + math.cos(a - 2.6) * k * 0.35, cy - math.sin(a - 2.6) * k * 0.35)
            gfx.draw.polygon(surf, acc, [tip, l, (cx, cy), rr])
    elif faction == "romulan":         # spread wings
        gfx.draw.polygon(surf, acc, [(cx, cy - k * 0.2), (cx - k, cy - k * 0.6), (cx - k * 0.6, cy + k * 0.2),
                                        (cx, cy + k * 0.6), (cx + k * 0.6, cy + k * 0.2), (cx + k, cy - k * 0.6)])
    elif faction == "orion":           # a four-point star
        gfx.draw.polygon(surf, acc, [(cx, cy - k), (cx + k * 0.25, cy - k * 0.25), (cx + k, cy),
                                        (cx + k * 0.25, cy + k * 0.25), (cx, cy + k), (cx - k * 0.25, cy + k * 0.25),
                                        (cx - k, cy), (cx - k * 0.25, cy - k * 0.25)])
    else:                              # an arrowhead
        gfx.draw.polygon(surf, acc, [(cx, cy - k), (cx + k * 0.7, cy + k * 0.8), (cx, cy + k * 0.35),
                                        (cx - k * 0.7, cy + k * 0.8)])


def showing(comms: Comms, obs: Observation) -> Channel | None:
    ch = comms.channels.get(comms.focus) if comms.focus is not None else None
    if ch is None:
        return None
    quiet = (obs.tick - ch.tick) / obs.rules.ticks_per_cycle
    if ch.status == "hailing" or quiet < SHOW_CYCLES or comms.pinned:
        return ch
    return None


OPENINGS = ("shaken", "wavering", "broken", "surrendered")   # moods the captain could talk round, or has


def talking(comms: Comms, obs: Observation, fresh_cycles: float) -> bool:
    """The channel card opens in full when the captain brought it up, while our hail waits for an answer, and
    for a while after a fresh line that is the captain's business: the captain was talking to her, or she is
    shaken enough to be talked round. An unprompted taunt stays on the chip and in the log: it is not worth a
    quarter of the map."""
    ch = showing(comms, obs)
    if ch is None:
        return False
    if comms.pinned or ch.status == "hailing":
        return True
    quiet = (obs.tick - ch.tick) / obs.rules.ticks_per_cycle
    if quiet >= fresh_cycles:
        return False
    return ch.mood in OPENINGS or any(who == "us" for who, _ in ch.lines[-3:])


def draw_chip(surf: pygame.Surface, top_right: tuple[int, int], obs: Observation, comms: Comms, ui: UI,
              now: float) -> pygame.Rect | None:
    """The comms card folded to one line while another card has the map: who is on the channel and their mood.
    Click it to bring the card back. Returns the area it covers."""
    ch = showing(comms, obs)
    if ch is None:
        return None
    mood = "surrendered" if obs.fate(ch.ship_id) == "surrendered" else ch.mood
    name = f"{ch.title} {ch.captain}" if ch.captain and ch.captain != "unknown" else ch.title
    label = mood_label(mood).upper()
    box = pygame.Rect(top_right[0] - CARD_W, top_right[1], CARD_W, 26)
    theme.shadow(surf, box, 4)
    gfx.draw.rect(surf, theme.BG_PANEL_HI, box, border_radius=6)
    gfx.draw.rect(surf, theme.dim(FACTION_ACCENT.get(ch.faction, theme.HAIL), 0.6), box, 1, border_radius=6)
    gfx.draw.circle(surf, theme.HAIL if ch.status != "closed" else theme.TEXT_FAINT, (box.x + 14, box.centery), 3)
    lw = theme.text_width(label, 10, weight="semibold")
    room = box.width - 40 - lw - 28
    theme.text(surf, theme.fit(f"{name}  ·  {ch.ship}", 12, room), (box.x + 24, box.y + 5), theme.TEXT_DIM, 12)
    mood_mark(surf, mood, box.right - lw - 22, box.centery, 4.0, now)
    theme.text(surf, label, (box.right - 12, box.y + 7), mood_color(mood), 10, weight="semibold", anchor="topright")
    ui.add(box, partial(comms.show, ch.ship_id), "Bring up the comms card")
    return box


def draw_card(surf: pygame.Surface, top_right: tuple[int, int], obs: Observation, player_id: int | None,
              comms: Comms, ui: UI, now: float, run: Callable[[str], None]) -> pygame.Rect | None:
    """The comms card; returns the area it covers."""
    ch = showing(comms, obs)
    if ch is None:
        return None
    fate = obs.fate(ch.ship_id)
    ship_name = obs.name_of(ch.ship_id)
    if ship_name.startswith("#"):
        ship_name = ch.ship
    alive = fate == "alive"
    me = obs.own(player_id) if player_id is not None else None
    mood = "surrendered" if fate == "surrendered" else ch.mood
    acc = FACTION_ACCENT.get(ch.faction, theme.HAIL)
    x0, y0 = top_right[0] - CARD_W, top_right[1]
    pad = 12
    inner = CARD_W - 2 * pad
    # what goes in it, to size it first
    talk: list[tuple[str, theme.Color, str]] = []
    for who, text in ch.lines[-3:]:
        if who == "us":
            talk.extend((ln, theme.FRIEND, "regular") for ln in wrap(f"You: {text}", 12, inner))
        elif who == "them":
            talk.extend((ln, theme.HAIL, "regular") for ln in wrap(f"{ch.captain}: {text}", 12, inner))
        else:
            talk.extend((ln, theme.TEXT_DIM, "regular") for ln in wrap(text, 12, inner))
    talk = talk[-7:]
    live = fate in ("alive", "surrendered")
    buttons = live and me is not None and me.alive
    h = 26 + 54 + 8 + (3 * 16 + 6 if alive else 0) + len(talk) * 16 + 8 + (30 if buttons else 0) + 6
    box = pygame.Rect(x0, y0, CARD_W, h)
    pulse = 0.5 + 0.5 * math.sin(now * math.tau / 1.6)
    theme.shadow(surf, box, 6)
    gfx.draw.rect(surf, theme.BG_PANEL_HI, box, border_radius=6)
    edge = theme.mix(theme.dim(acc, 0.7), theme.HAIL, 0.5 * pulse) if ch.status == "hailing" else theme.dim(acc, 0.7)
    gfx.draw.rect(surf, edge, box, 1, border_radius=6)
    gfx.draw.line(surf, acc, (box.x + 10, box.y + 1), (box.x + 46, box.y + 1), 2)
    # header: channel state, with a live dot
    state = {"hailing": "HAILING…", "open": "CHANNEL OPEN", "closed": "CHANNEL CLOSED"}.get(ch.status, ch.status.upper())
    dot = theme.HAIL if ch.status != "closed" else theme.TEXT_FAINT
    if ch.status == "hailing":
        dot = theme.mix(theme.BG, theme.HAIL, 0.4 + 0.6 * pulse)
    gfx.draw.circle(surf, dot, (box.x + pad + 4, box.y + 13), 4)
    theme.text(surf, state, (box.x + pad + 14, box.y + 6), theme.TEXT_DIM, 11, "display", weight="medium")
    others = [c for c in comms.visible() if c.ship_id != ch.ship_id][:3]
    cx = box.right - 30
    close = pygame.Rect(box.right - 24, box.y + 4, 18, 18)
    theme.text(surf, "×", close.center, theme.TEXT_DIM, 15, anchor="center")
    ui.add(close, comms.dismiss, "Close the comms card (it comes back when someone hails)")
    for o in reversed(others):           # other channels: click a chip to bring it up
        w = theme.text_width(o.ship, 10) + 22
        chip = pygame.Rect(cx - w, box.y + 5, w, 16)
        cx -= w + 4
        if chip.x < box.x + 120:
            break
        gfx.draw.rect(surf, theme.BG_INPUT, chip, border_radius=8)
        gfx.draw.rect(surf, theme.dim(mood_color(o.mood), 0.8), chip, 1, border_radius=8)
        gfx.draw.circle(surf, mood_color(o.mood), (chip.x + 8, chip.centery), 3)
        theme.text(surf, o.ship, (chip.x + 14, chip.y + 2), theme.TEXT_DIM, 10)
        ui.add(chip, partial(comms.show, o.ship_id), f"{o.title} {o.captain} ({o.ship}): {mood_label(o.mood)}")
    y = box.y + 26
    # who: emblem, name, ship and class, and the mood chip
    emblem(surf, ch.faction, box.x + pad + 22, y + 24, 22)
    nx = box.x + pad + 54
    name = f"{ch.title} {ch.captain}" if ch.captain and ch.captain != "unknown" else ch.title
    theme.text(surf, name, (nx, y + 2), theme.TEXT, 17, "display", weight="medium")
    theme.text(surf, f"{ch.ship}  ·  {ch.cls_name}", (nx, y + 25), theme.TEXT_DIM, 12)
    label = mood_label(mood).upper()
    mcol = mood_color(mood)
    cw = theme.text_width(label, 10, weight="semibold") + 30
    chip = pygame.Rect(box.right - pad - cw, y + 2, cw, 20)
    gfx.draw.rect(surf, theme.mix(theme.BG, mcol, 0.2), chip, border_radius=10)
    gfx.draw.rect(surf, mcol, chip, 1, border_radius=10)
    mood_mark(surf, mood, chip.x + 11, chip.centery, 5.0, now)
    theme.text(surf, label, (chip.x + 21, chip.y + 4), mcol, 10, weight="semibold")
    y += 54 + 8
    # our read of them: resolve, fear, anger
    r = obs.read_captain(ch.ship_id, me.id) if alive and me is not None else None
    if r is not None:
        for what, v, col, tip in (
                ("Resolve", r.resolve, (150, 170, 220), "How hard they are to talk round. Every loss they watch wears it down."),
                ("Fear", r.fear, MOOD_COLOR["shaken"], "Their losses, damage, crew morale and the odds. Fear makes them yield."),
                ("Anger", r.anger, MOOD_COLOR["enraged"], "Anger makes them fight on and refuse terms. It cools with time.")):
            theme.text(surf, what, (box.x + pad, y), theme.TEXT_DIM, 11)
            bar = pygame.Rect(box.x + pad + 62, y + 4, inner - 62, 7)
            theme.bar(surf, bar, v, col)
            ui.add(pygame.Rect(box.x + pad, y, inner, 15), lambda: None, f"{what}: {tip} (our officers' read)")
            y += 16
        y += 6
    for line, col, weight in talk:
        theme.text(surf, line, (box.x + pad, y), col, 12, weight=weight)
        y += 16
    y += 8
    if buttons:
        say_w = 62
        bw = (inner - say_w - 12) // 2
        if fate == "surrendered":
            ui.button(surf, pygame.Rect(box.x + pad, y, inner, 24), f"Board and take the {ship_name}",
                      lambda: run(f"capture {ship_name}"),
                      "Your officer closes, lowers our facing shield and beams a party across. Her crew don't "
                      "resist: they become prisoners of war.", accent=theme.CREW)
        else:
            for i, (label_, words) in enumerate(DEMANDS):
                ui.button(surf, pygame.Rect(box.x + pad + i * (bw + 6), y, bw, 24), label_,
                          partial(run, f"hail #{ch.ship_id} {words}"), f'Say: "{words}"', accent=theme.HAIL, size=11)
            ui.button(surf, pygame.Rect(box.right - pad - say_w, y, say_w, 24), "Say…",
                      lambda: run(f"\0type:hail {ship_name} "), "Type your own words to this captain", accent=theme.HAIL,
                      size=11)
    return box


__all__ = ["draw_card", "draw_chip", "talking", "draw_map", "emblem", "mark_rects", "mood_color", "mood_mark", "mood_marks", "showing"]
