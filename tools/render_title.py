"""Bake the game's title lettering for the Godot title screen: `python tools/render_title.py`.

The Pygame main menu draws "BEGIN : TREK" with `theme.title_art` (gold metal, a bevelled top edge, a dark outline
and a warm glow) at TITLE_SIZE pixels. The Godot screen shows the same art from `assets/title.png`, baked here at
twice that size so it stays sharp on a Retina display; Godot draws it at half size (godot/scenes/title.gd).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pygame  # noqa: E402

from begin.ui import theme  # noqa: E402
from begin.ui.menu_scene import TITLE, TITLE_SIZE  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "src" / "begin" / "assets" / "title.png"
SHARP = 2                 # baked at this many times the menu's size


def main() -> None:
    pygame.init()
    pygame.display.set_mode((8, 8))
    art = theme.title_art(TITLE, TITLE_SIZE * SHARP)
    pygame.image.save(art, str(OUT))
    print("wrote", OUT.name, art.get_size(), "margin", TITLE_SIZE * SHARP // 3)


if __name__ == "__main__":
    main()
