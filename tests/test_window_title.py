"""The OS window title reads the same in the Pygame game and the Godot screen."""
from pathlib import Path

from begin.ui.present import CAPTION

WINDOW_TITLE = "Trek - Tactical Starship Simulation"


def test_pygame_window_title() -> None:
    assert CAPTION == WINDOW_TITLE


def test_godot_window_title() -> None:
    project = Path(__file__).resolve().parents[1] / "godot" / "project.godot"
    assert f'config/name="{WINDOW_TITLE}"' in project.read_text(encoding="utf-8")
