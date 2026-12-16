"""The map moves smoothly: frames paced by the display, ships and gas placed to the device pixel, and a call to
or from an enemy captain drawn as a brief wave that can't be taken for ordnance (Reuben 2026-12-16)."""

from __future__ import annotations

import pygame
import pytest

from begin.ui import gfx
from begin.ui.app import TARGET_FPS, FramePacer
from begin.ui.comms_view import WAVE_ARCS, WAVE_CLEAR, WAVE_TRAVEL, wave_arcs


def test_display_paced_frames_are_timed_by_the_clock_not_rounded_to_milliseconds() -> None:
    p = FramePacer(True)
    t = 10.0
    p.next(t)
    for _ in range(5):
        t += 1 / 60
        assert p.next(t) == pytest.approx(1 / 60)
    assert p.by_display


def test_frames_far_quicker_than_any_display_mean_vsync_is_off() -> None:
    p = FramePacer(True)
    t = 0.0
    for _ in range(FramePacer.TELL + 2):
        t += 0.1 / TARGET_FPS
        p.next(t)
    assert not p.by_display                                  # back to sleeping between frames


def test_a_long_stall_moves_the_battle_on_at_most_a_tenth_of_a_second() -> None:
    p = FramePacer(False)
    p.next(0.0)
    assert p.next(2.0) == 0.1


def test_the_wave_runs_once_from_caller_to_listener_clear_of_both_ships() -> None:
    a, b = (0.0, 0.0), (300.0, 0.0)
    assert wave_arcs(a, b, 0.0)                                       # it starts as the call goes out
    xs = [max(x for x, _, _, _ in wave_arcs(a, b, t)) for t in (0.2, 0.7, 1.2)]
    assert xs == sorted(xs)                                           # and travels toward the listener
    for t in (0.05, 0.5, 1.0, WAVE_TRAVEL):
        for x, _, _, fade in wave_arcs(a, b, t):
            assert WAVE_CLEAR - 1e-6 <= x <= 300 - WAVE_CLEAR + 1e-6 and 0.0 <= fade <= 1.0
    assert len(wave_arcs(a, b, WAVE_TRAVEL * 0.9)) == WAVE_ARCS
    assert wave_arcs(a, b, WAVE_TRAVEL + 1.0) == []                   # once, not looping
    assert wave_arcs(a, (40.0, 0.0), 0.5) == []                       # ships side by side: no room, no wave


def test_the_front_arc_is_the_widest() -> None:
    arcs = wave_arcs((0.0, 0.0), (400.0, 0.0), 1.0)
    front = max(arcs, key=lambda a: a[0])
    assert front[2] == max(r for _, _, r, _ in arcs)


def test_on_retina_a_blit_lands_on_the_nearest_device_pixel() -> None:
    pygame.init()
    gfx.set_scale(2.0)
    try:
        dst = gfx.Surface((20, 20))
        dot = gfx.Surface((1, 1))
        dot.fill((255, 255, 255))
        dst.fill((0, 0, 0))
        dst.blit(dot, (5.5, 5.0))                                     # half a point: one device pixel over
        assert pygame.Surface.get_at(dst, (11, 10))[:3] == (255, 255, 255)
        assert pygame.Surface.get_at(dst, (10, 10))[:3] == (0, 0, 0)
        r = dst.phys_rect(pygame.FRect(2.5, 2.5, 3, 3))
        assert (r.x, r.y) == (5, 5)
    finally:
        gfx.set_scale(1.0)
