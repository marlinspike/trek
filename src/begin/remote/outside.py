"""Outside the battle: the menus, settings and tours of duty, for a screen in another program [E].

The Pygame menus, Settings page and tour screen call the game directly. A screen in another program asks the game
server instead, with the methods here: list the presets and tours, read and change settings (checked as the
Settings page checks them, and saved in the project folder by the server, never by the screen), start a battle
and leave it, and fly a tour: commission it, work the Ready Room, launch a stop, read and edit the log. The tour
itself is worked by the same `TourDesk` (tour/desk.py) as the Pygame tour screen.

Each method's handler takes the `Outside` (what the server keeps between battles), the `Server` (to begin and end
battles), the screen's `Desk`, and the params.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import __version__
from ..content.schema import ContentDB
from ..difficulty import DIFFICULTIES, LEVELS
from ..presets import load_presets
from ..session.prefs import BridgePrefs
from ..settings import Settings
from ..speech.settings import SpeechSettings
from ..tour import squadrons
from ..tour.desk import TourDesk
from ..tour.run import TourRun
from ..voice.settings import VoiceSettings
from .methods import SPEEDS, Desk, ParamError
from .values import JSON, plain

if TYPE_CHECKING:
    from .server import Server

RENDERERS = ("auto", "gpu", "software")      # ui/present.py's; tests/test_remote_outside.py keeps them equal


class NotNow(Exception):
    """The method can't be used in the state the game is in (a tour launch with no tour in hand)."""


@dataclass
class Outside:
    """What the server keeps between battles."""

    content: ContentDB
    settings: Settings
    config: Path
    desk: TourDesk = field(init=False)
    touring: TourRun | None = None           # the tour whose stop is being fought now

    def __post_init__(self) -> None:
        self.desk = TourDesk(self.content, self.settings)

    def save_settings(self) -> None:
        try:
            self.settings.save()
        except OSError as e:
            raise NotNow(f"Settings couldn't be saved: {e}") from None


Handler = Callable[[Outside, "Server", Desk, dict[str, Any]], JSON]


@dataclass(frozen=True)
class Service:
    handler: Handler
    doc: str


# ------------------------------------------------------------------ the menu


def _menu(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    return {
        "game": __version__,
        "presets": [{"id": x.id, "title": x.title, "description": x.description} for x in load_presets()],
        "levels": [{"key": k, "name": DIFFICULTIES[k].title, "blurb": DIFFICULTIES[k].blurb} for k in LEVELS],
        "difficulty": o.settings.difficulty,
        "battle": srv.session is not None,
    }


# ------------------------------------------------------------------ settings


def _bool(v: object) -> bool:
    if not isinstance(v, bool):
        raise ParamError("must be true or false")
    return v


def _unit(v: object) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.0 <= v <= 1.0:
        raise ParamError("must be a number from 0 to 1")
    return float(v)


def _one_of(choices: tuple[Any, ...]) -> Callable[[object], Any]:
    def check(v: object) -> Any:
        if isinstance(v, bool) or v not in choices:
            raise ParamError(f"must be one of {', '.join(map(str, choices))}")
        return float(v) if isinstance(v, int) and float in map(type, choices) else v
    return check


def _window(v: object) -> tuple[int, int]:
    if (not isinstance(v, list) or len(v) != 2
            or not all(isinstance(x, int) and not isinstance(x, bool) and 320 <= x <= 16384 for x in v)):
        raise ParamError("must be [width, height] in points")
    return (v[0], v[1])


def _ui_scale(v: object) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (v == 0 or 0.5 <= v <= 3.0):
        raise ParamError("must be 0 (follow the window) or from 0.5 to 3")
    return float(v)


def _sounds(v: object) -> dict[str, str]:
    if not isinstance(v, dict) or not all(isinstance(k, str) and isinstance(x, str) for k, x in v.items()):
        raise ParamError("must be an object of sound names to versions")
    return dict(v)


def _through(cls: Any) -> Callable[[object], dict[str, object]]:
    """A settings group (bridge, voice, speech) the way its own class reads it, so a bad value is mended the same
    way the game mends one in settings.json."""
    def check(v: object) -> dict[str, object]:
        if not isinstance(v, dict):
            raise ParamError("must be an object")
        out: dict[str, object] = cls.from_dict(v).to_dict()
        return out
    return check


def _keys(v: Any) -> dict[str, str]:
    """`key` macros (Begin 2.0): a key's name (F1 to F12, or ^ and a letter) and the console line it runs."""
    if not isinstance(v, dict) or not all(isinstance(k, str) and isinstance(x, str) for k, x in v.items()):
        raise ParamError("must be an object of key names and console lines")
    return dict(v)


def _llm(v: object) -> dict[str, object]:
    if not isinstance(v, dict) or not all(isinstance(k, str) and (x is None or isinstance(x, (str, int, float, bool)))
                                          for k, x in v.items()):
        raise ParamError("must be an object of plain values (keys come from the environment, never from here)")
    return dict(v)


# What a screen may change, and how each is checked. The career, rapport, key macros and custom battles are the
# game's own record: a screen reads them but never writes them.
SETTABLE: dict[str, Callable[[object], Any]] = {
    "window": _window, "fullscreen": _bool, "renderer": _one_of(RENDERERS), "bloom": _bool, "ui_scale": _ui_scale,
    "speed": _one_of(SPEEDS), "difficulty": _one_of(LEVELS), "chatter": _bool, "volume": _unit, "muted": _bool,
    "sounds": _sounds, "hum": _unit, "jolt": _bool, "moments": _bool, "closeup": _bool, "warp_scenes": _bool,
    "bridge": _through(BridgePrefs), "voice": _through(VoiceSettings), "speech": _through(SpeechSettings),
    "llm": _llm, "keys": _keys,
}
READ_ONLY = ("career", "custom")


def _settings_get(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    st = o.settings
    return {name: plain(getattr(st, name)) for name in (*SETTABLE, *READ_ONLY)}


def _settings_set(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    values = p.get("values")
    if not isinstance(values, dict) or set(p) != {"values"}:
        raise ParamError("'values' must be an object of settings to change")
    checked: dict[str, Any] = {}
    for name, v in values.items():
        check = SETTABLE.get(name)
        if check is None:
            raise ParamError(f"'{name}' is not a setting a screen may change")
        try:
            checked[name] = check(v)
        except ParamError as e:
            raise ParamError(f"'{name}' {e}") from None
    for name, v in checked.items():
        setattr(o.settings, name, v)
    o.save_settings()
    return _settings_get(o, srv, d, {})


# ------------------------------------------------------------------ battles


def session_start(base: dict[str, Any], settings: Settings) -> dict[str, Any]:
    """A battle's start as the journal records it, with the session's settings as they are now."""
    out = dict(base)
    out.setdefault("difficulty", settings.difficulty)
    out.update(chatter=settings.chatter, bridge=dict(settings.bridge), career=dict(settings.career),
               hidden=dict(settings.hidden), llm=bool(settings.llm))
    return out


def _battle_start(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    from .server import open_battle

    keys = set(p) - {"difficulty", "situation"}
    if len(keys) != 1 or not keys <= {"preset", "quick", "patrol"}:
        raise ParamError("give one of 'preset' (an id), 'quick' or 'patrol' (a seed), and 'difficulty' if you like")
    level = p.get("difficulty")
    if level is not None and level not in LEVELS:
        raise ParamError(f"'difficulty' must be one of {', '.join(LEVELS)}")
    (kind,) = keys
    if kind == "preset" and not isinstance(p["preset"], str):
        raise ParamError("'preset' must be a preset's id")
    if kind != "preset" and (isinstance(p[kind], bool) or not isinstance(p[kind], int)):
        raise ParamError(f"'{kind}' must be a whole number")
    start = session_start({k: v for k, v in p.items() if v is not None}, o.settings)
    try:
        session = open_battle(start, config=o.config, settings=o.settings)
    except ValueError as e:
        raise ParamError(str(e)) from None
    o.touring = None
    srv.begin_battle(session, start)
    return {"started": True}


def _battle_leave(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    """Leave the battle (over or not), as the Pygame screen's "Return to menu" does: a tour stop is written up."""
    session = srv.session
    if session is None:
        raise NotNow("no battle is under way")
    run, o.touring = o.touring, None
    if run is not None:
        session.finish_tour(run)
    o.settings.speed = session.speed if session.speed in SPEEDS else o.settings.speed
    srv.end_battle("the captain left the battle")
    if run is not None:
        o.desk.after_battle(run)
    o.save_settings()
    return {"tour": run.tour.id if run is not None else None}


# ------------------------------------------------------------------ tours of duty


def _tour_summary(o: Outside, t: Any) -> JSON:
    state = o.desk.saved(t)
    return {"id": t.id, "title": t.title, "summary": getattr(t, "summary", ""), "budget": t.budget,
            "stops": len(t.stops), "saved": None if state is None else
            {"stop": state.stop, "over": state.over, "difficulty": state.difficulty}}


def _tours(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    o.desk.refresh()
    return {"tours": [_tour_summary(o, t) for t in o.desk.tours], "problems": list(o.desk.problems),
            "squadrons": [{"key": s.key, "name": s.name, "escorts": list(s.escorts)} for s in squadrons.SQUADRONS]}


def _tour(o: Outside, p: dict[str, Any]) -> Any:
    tid = p.get("tour")
    if not isinstance(tid, str):
        raise ParamError("'tour' must be a tour's id")
    t = o.desk.find(tid)
    if t is None:
        raise ParamError(f"no tour called {tid!r}")
    return t


def _run(o: Outside) -> TourRun:
    if o.desk.run is None:
        raise NotNow("no tour is in hand: commission or resume one first")
    return o.desk.run


def _commission(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    t = _tour(o, p)
    escorts = p.get("escorts", [])
    if not isinstance(escorts, list) or not all(isinstance(x, str) and x in o.content.classes for x in escorts):
        raise ParamError("'escorts' must be a list of ship class ids")
    seed = p.get("seed")
    if seed is None:
        seed = secrets.randbelow(100000) + 1
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ParamError("'seed' must be a whole number")
    sq = squadrons.BY_KEY.get(str(p.get("squadron") or ""))
    o.desk.commission(t, escorts, seed, sq)
    return _ready(o, srv, d, {})


def _resume(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    if not o.desk.resume(_tour(o, p)):
        raise NotNow("that tour has no saved state to resume")
    return _ready(o, srv, d, {})


def _ready(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    """The Ready Room: everything its page shows, worded by the game."""
    run = _run(o)
    title, briefing = run.briefing()
    stop = run.stop
    return {
        "tour": run.tour.id, "title": run.tour.title, "stop": run.state.stop, "stops": len(run.tour.stops),
        "over": run.state.over, "difficulty": run.difficulty,
        "next": None if stop is None else {
            "id": stop.id, "title": title, "briefing": briefing, "system": stop.system,
            "choices": [plain(c) for c in stop.choices], "chosen": run.state.choice,
            "lesson": stop.lesson_title or None, "transit": run.transit_cycles()},
        "needs_choice": run.needs_choice(), "can_launch": o.desk.can_launch(), "note": o.desk.note,
        "lessons": run.lesson_lines(), "calls_left": run.state.calls_left,
        "squadron": [plain(r) for r in run.projected()],
        "officers": [plain(v) for v in o.desk.ready_views(run)] if stop is not None else [],
        "rating": list(run.rating()) if run.over else None,
    }


def _choose(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    run = _run(o)
    i = p.get("choice")
    if isinstance(i, bool) or not isinstance(i, int) or run.stop is None or not 0 <= i < len(run.stop.choices):
        raise ParamError("'choice' must be the number of one of the stop's choices")
    o.desk.choose(i)
    return _ready(o, srv, d, {})


def _reinforce(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    _run(o)
    return o.desk.reinforce()


def _prisoners(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    _run(o)
    return o.desk.prisoners()


def _reserve(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    run = _run(o)
    name = p.get("ship")
    rec = next((r for r in run.state.squadron if r.name == name), None)
    if rec is None:
        raise ParamError("'ship' must be the name of a ship in the squadron")
    if not o.desk.toggle_reserve(rec):
        raise NotNow(f"{rec.name} can't be left behind")
    return _ready(o, srv, d, {})


def _launch(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    """Set course for the next stop: its battle begins, as a stop on the tour."""
    from .server import open_battle

    run = _run(o)
    if not o.desk.can_launch():
        raise NotNow("the tour is over" if run.over else "make the stop's decision first")
    o.desk.save()
    fight = run.launch()
    start = session_start({"tour": run.tour.id, "stop": run.state.stop, "difficulty": run.difficulty}, o.settings)
    session = open_battle(start, config=o.config, settings=o.settings, setup=fight.setup)
    session.join_tour(run)
    o.touring = run
    srv.begin_battle(session, start)
    return {"started": True}


def _log(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    run = _run(o)
    o.desk.poll_voices()
    return {"entries": [plain(e) for e in run.state.log], "writing": o.desk.writing()}


def _edit(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    run = _run(o)
    i, text = p.get("entry"), p.get("text")
    if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(run.state.log) or not isinstance(text, str):
        raise ParamError("'entry' must be a page of the log and 'text' the captain's new entry")
    return o.desk.edit_entry(i, text)


def _reroll(o: Outside, srv: Server, d: Desk, p: dict[str, Any]) -> JSON:
    o.desk.reroll()
    return _tours(o, srv, d, {})


OUTSIDE: dict[str, Service] = {
    "game.menu": Service(_menu, "{}: the presets, difficulty levels and the game's version"),
    "settings.get": Service(_settings_get, "{}: the settings a screen may read"),
    "settings.set": Service(_settings_set, "{values}: change settings, checked as the Settings page checks them"),
    "battle.start": Service(_battle_start, "{preset | quick | patrol, difficulty?, situation?}: begin a battle"),
    "battle.leave": Service(_battle_leave, "{}: leave the battle (a tour stop is written up)"),
    "tours.list": Service(_tours, "{}: the tours of duty, each one's saved state, and the starting squadrons"),
    "tours.commission": Service(_commission, "{tour, escorts?, seed?, squadron?}: begin a tour"),
    "tours.resume": Service(_resume, "{tour}: pick up a saved tour"),
    "tours.ready": Service(_ready, "{}: the Ready Room"),
    "tours.choose": Service(_choose, "{choice}: the stop's decision"),
    "tours.reinforce": Service(_reinforce, "{}: ask Starfleet for reinforcements; replies with their word"),
    "tours.prisoners": Service(_prisoners, "{}: hand over the prisoners; replies with Starfleet's word"),
    "tours.reserve": Service(_reserve, "{ship}: leave a ship at the starbase for a refit, or take her back"),
    "tours.launch": Service(_launch, "{}: set course for the next stop and fight there"),
    "tours.log": Service(_log, "{}: the captain's log"),
    "tours.edit": Service(_edit, "{entry, text}: rewrite the captain's entry on a page of the log"),
    "tours.reroll": Service(_reroll, "{}: another generated patrol in place of the one on offer"),
}


__all__ = ["NotNow", "OUTSIDE", "Outside", "READ_ONLY", "RENDERERS", "SETTABLE", "Service", "session_start"]
