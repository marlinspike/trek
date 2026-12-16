"""The parity board's moments become the same orders at the same cycles on both screens."""

from __future__ import annotations

import pytest

from begin.tools.parity import MOMENTS, Moment, battle_args, godot_script, pygame_console


def test_orders_land_at_the_same_cycles_on_both_screens() -> None:
    m = Moment("x", ("M1",), ("quick", "3"), 8.0, ((1.0, "arcs on"), (5.0, "fire phasers")))
    assert pygame_console(m) == "@1;arcs on;@4;fire phasers;@3"
    assert godot_script(m) == "0:run;1:arcs on;5:fire phasers"
    assert battle_args(m, godot=True) == ["--quick=3"]
    assert battle_args(m, godot=False) == ["--quick", "3"]


def test_every_moment_names_board_rows_and_a_unique_id() -> None:
    ids = [m.id for m in MOMENTS]
    assert len(ids) == len(set(ids))
    assert all(m.rows and m.at > 0 for m in MOMENTS)


def test_the_pygame_still_waits_for_the_cycle_not_the_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    """'@5' is five cycles of battle, however slowly they run (a check-in at 0.25x, a kill's slowed moment), so
    the Pygame still shows the cycle the Godot still, played in lockstep, shows."""
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    from begin.__main__ import _run_cycles
    from begin.battle import quick_battle
    from begin.ui.app import App

    app = App(size=(1280, 720), headless=True)
    scene = app.start_battle(quick_battle(app.content, 3))
    scene.speed = 0.25
    _run_cycles(scene, 5.0)
    assert scene.obs.tick == 50
