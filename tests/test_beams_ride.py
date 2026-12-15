"""Phaser shots ride on the ships that fire and take them [E]: Reuben, 2026-12-15, "as the ship moves, the
origin needs to move too"."""

import math

import pytest

from begin.sim.events import PhaserFired
from begin.ui.beams import Anchor
from begin.ui.effects import Effects


def test_an_anchor_keeps_its_place_on_the_ship_as_she_moves_and_turns() -> None:
    a = Anchor.of(1, (100.0, 200.0, 90.0), 160.0, 200.0)      # 60 ahead of a ship heading east
    assert a.along == pytest.approx(60.0) and a.right == pytest.approx(0.0, abs=1e-9)
    assert a.at((100.0, 200.0, 90.0)) == pytest.approx((160.0, 200.0))
    assert a.at((0.0, 0.0, 0.0)) == pytest.approx((0.0, 60.0))   # she turned north: still off her bow
    side = Anchor.of(1, (0.0, 0.0, 0.0), 25.0, 0.0)            # 25 to starboard of a ship heading north
    assert side.at((0.0, 0.0, 90.0)) == pytest.approx((0.0, -25.0))


def test_a_shot_leaves_her_bank_where_she_is_drawn_and_stays_on_her_target() -> None:
    poses = {1: (0.0, 0.0, 0.0), 2: (0.0, 1500.0, 180.0)}
    fx = Effects()
    fx.ingest([PhaserFired(0, 1, 0, (-5.0, -40.0), 0.0, 10.0, 2000.0, [2], (0.0, 1480.0))], 0, {1, 2}, {1},
              body_of=lambda sid: (poses[sid][0], poses[sid][1], 200.0) if sid in poses else None,
              pose_of=lambda sid: poses.get(sid) if sid is not None else None,
              mount_of=lambda sid, bank: (40.0, 10.0))                  # her bank: 40 forward, 10 to starboard
    b = fx.beams[0]
    poses[1] = (300.0, 50.0, 90.0)          # she has moved on and turned east
    poses[2] = (100.0, 1600.0, 180.0)
    fx.follow(lambda sid: poses.get(sid))
    assert (b.x0, b.y0) == pytest.approx((340.0, 40.0))     # 40 ahead (east), 10 to starboard (south)
    assert b.stop is not None and (b.stop.x, b.stop.y) == pytest.approx((100.0, 1600.0))
    assert math.hypot(b.x1 - 100.0, b.y1 - 1600.0) == pytest.approx(20.0)
    assert b.cone is not None and b.cone[0] == pytest.approx(90.0)   # the bank's cone turned with her
