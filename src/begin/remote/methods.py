"""What a screen may ask of the game server and tell it, by name [E].

The session's roles (session/interface.py: clock, orders, crew, channels, display) become method groups with the
same names. A screen calls `orders.fire_phasers` where the Pygame screen calls `session.fire_phasers`; orders
travel in the session's own wire format (session/wire.py). Values a screen only reads (the alert condition, a
waiting proposal, the officers' activity) ride in the picture instead (remote/feed.py).

Each method is a `Method`: its handler, and whether it changes the game. Those that do go in the server's journal,
so a battle can be replayed. Any method may be sent as a request (with an id, for a reply) or as a notice.

`UNSERVED` names each member of the session's roles that has no method here, and why; tests/test_remote_server.py
holds the two lists to the roles, so a member added to the session can't be forgotten.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..console.complete import Completer
from ..console.debrief_words import debrief_words, starfleet_words
from ..help.docs import Topic, library
from ..help.markdown import parse
from ..help.page import page_text
from ..console.pointing import points, resolve_pointing
from ..console.readback import readback
from ..session.interface import Session
from ..session.wire import WireError, decode, encode
from . import feed
from .values import JSON, plain

SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0)     # the battle speeds the Pygame screen offers
MAX_WATCHED = 8                         # live displays one screen may keep open


class ParamError(ValueError):
    """The params don't fit the method (JSON-RPC's "invalid params")."""


@dataclass
class Desk:
    """What the server keeps for one screen: what it watches and what it was last shown."""

    side: int
    watching: tuple[str, ...] = ()           # live displays the screen keeps open
    sent: JSON = None                        # the last picture sent, the base of the next changes
    behind: bool = False                     # a picture was skipped: send one as soon as the screen catches up
    completer: Completer = field(default_factory=Completer)
    plans: list[Any] = field(default_factory=list)    # the counsel last sent, so `crew.follow` can name one
    tactics: list[Any] = field(default_factory=list)  # the tactics taking stock last sent, so `crew.tactic` can name one
    check: Any = None                                 # the officer's check-in last sent, so `crew.answer_check` can follow it


Handler = Callable[[Session, Desk, dict[str, Any]], JSON]


@dataclass(frozen=True)
class Method:
    handler: Handler
    changes: bool       # it changes the game, so it is journaled
    doc: str


# ------------------------------------------------------------------ params

_REQUIRED = object()


def _get(p: dict[str, Any], name: str, kind: type | tuple[type, ...], default: Any = _REQUIRED) -> Any:
    if name not in p or p[name] is None:
        if default is _REQUIRED:
            raise ParamError(f"'{name}' is required")
        return default
    v = p[name]
    kinds = kind if isinstance(kind, tuple) else (kind,)
    if isinstance(v, bool) and bool not in kinds:
        raise ParamError(f"'{name}' must be {_names(kinds)}")
    if float in kinds and isinstance(v, int):
        return float(v)
    if not isinstance(v, kinds):
        raise ParamError(f"'{name}' must be {_names(kinds)}")
    return v


def _ints(p: dict[str, Any], name: str) -> tuple[int, ...] | None:
    v = p.get(name)
    if v is None:
        return None
    if not isinstance(v, list) or not all(isinstance(x, int) and not isinstance(x, bool) for x in v):
        raise ParamError(f"'{name}' must be a list of whole numbers, or null")
    return tuple(v)


def _names(kinds: tuple[type, ...]) -> str:
    words = {str: "text", int: "a whole number", float: "a number", bool: "true or false", list: "a list",
             dict: "an object"}
    return " or ".join(words.get(k, k.__name__) for k in kinds)


def _only(p: dict[str, Any], *names: str) -> None:
    extra = set(p) - set(names)
    if extra:
        raise ParamError(f"unknown {', '.join(sorted(map(repr, extra)))}")


# ------------------------------------------------------------------ clock

def _clock_set(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "paused", "speed")
    paused = _get(p, "paused", bool, None)
    speed = _get(p, "speed", float, None)
    if speed is not None and speed not in SPEEDS:
        raise ParamError(f"'speed' must be one of {', '.join(map(str, SPEEDS))}")
    if paused is not None:
        s.paused = paused
    if speed is not None:
        s.speed = speed
    return None


# ------------------------------------------------------------------ orders

def _pointed(s: Session, p: dict[str, Any]) -> str:
    """The typed line with "him", "that one" and the like read as the ship under the mouse [E] (console/pointing.py)."""
    text: str = _get(p, "text", str)
    sid: int | None = _get(p, "pointing", int, None)
    if sid is None or not points(text):
        return text
    return resolve_pointing(text, s.ship_name(sid))


def _say(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "text", "pointing")
    s.say(_pointed(s, p))
    return None


def _submit(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "order")
    try:
        cmd = decode(_get(p, "order", dict))
    except WireError as e:
        raise ParamError(str(e)) from None
    return s.submit(cmd)


def _fire_phasers(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "banks")
    s.fire_phasers(_ints(p, "banks"))
    return None


def _fire_torpedoes(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "tubes")
    s.fire_torpedoes(_ints(p, "tubes"))
    return None


def _launch_probe(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p)
    s.launch_probe()
    return None


def _toggle_reserve(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "bank")
    s.toggle_reserve(_get(p, "bank", int))
    return None


def _order_ally(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "ally", "order", "target", "value")
    s.order_ally(_get(p, "ally", int), _get(p, "order", str), _get(p, "target", int, None),
                 _get(p, "value", float, None))
    return None


def _take_command(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "ship")
    s.take_command(_get(p, "ship", int))
    return None


def _accept(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "choice")
    return s.accept_proposal(_get(p, "choice", int, 0))


def _belay(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p)
    return s.belay_proposal()


def _style_check(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "order", "why")
    raw = p.get("order")
    try:
        cmd = decode(raw) if raw is not None else None
    except WireError as e:
        raise ParamError(str(e)) from None
    s.style_check(cmd, _get(p, "why", str, None))
    return None


def _preview(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "text", "pointing")
    res = s.preview(_pointed(s, p))
    if res is None:
        return None
    # `readback` is the line as the Pygame console previews it: the first three orders in words
    words = " ".join(readback(c, s.ship_name) for c in res.commands[:3])
    return {"orders": [encode(c) for c in res.commands], "actions": plain(res.actions), "info": list(res.info),
            "display": list(res.display), "error": res.error, "echo": res.echo, "readback": words}


def _understood(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "line")
    return s.understood(_get(p, "line", str))


def _complete(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """Tab in the console, as the Pygame screen does it (ui/battle/bridge.py complete_console)."""
    _only(p, "line")
    obs = s.obs
    names = [x.name for x in obs.own_ships()]
    names += [c.label.split(" (")[0] for c in obs.contacts().values() if c.identified]
    officers = [o.name.split()[0] for o in s.officers().values()]
    line = d.completer.complete(_get(p, "line", str), names, officers, list(s.named_orders()))
    return {"line": line, "options": list(d.completer.options), "index": d.completer.index}


# ------------------------------------------------------------------ crew

def _counsel(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "force")
    d.plans = list(s.counsel(_get(p, "force", bool, False)))
    return [plain(x) | {"lines": x.lines} for x in d.plans]


def _follow(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "plan", "lines")
    i = _get(p, "plan", int)
    if not 0 <= i < len(d.plans):
        raise ParamError("'plan' must be the number of one of the plans crew.counsel last sent")
    lines = p.get("lines")
    if lines is not None and not (isinstance(lines, list) and all(isinstance(x, str) for x in lines)):
        raise ParamError("'lines' must be a list of text, or null")
    s.follow(d.plans[i], lines)
    return None


def _stock(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """Taking stock (crew/stock.py): the fight read at a glance, with the officers' first tactics; null when there
    is nothing to read (no fight, or it is over)."""
    _only(p)
    st = s.stock()
    d.tactics = list(st.tactics) if st is not None else []
    if st is None:
        return None
    return plain(st) | {"share": st.share, "tactics": [plain(x) | {"lines": x.lines} for x in st.tactics]}


def _tactic(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "tactic")
    i = _get(p, "tactic", int)
    if not 0 <= i < len(d.tactics):
        raise ParamError("'tactic' must be the number of one of the tactics crew.stock last sent")
    s.adopt(d.tactics[i])          # run it and keep it: its strip shows how it goes, its officer reports
    return None


def _tactic_check(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """The chosen tactic's officer reports, once, when its time is up (null until then)."""
    _only(p)
    c = s.tactic_check()
    if c is None:
        return None
    d.check = c
    return plain(c) | {"next": plain(c.next) | {"lines": c.next.lines} if c.next is not None else None}


def _answer_check(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """The captain's answer to a check-in: "next" (the officer's suggestion), "keep" (carry on), or "stock" (carry
    on; the screen takes stock)."""
    _only(p, "how")
    how = _get(p, "how", str)
    if how not in ("next", "keep", "stock"):
        raise ParamError("'how' must be next, keep or stock")
    c, d.check = d.check, None
    if how == "next" and c is not None and c.next is not None:
        s.adopt(c.next)
    else:
        s.tactic_keep()
    return None


def _counsel_order(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "words")
    s.counsel_order(_get(p, "words", str, None))
    return None


# ------------------------------------------------------------------ channels

def _hail(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "target", "words")
    s.hail(_get(p, "target", int, None), _get(p, "words", str))
    return None


def _open_channel(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "ship")
    s.open_channel(_get(p, "ship", int))
    return None


def _ally_report(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "ship")
    s.ally_report(_get(p, "ship", int))
    return None


def _show(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "ship")
    s.comms.show(_get(p, "ship", int))
    return None


def _dismiss(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p)
    s.comms.dismiss()
    return None


# ------------------------------------------------------------------ display

def _display_set(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "chart_auto", "captain_typing", "busy_elsewhere")
    for name in ("chart_auto", "captain_typing", "busy_elsewhere"):
        v = _get(p, name, bool, None)
        if v is not None:
            setattr(s, name, v)
    return None


def _bridge(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """`hud bridge quiet`, `hud wheel off`...: the bridge's own settings (session/prefs.py), as the Pygame screen
    changes them; the screen keeps them in Settings (settings.set {values: {bridge}})."""
    _only(p, "key", "value")
    key, value = p.get("key"), p.get("value")
    if key is not None and (not isinstance(key, str) or not isinstance(value, str)):
        raise ParamError("'key' and 'value' must be words, as in 'hud wheel off'")
    prefs = s.prefs
    changed = key is not None and prefs.setting(key, value)
    return {"changed": changed, "prefs": prefs.to_dict(),
            "words": prefs.describe() + " 'hud bridge full|quiet|classic' sets them all."}


def _watch(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "displays")
    v = p.get("displays")
    if (not isinstance(v, list) or len(v) > MAX_WATCHED
            or not all(isinstance(x, str) and 0 < len(x) <= 80 for x in v)):
        raise ParamError(f"'displays' must be a list of up to {MAX_WATCHED} printouts' live lines (Printout.live)")
    d.watching = tuple(dict.fromkeys(v))
    return None


def _debrief(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "rows")
    rows = _get(p, "rows", int, 9)
    if not 1 <= rows <= 50:
        raise ParamError("'rows' must be from 1 to 50")
    deb = s.debrief(rows)
    return plain(deb) | {"words": plain(debrief_words(deb))}     # the page in words, as Pygame shows it


def _starfleet(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p)
    a = s.starfleet()
    return plain(a) | {"conduct": a.conduct, "words": plain(starfleet_words(a, s.debrief()))}


# ------------------------------------------------------------------ the manual

def _topic_row(t: Topic) -> JSON:
    return {"id": t.id, "title": t.title, "summary": t.summary}


def _help_contents(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p)
    lib = library()
    lib.refresh()
    return [{"category": cat, "topics": [_topic_row(t) for t in topics]} for cat, topics in lib.categories()]


def _help_page(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """A page by its id, or the page `help <query>` would open, as blocks of styled spans (help/markdown.py)."""
    _only(p, "id", "query")
    lib = library()
    lib.refresh()
    tid, query = _get(p, "id", str, None), _get(p, "query", str, None)
    t = lib.topics.get(tid) if tid is not None else lib.resolve(query) if query else lib.topics.get("index")
    missing = t is None
    if t is None:
        t = lib.topics.get("index")
    if t is None:
        raise ParamError("the manual has no pages")
    return {"id": t.id, "title": t.title, "summary": t.summary, "category": t.category,
            "path": str(t.path) if t.path is not None else "", "missing": missing, "live": "{{" in t.body,
            "blocks": [plain(b) for b in parse(page_text(lib, t, s.help_context()))]}


def _help_search(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    _only(p, "words")
    return [_topic_row(t) for t in library().search(_get(p, "words", str))]


def _picture(s: Session, d: Desk, p: dict[str, Any]) -> JSON:
    """A whole picture now, to start again from (the next changes are against it)."""
    _only(p)
    d.sent = feed.encode(feed.picture(s, d.watching))
    return d.sent


METHODS: dict[str, Method] = {
    "clock.set": Method(_clock_set, True, "{paused?, speed?}: pause or run the battle, at 0.25 to 4 times"),
    "orders.say": Method(_say, True, "{text, pointing?}: a line typed or spoken at the console; pointing is the ship under the mouse"),
    "orders.submit": Method(_submit, True, "{order}: an order in the wire format; replies with a problem or null"),
    "orders.fire_phasers": Method(_fire_phasers, True, "{banks}: fire these banks, or all with null"),
    "orders.fire_torpedoes": Method(_fire_torpedoes, True, "{tubes}: fire these tubes, or all with null"),
    "orders.launch_probe": Method(_launch_probe, True, "{}: launch a probe at the target"),
    "orders.toggle_reserve": Method(_toggle_reserve, True, "{bank}: hold a phaser bank back, or release it"),
    "orders.order_ally": Method(_order_ally, True, "{ally, order, target?, value?}: tell an allied ship"),
    "orders.take_command": Method(_take_command, True, "{ship}: beam across and command her"),
    "orders.accept_proposal": Method(_accept, True, "{choice?}: yes to the waiting proposal; replies true if taken"),
    "orders.belay_proposal": Method(_belay, True, "{}: no to the waiting proposal; replies true if there was one"),
    "orders.style_check": Method(_style_check, True, "{order?, why?}: the captain did this by hand"),
    "orders.preview": Method(_preview, False, "{text, pointing?}: what a line would do, parsed but not run"),
    "orders.understood": Method(_understood, False, "{line}: null if the console understands it, else why not"),
    "orders.complete": Method(_complete, False, "{line}: the line after one press of Tab, and the options"),
    "crew.counsel": Method(_counsel, True, "{force?}: each officer's plan from here"),
    "crew.follow": Method(_follow, True, "{plan, lines?}: run a plan (by its number in the last counsel)"),
    "crew.stock": Method(_stock, False, "{}: taking stock: the fight read at a glance and three tactics, or null"),
    "crew.tactic": Method(_tactic, True, "{tactic}: run a tactic (by its number in the last crew.stock)"),
    "crew.tactic_check": Method(_tactic_check, True, "{}: the chosen tactic's check-in, once its time is up, or null"),
    "crew.answer_check": Method(_answer_check, True, "{how}: answer a check-in: next, keep or stock"),
    "crew.counsel_order": Method(_counsel_order, True, "{words}: tell the officers what to plan for, or null"),
    "channels.hail": Method(_hail, True, "{target, words}: hail a ship (null: everyone)"),
    "channels.open": Method(_open_channel, True, "{ship}: open a channel to a ship"),
    "channels.ally_report": Method(_ally_report, True, "{ship}: ask an allied captain for a report"),
    "channels.show": Method(_show, True, "{ship}: bring up the comms card for a channel"),
    "channels.dismiss": Method(_dismiss, True, "{}: close the comms card"),
    "display.set": Method(_display_set, True,
                          "{chart_auto?, captain_typing?, busy_elsewhere?}: how the screen wants the bridge to behave"),
    "display.bridge": Method(_bridge, True, "{key?, value?}: change a bridge setting ('hud wheel off'), or read them"),
    "display.watch": Method(_watch, False, "{displays}: the live printouts (Printout.live) the picture should carry"),
    "display.debrief": Method(_debrief, False, "{rows?}: the battle's debrief"),
    "display.starfleet": Method(_starfleet, False, "{}: Starfleet's assessment of the battle"),
    "help.contents": Method(_help_contents, False, "{}: the manual's pages by category"),
    "help.page": Method(_help_page, False, "{id? | query?}: a page as blocks of styled text, live blocks filled in"),
    "help.search": Method(_help_search, False, "{words}: the pages that mention every word, best first"),
    "server.picture": Method(_picture, False, "{}: a whole picture now; the next changes are against it"),
}

# Members of the session's roles with no method, and why (held to the roles by tests/test_remote_server.py).
UNSERVED: dict[str, str] = {
    # the clock: the server keeps it
    "update": "the server keeps the battle's clock", "observe": "the picture", "subscribe": "the news",
    "close": "the server closes the battle when the last screen goes", "obs": "the picture",
    "acc": "the screen's own clock, from the picture's tick", "player": "the picture", "player_id": "the picture",
    "title": "the picture", "tick_length": "the picture", "in_battle": "the picture",
    "paused": "clock.set", "speed": "clock.set",
    # values that ride in the picture
    "proposal": "the picture", "recording": "the picture", "style": "the picture", "style_broken": "the picture",
    "named_orders": "the picture", "running_order": "the picture", "counsel_goal": "the picture",
    "officers": "the picture", "find_officer": "the screen looks in the picture's officers",
    "in_command": "the picture", "trust": "the picture", "officer_activity": "the picture",
    "officer_name": "the picture", "repair_officer": "the picture", "situation": "the picture's mission",
    "mission": "the picture", "comms": "the picture; channels.show and channels.dismiss",
    "prefs": "the picture", "condition": "the picture", "chart_auto": "display.set",
    "captain_typing": "display.set", "busy_elsewhere": "display.set", "display": "display.watch",
    "live_chart": "the picture", "ship_name": "the picture", "allies": "the picture",
    "nearest_base": "the picture", "inbound": "the picture",
    "help_context": "help.page fills a page's live blocks from it",
    "debrief": "display.debrief", "starfleet": "display.starfleet",
    # a tour stop is joined and finished by the outside-the-battle service
    "join_tour": "the server, when a tour stop begins (tours.launch)", "finish_tour": "the server, when the screen leaves a tour stop (battle.leave)",
    "lesson": "the picture",
    # members named differently here
    "submit": "orders.submit", "say": "orders.say", "fire_phasers": "orders.fire_phasers",
    "fire_torpedoes": "orders.fire_torpedoes", "launch_probe": "orders.launch_probe",
    "toggle_reserve": "orders.toggle_reserve", "order_ally": "orders.order_ally",
    "take_command": "orders.take_command", "accept_proposal": "orders.accept_proposal",
    "belay_proposal": "orders.belay_proposal", "style_check": "orders.style_check", "preview": "orders.preview",
    "understood": "orders.understood", "counsel": "crew.counsel", "follow": "crew.follow",
    "counsel_order": "crew.counsel_order", "stock": "crew.stock", "adopt": "crew.tactic",
    "tactic_view": "the picture's tactic", "tactic_check": "crew.tactic_check", "tactic_keep": "crew.answer_check", "hail": "channels.hail", "open_channel": "channels.open",
    "ally_report": "channels.ally_report",
}


__all__ = ["MAX_WATCHED", "Desk", "METHODS", "Method", "ParamError", "SPEEDS", "UNSERVED"]
