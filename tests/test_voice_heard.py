"""Spoken words made ready for the console, and the words the engine listens for (voice/heard.py)."""

from __future__ import annotations

from begin.voice.heard import MAX_HINTS, ORDER_WORDS, as_typed, hints


def test_spoken_numbers_become_figures_only_where_the_console_wants_a_number() -> None:
    assert as_typed("Warp six") == "Warp 6"
    assert as_typed("War six") == "warp 6"
    assert as_typed("Mr. Sulu war 4") == "Mr. Sulu warp 4"
    assert as_typed("set course two seven zero") == "set course 270"
    assert as_typed("come to heading one eight zero") == "come to heading 180"
    assert as_typed("number one, red alert") == "number one, red alert"
    assert as_typed("warp 6") == "warp 6"
    assert as_typed("warfare two") == "warfare two"


def test_the_recognisers_own_spellings_are_put_right() -> None:
    assert as_typed("Number one you have the con") == "Number one you have the conn"
    assert as_typed("Mr. Zulu warp four") == "Mr. Sulu warp 4"
    assert as_typed("war is hell") == "war is hell"
    assert as_typed("hey Dan") == "hey Dan"                     # a mishearing is never guessed at


def test_names_come_first_then_the_bridges_words_within_the_helpers_limit() -> None:
    names = [f"Ship {i}" for i in range(30)]
    got = hints(["Enterprise", "Enterprise", *names])
    assert got[0] == "Enterprise" and len(got) == MAX_HINTS
    assert "hail them" in got and "come about" in got
    assert hints([])[: len(ORDER_WORDS)] == list(ORDER_WORDS)[:MAX_HINTS]
