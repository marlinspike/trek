"""The battle feed: a battle as plain data for a screen in another program (src/begin/remote/).

What is pinned here: values travel as plain data or are refused; a picture rebuilt from its changes is exact;
the picture carries only what the side's own sensors show; everything sent matches the committed schema; and
the schema can't change without the protocol's version going up.
"""

from __future__ import annotations

import json
import random
from enum import Enum
from pathlib import Path

import pytest

from begin.battle import start
from begin.content import default_content
from begin.presets import load_presets
from begin.remote import catalogue, feed, news
from begin.remote.changes import REMOVED, apply, diff
from begin.remote.schema import PROTOCOL_VERSION, digest, schema
from begin.remote.values import FeedError, plain
from begin.session.battle import BattleSession
from begin.sim.rules import DEFAULT_RULES

ROOT = Path(__file__).resolve().parents[1]

# The schema's fingerprint for each protocol version. A change to what the server sends changes the fingerprint:
# bump PROTOCOL_VERSION in remote/schema.py, add the new fingerprint here, and regenerate docs/protocol/schema.json
# (`python -m begin.remote.schema > docs/protocol/schema.json`).
DIGESTS = {1: "34a4cb190d5d7dc5", 2: "3e9c2c12cec1caa6", 3: "f3a443453278011b",   # 3: voice methods and notices
           4: "08738134b279c748",   # 4: each contact's map note and our boarders aboard her
           5: "c3b519b3be251724",   # 5: our ships' helm mode, the ship it is about, the range held, who has the conn
           6: "c5cb0ece193940f0",   # 6: our ships' map label and the lines under it; a note's `inline`
           7: "a20334fea6c86896",   # 7: the side panels' words (ShipFeed.panel, SystemFeed.state, SeenFeed.rows, tips, styles)
           8: "f0a44824f3fa36e3",   # 8: the map cards' words (SessionFeed.mission_words, counsel_goal, tactic), catalogue controls
           9: "804c184ddb0c1600",   # 9: the command wheel's slices and the aim groups in the catalogue; key macros settable
           10: "fc45239a1eb03aab"}            # 10: a sensor probe's stop point and how long it has left listening (nebula phase 2)


def _battle(preset: str, officers: bool = True) -> tuple[BattleSession, list[object]]:
    p = next(p for p in load_presets() if p.id == preset)
    s = BattleSession(start(default_content(), p.setup(), None), hidden={}, llm={}, career={})
    heard: list[object] = []
    s.subscribe(heard.append)
    s.paused = False
    if officers:
        s.say("number one, you have the conn")
    return s, heard


def _json(x: object) -> object:
    return json.loads(json.dumps(x, separators=(",", ":")))


# ------------------------------------------------------------------ values

class _Colour(str, Enum):
    RED = "red"


def test_plain_values_round_and_leave_out_unset_options() -> None:
    p = feed.Countdown(ship=3, x=1.23456, y=-0.0001, left=float("inf"), radius=2.000449)
    assert plain(p) == {"ship": 3, "x": 1.2, "y": 0.0, "left": None, "radius": 2.0}   # motion to a tenth
    assert plain(1.23456) == 1.235
    assert plain({1: {_Colour.RED}, "a": (1, 2)}) == {"1": ["red"], "a": [1, 2]}
    sys_ = feed.SystemFeed("s1", "shield", "Shield 1", 0, 1.0, True, False, (0.0, 0.0), up=True)
    out = plain(sys_)
    assert out["up"] is True and "charge" not in out and "lock" not in out


def test_plain_refuses_what_it_does_not_know() -> None:
    with pytest.raises(FeedError):
        plain(object())
    with pytest.raises(FeedError):
        plain({(1, 2): "tuple keys"})


# ------------------------------------------------------------------ changes

def _random_tree(rng: random.Random, depth: int = 0) -> object:
    if depth > 3 or rng.random() < 0.3:
        return rng.choice([rng.randint(0, 3), rng.random(), "x", None, [1, 2], True])
    return {str(rng.randint(0, 5)): _random_tree(rng, depth + 1) for _ in range(rng.randint(0, 4))}


def test_changes_rebuild_any_picture_exactly() -> None:
    rng = random.Random(7)
    for _ in range(2000):
        a, b = _random_tree(rng), _random_tree(rng)
        assert apply(a, _json(diff(a, b))) == b
    assert diff({"a": 1}, {"a": 1}) == {}
    assert diff({"a": 1, "b": 2}, {"a": 1}) == {REMOVED: ["b"]}


# ------------------------------------------------------------------ pictures of real battles

@pytest.mark.parametrize("preset", ["romulan-ambush", "fleet-action", "borg-cube"])
def test_a_battle_rebuilt_from_its_changes_is_exact(preset: str) -> None:
    s, _ = _battle(preset)
    sent = None
    screen = None
    ticks = 0
    while ticks < 120:
        if not s.update(0.1, 1.0):
            continue
        ticks += 1
        now = _json(feed.encode(feed.picture(s, ["status"])))
        if ticks % 3:                      # a slow screen: only every third picture goes out
            continue
        screen = now if sent is None else apply(screen, _json(diff(sent, now)))
        sent = now
        assert screen == now


def test_a_picture_shows_only_what_our_side_knows() -> None:
    s, _ = _battle("romulan-ambush")
    for _ in range(300):
        s.update(0.1, 1.0)
    obs = s.obs
    p = feed.picture(s)
    assert set(p.own) == {x.id for x in obs.own_ships(alive_only=False)}
    assert all(x.side == obs.side for x in p.own.values())
    assert set(p.contacts) == set(obs.contacts())
    assert all(c.view == obs.contact(sid) for sid, c in p.contacts.items())    # the sensor view, untouched
    assert set(p.ordnance) == {o.id for o in obs.ordnance()}


def test_the_changes_from_tick_to_tick_stay_small() -> None:
    s, _ = _battle("fleet-action")
    sent = None
    sizes = []
    ticks = 0
    while ticks < 200:
        if not s.update(0.1, 1.0):
            continue
        ticks += 1
        now = _json(feed.encode(feed.picture(s)))
        if sent is not None:
            sizes.append(len(json.dumps(diff(sent, now), separators=(",", ":"))))
        sent = now
    sizes.sort()
    assert sizes[len(sizes) // 2] < 4000, sizes[len(sizes) // 2]      # the pressure test's bar is 3 KB, with headroom
    assert sizes[-1] < 12000, sizes[-1]


# ------------------------------------------------------------------ the schema

def test_the_committed_schema_is_the_code_s() -> None:
    committed = json.loads((ROOT / "docs" / "protocol" / "schema.json").read_text(encoding="utf-8"))
    assert committed == _json(schema()), "regenerate: python -m begin.remote.schema > docs/protocol/schema.json"


def test_the_schema_changes_only_with_the_protocol_version() -> None:
    assert DIGESTS.get(PROTOCOL_VERSION) == digest(), (
        f"the protocol's shape changed (digest {digest()}): bump PROTOCOL_VERSION and pin the new digest")


def _validator(part: str):  # type: ignore[no-untyped-def]
    jsonschema = pytest.importorskip("jsonschema")
    root = _json(schema())
    assert isinstance(root, dict)
    return jsonschema.Draft202012Validator({**root, **root[part]})


def test_what_the_server_sends_matches_the_schema() -> None:
    pictures, newsv, cat = _validator("picture"), _validator("news"), _validator("catalogue")
    cat.validate(_json(catalogue.encode(catalogue.catalogue(default_content(), DEFAULT_RULES))))
    kinds = set()
    for preset in ("romulan-ambush", "borg-cube", "starbase-defense"):
        s, heard = _battle(preset)
        s.say("red alert")
        for i in range(160):
            if not s.update(0.1, 1.0):
                continue
            if i % 40 == 0:
                pictures.validate(_json(feed.encode(feed.picture(s, ["status", "damage"]))))
            for n in heard:
                d = _json(news.encode(n))   # type: ignore[arg-type]
                newsv.validate(d)
                kinds.add(d["kind"])         # type: ignore[index]
            heard.clear()
    assert {"Line", "Ticked"} <= kinds
    bad = _json(feed.encode(feed.picture(s)))
    bad["own"][next(iter(bad["own"]))]["x"] = "far away"         # type: ignore[index]
    assert not pictures.is_valid(bad), "the schema must catch a wrong value"


def test_news_with_a_kind_of_its_own_keeps_it_as_what() -> None:
    from begin.remote.news import encode, event
    from begin.session.news import Voice
    from begin.sim.events import OrdnanceDestroyed

    said = encode(Voice("Worf", "Target her?", kind="proposal"))
    assert said["kind"] == "Voice" and said["what"] == "proposal"
    gone = event(OrdnanceDestroyed(tick=3, x=1.0, y=2.0, kind="probe", by_ship=None))
    assert gone["kind"] == "OrdnanceDestroyed" and gone["what"] == "probe"
