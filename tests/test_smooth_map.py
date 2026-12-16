"""The map moves smoothly: frames paced by the display, ships and gas placed to the device pixel, and a call to
or from an enemy captain drawn as wifi waves beside the caller, never taken for ordnance (Reuben 2026-12-16)."""

from __future__ import annotations

import math

import pygame
import pytest

from begin.ui import gfx
from begin.ui.app import TARGET_FPS, FramePacer
from begin.ui.comms_view import WAVE_ARCS, WAVE_BEAT, WAVE_CLEAR, wave_arcs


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


def test_the_waves_sit_beside_the_caller_and_light_up_inner_to_outer() -> None:
    arcs = wave_arcs(0.0)
    assert len(arcs) == WAVE_ARCS
    radii = [r for r, _ in arcs]
    assert radii == sorted(radii) and radii[0] == WAVE_CLEAR            # close to the ship, clear of her art
    brightest = [max(range(WAVE_ARCS), key=lambda k: wave_arcs(t)[k][1]) for t in (0.05, 0.35, 0.65)]
    assert brightest == sorted(brightest) and len(set(brightest)) == WAVE_ARCS   # the light runs outward
    assert [x for a in wave_arcs(0.1) for x in a] == pytest.approx([x for a in wave_arcs(0.1 + WAVE_BEAT) for x in a])
    assert all(0.0 < light <= 1.0 for _, light in wave_arcs(0.4))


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
        r = dst.phys_rect(pygame.FRect(2.5, 2.5, 3, 3))  # type: ignore[attr-defined]
        assert (r.x, r.y) == (5, 5)
    finally:
        gfx.set_scale(1.0)


def test_a_hazy_contacts_error_drifts_instead_of_jumping() -> None:
    from types import SimpleNamespace

    from begin.sim.systems.sensors import HAZE_DRIFT_CYCLES, _haze_offset

    w = SimpleNamespace(seed=7, tick=0, rules=SimpleNamespace(ticks_per_cycle=10))
    last = _haze_offset(w, 0, 3)  # type: ignore[arg-type]
    span = 10 * HAZE_DRIFT_CYCLES
    for t in range(1, span * 3):
        w.tick = t
        now = _haze_offset(w, 0, 3)  # type: ignore[arg-type]
        # unit-scale error, within the unit disc; a tick moves it at most a few hundredths
        assert math.hypot(*now) <= 1.0 + 1e-9
        assert math.hypot(now[0] - last[0], now[1] - last[1]) < 3.1 / span
        last = now


def test_a_ship_found_again_glides_from_where_her_guess_was_drawn() -> None:
    from types import SimpleNamespace

    from begin.ui.camera import Camera
    from begin.ui.tactical import FOUND_EASE, TacticalView

    pygame.init()
    view = TacticalView(Camera(pygame.Rect(0, 0, 800, 600)))
    lost = SimpleNamespace(contacts=lambda: {5: SimpleNamespace(id=5, visible=False)})
    found = SimpleNamespace(contacts=lambda: {5: SimpleNamespace(id=5, visible=True)})
    fix = (600.0, 0.0, 90.0)
    view._spot_found(lost, SimpleNamespace(ships={5: (0.0, 0.0, 90.0)}))  # type: ignore[arg-type]
    view._shown_at[5] = (0.0, 0.0)                                       # her guess, as drawn
    snap = SimpleNamespace(ships={5: fix})
    view._spot_found(found, snap)                                        # type: ignore[arg-type]
    slid = (300.0, 0.0, 90.0)                       # this tick's blend would still slide from her old guess
    assert view.ease(5, slid, fix, snap)[0] == pytest.approx(0.0)        # not on her fix at once, no slide  # type: ignore[arg-type]
    view.clock += FOUND_EASE / 2
    later = SimpleNamespace(ships={5: (620.0, 0.0, 90.0)})               # the next tick: her smooth path
    on = (610.0, 0.0, 90.0)
    assert 100.0 < view.ease(5, on, fix, later)[0] < 500.0               # on her way, riding that path  # type: ignore[arg-type]
    view.clock += FOUND_EASE
    assert view.ease(5, on, fix, later) == on                            # and ends on it, no slip back  # type: ignore[arg-type]
