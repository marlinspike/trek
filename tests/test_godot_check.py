"""The Godot parity check compares pictures by value, as Godot reads them (every JSON number a float)."""

from __future__ import annotations

from begin.tools.godot_check import first_difference


def test_numbers_compare_by_value_and_nothing_else_is_loose() -> None:
    assert first_difference({"tick": 3, "x": [1, 2.5]}, {"tick": 3.0, "x": [1.0, 2.5]}) is None
    assert first_difference({"alive": True}, {"alive": 1.0}) is not None          # a flag is not a number
    assert first_difference({"a": None}, {"a": 0.0}) is not None
    assert first_difference({"x": 1.0}, {"x": 1.0000001}) == "/x: 1.0 in Python, 1.0000001 in Godot"


def test_it_names_the_first_place_they_differ() -> None:
    assert first_difference({"own": {"1": {"x": 1}}}, {"own": {"1": {}}}) == "/own/1/x: only in Python"
    assert first_difference({"gone": [1]}, {"gone": [1, 2]}) == "/gone: 1 items in Python, 2 in Godot"
