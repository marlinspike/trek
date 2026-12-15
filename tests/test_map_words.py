"""The words under a contact's name, shared by the Pygame map and the feed (core/map_words.py)."""

from __future__ import annotations

from begin.core import map_words as w


def test_the_most_urgent_line_wins() -> None:
    hobbled = w.crippled((("ENGINES OUT", "alert"), ("BLIND", "caution")), 0)
    assert hobbled == w.Note("ENGINES OUT · BLIND", "alert", "semibold")
    assert w.contact_note(12.4, True, True, 0, None, 0, hobbled) == w.Note("FIRING SOLUTION · 12s", "solution",
                                                                           "semibold")
    assert w.contact_note(0, True, False, 9, None, 0, hobbled).words == "EXHAUST · rough fix"
    assert w.contact_note(0, False, False, 8.2, None, 0, hobbled) == w.Note("lost 8s", "faint", "regular")
    assert w.contact_note(0, False, True, 0, None, 0, hobbled) is hobbled
    assert w.contact_note(0, False, True, 0, None, 0, None) is None


def test_boarders_lead_and_caution_without_alert() -> None:
    assert w.crippled((("BLIND", "caution"),), 0) == w.Note("BLIND", "caution", "semibold")
    assert w.crippled((("ENGINES OUT", "alert"), ("BLIND", "caution")), 12) == w.Note(
        "OUR 12 ABOARD · ENGINES OUT", "crew", "semibold")
    assert w.crippled((), 0) is None


def test_a_borg_ship_says_when_she_wakes_and_what_her_hive_learned() -> None:
    assert w.hive(0.5, 0.1, 14.2, "", targeted=False) == "DORMANT · wakes in 14"
    assert w.hive(0.5, 0.1, 0, "", targeted=False) == ""
    assert w.hive(0.5, 0.1, 0, "shields 2", targeted=True) == (
        "adapted: phasers 50% · torpedoes 10%  ·  relay: shields 2")
    assert w.relay_words("shields2") == "shields 2" and w.relay_words(None) == ""
    awake = w.contact_note(0, False, True, 0, "", 0, None)
    assert awake is None
    assert w.contact_note(0, False, True, 0, "DORMANT · wakes in 3", 3, None) == w.Note(
        "DORMANT · wakes in 3", "hive", "medium")
