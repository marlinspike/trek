"""Officers' cards on the map keep off our ship, her target, the other ships and the scale bar (ui/card_place.py)."""

from __future__ import annotations

import pygame

from begin.ui.card_place import place, spots

AREA = pygame.Rect(0, 0, 1100, 700)
SIZE = (420, 56)


def test_a_card_sits_low_in_the_middle_when_nothing_is_there() -> None:
    assert place(SIZE, AREA, []) == spots(SIZE, AREA)[0]


def test_a_card_moves_off_our_ship() -> None:
    low = spots(SIZE, AREA)[0]
    box = place(SIZE, AREA, [low.center])
    assert not box.inflate(24, 24).collidepoint(low.center)


def test_a_card_keeps_off_other_ships_and_the_scale_bar_when_it_can() -> None:
    mid, right, left, top = spots(SIZE, AREA)
    box = place(SIZE, AREA, [], ships=[mid.center], avoid=[right])
    assert box == left
    scale = pygame.Rect(16, 674, 120, 14)
    assert place(SIZE, AREA, [], avoid=[scale]) == mid                    # the middle is already clear of it


def test_our_ship_outweighs_any_number_of_others() -> None:
    mid, right, left, top = spots(SIZE, AREA)
    crowd = [right.center, left.center, top.center, (top.x + 5, top.y + 5)]
    box = place(SIZE, AREA, [mid.center], ships=crowd)
    assert not box.inflate(24, 24).collidepoint(mid.center)
