"""The method reference for screen writers, written from the code [E].

docs/protocol/methods.md lists every message a screen may send or will receive, with each method's own one-line
description, so it can't fall behind the server: tests/test_remote_outside.py checks the committed file against
this. Regenerate it with

    python -m begin.remote.reference > docs/protocol/methods.md
"""

from __future__ import annotations

from .methods import METHODS, UNSERVED
from .outside import OUTSIDE
from .schema import PROTOCOL_VERSION
from .voice import NOTICES as VOICE_NOTICES
from .voice import VOICE

# What the server sends, and the two methods the server answers itself (remote/server.py).
NOTICES: tuple[tuple[str, str], ...] = (
    ("server.hello", "{token, protocol, game, lockstep, step, battle, outside}: the first message on a connection"),
    ("battle.started", "{start, content, side, catalogue}: a battle has begun; its full picture follows"),
    ("battle.picture", "{tick, full} for a whole picture, or {tick, changes} against the last one sent"),
    ("battle.news", "{items}: the officers' words, sounds, printouts and each tick's events, in order"),
    ("battle.ended", "{why}: the screens left the battle; the menu services are there again"),
    ("server.bye", "{why}: the server is stopping"),
)
BUILT_IN: tuple[tuple[str, str], ...] = (
    ("screen.alive", "{}: nothing to say, but still here (real time: say something every few seconds)"),
    ("clock.step", "{seconds}: run the battle this far, 0 to 60 seconds (lockstep only); replies {tick, n}"),
)
ERRORS: tuple[tuple[int, str], ...] = (
    (-32700, "the body wasn't JSON"),
    (-32600, "not a JSON-RPC 2.0 request or notice"),
    (-32601, "no such method"),
    (-32602, "the params don't fit the method; the message says what does"),
    (-32603, "the method failed inside the game (a bug: the server's log has the trace)"),
    (-32001, "the method exists but can't be used now: no battle, no tour in hand, or clock.step in real time"),
)


def _row(name: str, doc: str, changes: bool = False) -> str:
    params, _, what = doc.partition(": ")
    if not what:
        params, what = "", doc
    params = params.replace("|", "\\|")             # a bar inside a table cell, even in code, ends the cell
    star = " \\*" if changes else ""
    return f"| `{name}`{star} | {f'`{params}`' if params else ''} | {what} |"


def _unserved() -> list[str]:
    """The members with no method of their own, grouped by where a screen finds them instead."""
    by: dict[str, list[str]] = {}
    for name, why in sorted(UNSERVED.items()):
        if why in METHODS:                            # a method above, under its group's name
            continue
        by.setdefault(why, []).append(f"`{name}`")
    return [f"| {', '.join(names)} | {why} |" for why, names in sorted(by.items(), key=lambda kv: -len(kv[1]))]


def methods_md() -> str:
    out = [
        "# Game server methods",
        "",
        f"Protocol version {PROTOCOL_VERSION}. Written by `python -m begin.remote.reference` from the server's own "
        "tables; don't edit by hand. README.md in this folder explains how a screen connects and what each "
        "kind of message is for; schema.json describes every value in a picture and in the news.",
        "",
        "## What the server sends",
        "",
        "| Notice | Params | When |",
        "| --- | --- | --- |",
        *(_row(n, d) for n, d in NOTICES),
        "",
        "## Answered by the server itself",
        "",
        "| Method | Params | What it does |",
        "| --- | --- | --- |",
        *(_row(n, d) for n, d in BUILT_IN),
        "",
        "## Voice: spoken orders and the officers' voices",
        "",
        "These work with or without a battle. The screen records the captain and plays Piper's lines; the server "
        "hears and speaks (remote/voice.py). It also answers `speak ...` and `voice ...` said at the console itself, "
        "with the notices below.",
        "",
        "| Method | Params | What it does |",
        "| --- | --- | --- |",
        *(_row(n, m.doc) for n, m in sorted(VOICE.items())),
        "",
        "| Notice | Params | When |",
        "| --- | --- | --- |",
        *(_row(n, d) for n, d in VOICE_NOTICES),
        "",
        "## Outside a battle: menus, settings, tours",
        "",
        "These work whenever the server was started from its menu (`server.hello` says `outside: true`).",
        "",
        "| Method | Params | What it does |",
        "| --- | --- | --- |",
        *(_row(n, s.doc) for n, s in sorted(OUTSIDE.items())),
        "",
        "## In a battle",
        "",
        "These need a battle under way. Those marked \\* change the game, so they go in the journal and a replay "
        "repeats them.",
        "",
        "| Method | Params | What it does |",
        "| --- | --- | --- |",
        *(_row(n, m.doc, m.changes) for n, m in sorted(METHODS.items())),
        "",
        "## Errors",
        "",
        "| Code | Meaning |",
        "| --- | --- |",
        *(f"| {c} | {w} |" for c, w in ERRORS),
        "",
        "## Session members with no method of their own",
        "",
        "The Pygame screen calls the session (session/interface.py) directly. Most members it uses are methods "
        "above under their group's name (`say` is `orders.say`); the rest are here, with where a screen finds "
        "them instead.",
        "",
        "| Session members | Where instead |",
        "| --- | --- |",
        *_unserved(),
        "",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    print(methods_md(), end="")
