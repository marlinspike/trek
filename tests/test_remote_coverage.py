"""Everything the Pygame battle screen reads is somewhere a screen in another program can get it.

The Pygame screen is run headless through a scripted battle (alert, the officers take the conn, scans, a hail,
a capture order, every display and side panel), with every attribute it reads of the game's objects and every
game function it calls recorded. Each must be placed in remote/coverage.py, and every place named there must
exist in the protocol's schema. A feature added to the Pygame screen that reads something new fails here
until the feed carries it (or the entry says why it needn't).
"""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import os
import pkgutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum
from types import FrameType
from typing import Any

import pytest

import begin
from begin.remote.coverage import ORDERS, READS, REQUESTS, place
from begin.remote.schema import schema
from begin.remote.voice import NOTICES as VOICE_NOTICES

UI = f"{os.sep}begin{os.sep}ui{os.sep}"
SRC = f"{os.sep}begin{os.sep}"


def _game_classes() -> Iterator[type]:
    for m in pkgutil.walk_packages(begin.__path__, "begin."):
        if m.name.startswith(("begin.ui", "begin.__main__", "begin.tools", "begin.remote")):
            continue
        mod = importlib.import_module(m.name)
        for _, c in inspect.getmembers(mod, inspect.isclass):
            if c.__module__ != mod.__name__ or issubclass(c, (Enum, BaseException)) or c.__name__ == "ContentDB":
                continue
            if dataclasses.is_dataclass(c) or "__slots__" in vars(c) or c.__name__ in ("Comms", "BattleSession",
                                                                                       "Observation", "Settings"):
                yield c


@contextmanager
def _traced(reads: set[str]) -> Iterator[None]:
    """Record what code in begin/ui reads of the game's objects and which of its functions it calls."""
    patched: list[tuple[type, Any]] = []
    for cls in _game_classes():
        label = f"{cls.__module__.removeprefix('begin.')}.{cls.__qualname__}"
        before = cls.__dict__.get("__getattribute__")

        def ga(self: object, name: str, _label: str = label) -> Any:
            if not name.startswith("__") and UI in sys._getframe(1).f_code.co_filename:
                reads.add(f"{_label}.{name}")
            return object.__getattribute__(self, name)

        try:
            cls.__getattribute__ = ga                       # type: ignore[method-assign]
        except TypeError:
            continue
        patched.append((cls, before))

    def calls(frame: FrameType, event: str, _arg: object) -> None:
        if event != "call":
            return
        code = frame.f_code
        back = frame.f_back
        if SRC not in code.co_filename or UI in code.co_filename or back is None or UI not in back.f_code.co_filename:
            return
        if "." in getattr(code, "co_qualname", code.co_name) or code.co_name.startswith("<"):
            return                                          # methods are seen as attribute reads
        mod = code.co_filename.rsplit(SRC, 1)[1].removesuffix(".py").replace(os.sep, ".")
        reads.add(f"{mod}:{code.co_name}")

    sys.setprofile(calls)
    try:
        yield
    finally:
        sys.setprofile(None)
        for cls, before in patched:
            if before is None:
                del cls.__getattribute__
            else:
                cls.__getattribute__ = before               # type: ignore[method-assign]


def _sweep(reads: set[str]) -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    from begin.__main__ import _first_battle, _parser
    from begin.ui.app import App
    from begin.ui.hud import ContactsPanel, CrewPanel, FleetPanel
    from begin.ui.orders_panel import OrdersPanel

    from begin.ui import theme

    theme.font.cache_clear()        # an earlier test may have quit pygame and left dead fonts cached (conftest's
    theme._fallback.cache_clear()   # per-test fixture runs too late for this module-wide one)
    app = App(size=(1280, 800), headless=True)
    overlays = ["damage", "scan", "help", None, "menu", None]
    tabs = [ContactsPanel, FleetPanel, CrewPanel, OrdersPanel]
    for preset in ("romulan-ambush", "fleet-action", "borg-cube"):
        scene, _ = _first_battle(app, _parser().parse_args(["--preset", preset]))
        assert scene is not None
        scene.overlay = None
        with _traced(reads):
            scene.run_console("red alert")
            scene.run_console("number one, you have the conn")
            scene.paused = False
            for i in range(900):
                scene.update(1 / 60)
                if i in (240, 600):
                    hostile = scene.session.obs.hostile_contacts()
                    if hostile:
                        name = hostile[0].label
                        for line in (f"scan {name}", f"hail {name}", f"capture {name}", "status report"):
                            scene.run_console(line)
                if i % 6 == 0:
                    if i % 150 == 75:
                        scene.overlay = overlays[(i // 150) % len(overlays)]
                        scene.side_tabs.show(tabs[(i // 150) % len(tabs)])
                    app.scene.draw(app.screen)
            scene.overlay = "debrief"
            app.scene.draw(app.screen)


@pytest.fixture(scope="module")
def reads() -> set[str]:
    out: set[str] = set()
    _sweep(out)
    return out


def test_everything_the_pygame_screen_reads_has_a_place(reads: set[str]) -> None:
    assert len(reads) > 200, "the trace saw too little to mean anything"
    missing = sorted(r for r in reads if place(r) is None)
    assert not missing, "the Pygame screen reads these, and remote/coverage.py doesn't say where a screen in " \
                        "another program finds them:\n" + "\n".join(missing)


def _defs() -> dict[str, Any]:
    out: dict[str, Any] = schema()["$defs"]
    return out


def test_every_place_named_exists() -> None:
    defs = _defs()
    bad = []
    for read, where in READS.items():
        kind, _, rest = where.partition(":")
        if kind in ("picture", "catalogue"):
            name, _, prop = rest.partition(".")
            if name not in defs or prop not in defs[name].get("properties", {}):
                bad.append(f"{read} -> {where}")
        elif kind in ("news", "event"):
            name, _, prop = rest.partition(".")
            if name == "*":
                continue
            d = defs.get(f"{name}_kind")
            if d is None or prop not in d.get("properties", {}):
                bad.append(f"{read} -> {where}")
        elif kind == "request":
            if rest not in REQUESTS:
                bad.append(f"{read} -> {where}")
        elif kind == "order":
            if rest not in ORDERS:
                bad.append(f"{read} -> {where}")
        elif kind == "voice":
            if rest not in {n for n, _ in VOICE_NOTICES}:
                bad.append(f"{read} -> {where}")
        elif kind not in ("service", "screen", "later"):
            bad.append(f"{read} -> {where} (no such place)")
    assert not bad, "remote/coverage.py names places the protocol doesn't have:\n" + "\n".join(bad)
