"""The sky as seen from our ship: still at low warp, turns as we turn, streaks at high warp, a new sky after a run."""

from begin.ui.starfield import SKY_JUMP, SkyMotion


def fly(m: SkyMotion, warp: float, course: float, cycles: float, start: float, step: float = 0.05) -> float:
    t = start
    while t < start + cycles:
        t += step
        m.update(warp, course, t)
    return t


def test_the_stars_hardly_move_at_low_warp_and_rush_at_high_warp() -> None:
    slow, fast = SkyMotion(), SkyMotion()
    fly(slow, 1.0, 0.0, 10.0, 0.0)
    fly(fast, 9.0, 0.0, 10.0, 0.0)
    assert slow.travel < 0.01
    assert fast.travel > 20 * slow.travel
    assert slow.streak == 0.0 and fast.streak > 0.03


def test_the_sky_turns_with_our_course_and_holds_while_paused() -> None:
    m = SkyMotion()
    t = fly(m, 2.0, 0.0, 1.0, 0.0)
    t = fly(m, 2.0, 90.0, 3.0, t)
    assert abs(m.turn - 1.5708) < 0.01
    held = (m.turn, m.travel)
    m.update(2.0, 180.0, t)          # the clock has not moved: paused
    assert (m.turn, m.travel) == held


def test_a_run_at_warp_takes_us_to_a_different_sky_once() -> None:
    m = SkyMotion()
    t = fly(m, 9.0, 0.0, SKY_JUMP + 10.0, 0.0)
    assert m.sky == 1 and m.fade == 0.0
    t = fly(m, 9.0, 0.0, 20.0, t)
    assert m.sky == 1                 # one new sky a run
    t = fly(m, 1.0, 0.0, 10.0, t)
    fly(m, 9.0, 0.0, SKY_JUMP + 10.0, t)
    assert m.sky == 2
