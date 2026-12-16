"""A calm map in a busy fight: what is already on screen isn't said again over it."""

from __future__ import annotations

from begin.crew.hails import Comms, load_lines
from begin.ui import comms_view

from tests.test_hailing import _battle


def test_a_taunt_stays_on_the_chip_but_a_conversation_or_a_shaken_captain_opens_the_card(content) -> None:  # type: ignore[no-untyped-def]
    b, w, me, them = _battle(content, n=1)
    kl = them[0]
    comms = Comms(w, 0, None, lines=load_lines())
    ch = comms.channel(kl)
    ch.status, ch.mood = "open", "enraged"
    ch.add("them", "You fight like a coward.", w.tick)
    comms.focus = kl.id
    obs = w.observe(me.side)
    assert not comms_view.talking(comms, obs, 8.0)          # an unprompted taunt: the chip and the log
    ch.mood = "shaken"
    assert comms_view.talking(comms, obs, 8.0)              # she could be talked round: the card
    ch.mood = "enraged"
    ch.add("us", "Stand down.", w.tick)
    ch.add("them", "Never!", w.tick)
    assert comms_view.talking(comms, obs, 8.0)              # the captain is talking to her
    comms.pinned = True
    ch.lines.clear()
    assert comms_view.talking(comms, obs, 8.0)


def test_the_conns_running_orders_and_routine_steps_go_to_the_log_only() -> None:
    from begin.crew import chatter

    assert {"bridge_target", "bridge_torpedoes"} <= chatter.ASIDES
    assert "evade" in chatter.SPOKEN_CALLOUTS and "close" not in chatter.SPOKEN_CALLOUTS
