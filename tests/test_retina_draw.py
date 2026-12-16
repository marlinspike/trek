"""Every screen drawing call goes through gfx.draw, which knows the Retina canvas's scale. A raw pygame.draw on
the screen lands at half size and half position on a 2x display (Take stock's cards did, before this test)."""

from __future__ import annotations

import pathlib
import re

UI = pathlib.Path(__file__).resolve().parents[1] / "src" / "begin" / "ui"
OFFSCREEN_ONLY = {"gfx.py", "blast.py"}     # gfx is the layer itself; blast draws on its own sprite surfaces


def test_no_ui_module_draws_on_the_screen_with_raw_pygame_draw() -> None:
    raw = re.compile(r"\bpygame\.draw\.")
    bad = [f"{p.relative_to(UI)}:{i}" for p in sorted(UI.rglob("*.py")) if p.name not in OFFSCREEN_ONLY
           for i, line in enumerate(p.read_text().splitlines(), 1) if raw.search(line.split("#")[0])]
    assert bad == []
