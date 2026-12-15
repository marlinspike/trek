"""The sounds written for the Godot screen are the very sounds the Pygame screen plays."""

from __future__ import annotations

import json
import wave
from pathlib import Path

from begin.sound import synth
from begin.tools import sounds


def _frames(path: Path) -> bytes:
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, synth.RATE)
        return w.readframes(w.getnframes())


def test_every_sound_version_and_far_copy_is_written_sample_for_sample(tmp_path: Path) -> None:
    sounds.write_all(tmp_path)
    for name in synth.SOUNDS:
        assert _frames(tmp_path / sounds.file_name(name)) == synth._samples(name, stereo=False)
        for variant in synth.VARIANTS.get(name, {}):
            assert _frames(tmp_path / sounds.file_name(name, variant)) == synth._samples(name, False, variant)
            if name in synth.FAR:
                far = _frames(tmp_path / sounds.file_name(name, variant, far=True))
                assert far == synth._samples(name, False, variant, far=True)
        assert (tmp_path / sounds.file_name(name, far=True)).exists() == (name in synth.FAR)


def test_the_rules_beside_them_come_from_the_game_s_tables(tmp_path: Path) -> None:
    sounds.write_all(tmp_path)
    rules = json.loads((tmp_path / "sounds.json").read_text(encoding="utf-8"))
    assert rules["min_gap"] == synth.MIN_GAP
    assert rules["far_level"] == synth.FAR_LEVEL
    assert set(rules["sounds"]) == set(synth.SOUNDS)
    assert set(rules["loud"]) <= set(synth.SOUNDS) and "hum" in rules["loops"]
