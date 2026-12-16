"""Entry point: `python -m begin` (or the `begin` script).

Extra options exist for development and testing:
  --preset ID            jump straight into a preset battle
  --quick SEED           jump into a seeded quick battle
  --screenshot PATH      render headlessly after --cycles of simulated time and save a PNG
  --tournament N         run N headless AI-vs-AI quick battles and print a summary
  --balance N            fight every preset N times, AI on both sides, and print win rates
  --tour-test N          fly every tour of duty N times with the officers in command, and print how they went
  --difficulty LEVEL     with --balance or --tour-test: ensign, captain (default) or admiral
  --llm KEY=VALUE ...    save the officers' language model settings (e.g. provider=ollama model=lfm3 think=off)
  --llm-test             ask Spock one question through the configured model and print the answer
  --llm-usage            print the language model's token totals (with log_tokens=on)
  --llm-voice-test [FACTION]  hail an enemy captain (default klingon) through the model that would answer
  --serve                the game as a server for a screen in another program, which starts it (see
                         remote/server.py): the menus, or the battle --preset, --quick or --patrol names;
                         --lockstep: the screen keeps time; --resume: pick up the battle a stopped server
                         was playing, from its journal
  --screen [ARGS ...]    open the Godot screen (the one inside the downloadable build, or the checkout's godot/
                         with GODOT naming the Godot program); ARGS go to the screen (--quick=3, --preset=...)
"""

from __future__ import annotations

import argparse
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .ui.app import App
    from .ui.battle_scene import BattleScene


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="begin", description="Begin: a tactical starship simulation (remake)")
    ap.add_argument("--preset")
    ap.add_argument("--quick", type=int)
    ap.add_argument("--patrol", type=int, help="start a patrol with this seed")
    ap.add_argument("--situation", default=None, help="with --patrol: the situation (rescue, convoy, runner, ambush...)")
    ap.add_argument("--size", default=None, help="window size, e.g. 1600x900")
    ap.add_argument("--renderer", choices=("auto", "gpu", "software"), default=None,
                    help="how to draw: the GPU at the screen's full sharpness (auto tries it), or software")
    ap.add_argument("--screenshot")
    ap.add_argument("--cycles", type=float, default=0.0)
    ap.add_argument("--overlay", default=None, help="for screenshots: help, damage, scan, debrief, manual[:<topic>], fleet[:<ally>], crew")
    ap.add_argument("--console", default=None, help="for screenshots: console commands separated by ';' ('@5' runs 5 cycles, 'key q' presses Q, 'type X' leaves X typed, 'tab fleet' opens a tab, 'view damage' a view, 'mouse X Y' rests the mouse)")
    ap.add_argument("--zoom", type=float, default=None, help="for screenshots: map zoom (pixels per unit)")
    ap.add_argument("--tournament", type=int)
    ap.add_argument("--balance", type=int)
    ap.add_argument("--tour-test", type=int, metavar="N")
    ap.add_argument("--difficulty", choices=("ensign", "captain", "admiral"), default=None,
                    help="with --balance or --tour-test: the enemy's difficulty (default Captain)")
    ap.add_argument("--serve", action="store_true", help="play the battle as a server for another screen")
    ap.add_argument("--lockstep", action="store_true", help="with --serve: the screen says when time passes")
    ap.add_argument("--resume", nargs="?", const="latest", default=None, metavar="JOURNAL",
                    help="with --serve: pick up the battle a stopped server was playing (its journal; the newest "
                         "unfinished one if none is named)")
    ap.add_argument("--screen", nargs=argparse.REMAINDER, default=None, metavar="ARGS",
                    help="open the Godot screen; what follows goes to the screen")
    ap.add_argument("--llm", nargs="+", metavar="KEY=VALUE")
    ap.add_argument("--llm-test", nargs="?", const="Spock, what do you recommend?", metavar="QUESTION")
    ap.add_argument("--llm-usage", action="store_true")
    ap.add_argument("--llm-voice-test", nargs="?", const="klingon", metavar="FACTION")
    return ap


def _llm_tools(args: argparse.Namespace) -> int | None:
    """The language-model commands, or None when none was asked for."""
    if args.llm_usage:
        from .tools.llm import usage

        return usage()

    if args.llm or args.llm_test or args.llm_voice_test:
        from .tools.llm import configure, test, voice_test
        from .llm.providers.base import LLMError

        try:
            if args.llm:
                configure(args.llm)
            if args.llm_voice_test:
                return voice_test(args.llm_voice_test)
            return test(args.llm_test) if args.llm_test else 0
        except LLMError as e:
            print(e, file=sys.stderr)
            return 2
    return None


def _headless_runs(args: argparse.Namespace) -> int | None:
    """Balance, tour and tournament runs with no window, or None when none was asked for."""
    if args.balance:
        from .tools.balance import run_balance

        run_balance(args.balance, difficulty=args.difficulty)
        return 0

    if args.tour_test:
        from .tools.tours import run_tours

        run_tours(args.tour_test, difficulty=args.difficulty)
        return 0

    if args.tournament:
        from .tools.tournament import run_tournament

        run_tournament(args.tournament)
        return 0
    return None


def _serve(args: argparse.Namespace) -> int:
    """Serve the screen that started this process: the battle the command line names, or the menus."""
    from .remote.server import serve

    start: dict[str, object] | None = None
    if args.preset:
        start = {"preset": args.preset}
    elif args.quick is not None:
        start = {"quick": args.quick}
    elif args.patrol is not None:
        start = {"patrol": args.patrol, "situation": args.situation}
    if start is not None and args.difficulty:
        start["difficulty"] = args.difficulty
    return serve(start, lockstep=args.lockstep, resume=args.resume)


def _first_battle(app: App, args: argparse.Namespace) -> tuple[BattleScene | None, int | None]:
    """The battle the command line asked to start in, if any; (None, 2) for a preset that doesn't exist."""
    if args.preset:
        from .presets import load_presets

        match = [p for p in load_presets() if p.id == args.preset]
        if not match:
            print(f"Unknown preset '{args.preset}'.", file=sys.stderr)
            return None, 2
        return app.start_battle(match[0].setup()), None
    if args.quick is not None:
        from .battle import quick_battle

        return app.start_battle(quick_battle(app.content, args.quick)), None
    if args.patrol is not None:
        from .battle import patrol_battle

        return app.start_battle(patrol_battle(app.content, args.patrol, situation=args.situation)), None
    return None, None


def _run_cycles(scene: BattleScene, cycles: float) -> None:
    """Let `cycles` of battle time pass, frame by frame. A slowed moment (a kill, a check-in) takes more frames, as
    it would for the captain, so the battle reaches the same cycle a lockstep screen shows. A battle that stops
    on its own (its end, a card that waits) is let go after four times the frames."""
    scene.paused = False
    end = scene.obs.time + cycles
    for _ in range(int(cycles * 60 * 4) + 1):
        if scene.obs.time >= end - 1e-6:
            return
        scene.update(1 / 60)


def _stage(scene: BattleScene, args: argparse.Namespace) -> None:
    """Set a battle up for a screenshot: run its console lines and cycles, then open the overlay asked for."""
    scene.overlay = None
    for cmd in (args.console or "").split(";"):
        cmd = cmd.strip()
        if cmd.startswith("@"):  # '@5' lets 5 cycles of battle pass before the next command
            _run_cycles(scene, float(cmd[1:]))
        elif cmd.startswith("key ") and " " not in cmd[4:].strip():  # 'key q' presses Q ('key F5 warp 6' is an order)
            import pygame

            code = pygame.key.key_code(cmd[4:].strip())
            scene.handle(pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode="", scancode=0))
        elif cmd.startswith("point "):  # 'point 3': the mouse rests on ship 3, for "fire at him"
            sid = int(cmd[6:])
            scene.pointed_ship = lambda: sid  # type: ignore[method-assign]
        elif cmd.startswith("type "):  # 'type come about' leaves the line typed, not sent: the preview shows
            scene.console, scene.console_focus = cmd[5:], True
        elif cmd.startswith("tab "):  # 'tab fleet' opens that tab in the side panel
            want = cmd[4:].strip().lower()
            for i, t in enumerate(scene.side_tabs.tabs):
                if t.title.lower() == want:
                    scene.side_tabs.active = i
        elif cmd.startswith("view manual"):  # 'view manual:torpedoes' opens the manual at that page
            scene.open_manual(cmd[5:].strip().partition(":")[2] or None)
        elif cmd.startswith("view "):  # 'view damage' opens the damage view ('view scan', the target's last scan)
            scene.overlay = cmd[5:].strip()
        elif cmd.startswith("mouse "):  # 'mouse 1300 210': the mouse rests there (a panel's tip shows)
            from .ui import gfx

            x, y = (int(v) for v in cmd[6:].split())
            gfx.mouse_pos = lambda: (x, y)  # type: ignore[assignment]
        elif cmd:
            scene.run_console(cmd)
    scene.paused = False
    steps = int(args.cycles * 60)
    for _ in range(steps):
        scene.update(1 / 60)
    scene.paused = True if args.cycles <= 0 else scene.paused
    if args.overlay and args.overlay.startswith("manual"):
        scene.open_manual(args.overlay.partition(":")[2] or None)
    elif args.overlay and args.overlay.startswith("fleet"):
        allies = scene.allies()
        want = args.overlay.partition(":")[2].lower()
        pick = next((a for a in allies if a.name.lower().startswith(want)), allies[0] if allies else None)
        if pick is not None:
            scene.select_ally(pick.id)
    elif args.overlay == "crew":
        from .ui.hud import CrewPanel

        scene.side_tabs.show(CrewPanel)
    elif args.overlay:
        scene.overlay = args.overlay
    if args.zoom:
        scene.cam.zoom = args.zoom
    from .ui.wheel import OPEN_TIME, CommandWheel

    if isinstance(scene.wheel, CommandWheel):  # the wheel opens as it is drawn: a still shows it opened, labels in
        scene.wheel.age = max(scene.wheel.age, OPEN_TIME)


def main(argv: list[str] | None = None) -> int:
    given = list(sys.argv[1:] if argv is None else argv)
    if "--screen" in given:               # everything after it is the screen's (and Godot's, before a `--`)
        cut = given.index("--screen")
        args = _parser().parse_args(given[:cut])
        args.screen = given[cut + 1:]
    else:
        args = _parser().parse_args(given)
    from .paths import NoConfigHome, config_dir

    try:
        config_dir()                      # settings live in the game's own folder, never the home folder
    except NoConfigHome as e:
        print(e, file=sys.stderr)
        return 2
    if args.serve:
        return _serve(args)
    if args.screen is not None:
        from .remote.screen_app import open_screen

        return open_screen(args.screen)
    done = _llm_tools(args)
    if done is None:
        done = _headless_runs(args)
    if done is not None:
        return done

    size = None
    if args.size:
        w, h = args.size.lower().split("x")
        size = (int(w), int(h))

    from .ui.app import App

    app = App(size=size, headless=bool(args.screenshot), renderer=args.renderer)
    scene, failed = _first_battle(app, args)
    if failed is not None:
        return failed

    if args.screenshot:
        import pygame

        if scene is not None:
            _stage(scene, args)
        app.scene.update(0.0)
        app.scene.draw(app.screen)
        app.scene.draw(app.screen)        # a second frame: the map's names keep off the cards the first one drew
        pygame.image.save(app.screen, args.screenshot)
        print(f"saved {args.screenshot}")
        return 0

    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
