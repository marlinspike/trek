"""A card's shadow is cut from one blurred square, so a card of a new size needs no blur of its own (ui/theme.py)."""

from __future__ import annotations

import pygame

from begin.ui import gfx, theme


def test_a_sliced_shadow_matches_a_blurred_one_at_both_densities() -> None:
    pygame.init()
    for s in (1.0, 2.0):
        gfx.set_scale(s)
        try:
            for w, h in ((420, 56), (611, 74), (300, 41)):
                a, b = theme._shadow(w, h, 6, s), theme._blurred_card(w, h, 6, s)
                size = pygame.Surface.get_size(a)
                assert size == pygame.Surface.get_size(b)
                for x in range(0, size[0], 5):
                    for y in range(0, size[1], 5):
                        assert pygame.Surface.get_at(a, (x, y))[3] == pygame.Surface.get_at(b, (x, y))[3]
        finally:
            gfx.set_scale(1.0)
