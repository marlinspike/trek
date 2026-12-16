"""The parity board's stills: the same scripted moment on the Pygame screen and on the Godot screen.

`python -m begin.tools.parity --godot GODOT --out DIR [--only ID ...]`

Each moment names a battle, the orders typed at given cycles, and the cycle to show. The Pygame screen plays it
headless (`--screenshot --console`), the Godot screen in lockstep (`--script --skip --quit-after --shot`), and
the two stills are put side by side, Pygame left, Godot right, with `index.md` listing every pair and the board rows
it shows. Godot needs a display: in the container, run it under `xvfb-run`.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

TREK = Path(__file__).resolve().parents[3]
SIZE = (1600, 900)


@dataclass(frozen=True)
class Moment:
    id: str
    rows: tuple[str, ...]            # the parity board rows it shows (M1, P2, ...)
    battle: tuple[str, str]          # ("quick", "3") or ("preset", "fleet-action")
    at: float                        # the cycle shown
    orders: tuple[tuple[float, str], ...] = field(default_factory=tuple)   # (cycle, order typed)
    note: str = ""
    size: tuple[int, int] = SIZE     # the window


MOMENTS: tuple[Moment, ...] = (
    Moment("quick3-opening", ("M1", "M2", "P1", "P11", "C12"), ("quick", "3"), 3.0, note="the first seconds"),
    Moment("quick3-phasers", ("M10", "I1"), ("quick", "3"), 8.0, ((5.0, "fire phasers"),)),
    Moment("duel-close", ("M3", "M4", "M8", "M21"), ("preset", "dreadnought-duel"), 40.0, note="closing to fight"),
    Moment("fleet-20", ("M2", "M4", "M8", "S5"), ("preset", "fleet-action"), 20.0),
    Moment("fleet-60", ("M11", "M12", "P2", "P3"), ("preset", "fleet-action"), 60.0),
    Moment("ambush-cloaks", ("M6", "S4"), ("preset", "romulan-ambush"), 15.0),
    Moment("cube-arrives", ("M19", "S1"), ("preset", "borg-cube"), 30.0),
    Moment("arcs", ("M14", "M23"), ("quick", "3"), 4.0, ((1.0, "key q"), (1.0, "key ="), (1.0, "key ="), (1.0, "key =")),
           note="Q shows the weapon arcs, = three times zooms in"),
    Moment("orders", ("M16", "M17"), ("preset", "dreadnought-duel"), 30.0,
           ((20.0, "pursue wraith"), (29.0, "type scan hydra")), note="a pursuit tether, and a scan being typed"),
    Moment("pointing", ("M24",), ("preset", "dreadnought-duel"), 30.0, ((28.0, "point 3"), (29.0, "type pursue him")),
           note="the mouse on the Hydra: \"pursue him\" previews her"),
    Moment("weapon-light", ("M25",), ("preset", "dreadnought-duel"), 40.3, ((40.0, "fire phasers"),),
           note="phasers landing light the hulls round them"),
    Moment("ambush-plasma", ("M6", "M8"), ("preset", "romulan-ambush"), 35.0, note="plasma rounds, cloaked hunters"),
    # the side panels (step 2)
    Moment("target-scanned", ("P2", "P5"), ("preset", "dreadnought-duel"), 40.0,
           ((2.0, "target wraith"), (2.0, "scan"), (30.0, "target wraith shields")),
           note="her schematic after a scan, aim on her shields"),
    Moment("scan-view", ("P10",), ("preset", "dreadnought-duel"), 30.0,
           ((2.0, "target wraith"), (2.0, "scan"), (30.0, "view scan")), note="the last scan, opened"),
    Moment("damage-view", ("P9", "P1"), ("preset", "fleet-action"), 70.0, ((70.0, "view damage"),),
           note="the damage assessment (I) after a fight"),
    Moment("fleet-tab", ("P6",), ("preset", "fleet-action"), 12.0, ((2.0, "tell 2 escort"), (11.0, "tab fleet")),
           note="an ally's orders"),
    Moment("command-tab", ("P4",), ("preset", "dreadnought-duel"), 20.0,
           ((2.0, "delegate helm"), (2.0, "delegate tactical"), (19.0, "tab command")),
           note="two stations handed over, the officers' work under their names"),
    Moment("orders-tab", ("P7",), ("preset", "dreadnought-duel"), 12.0,
           ((1.0, "record strike"), (2.0, "fire phasers"), (3.0, "record stop"), (11.0, "tab orders")),
           note="a recorded order as a card"),
    Moment("split-fire", ("P3",), ("preset", "dreadnought-duel"), 35.0,
           ((2.0, "target wraith"), (20.0, "split tubes 1-4 on wraith, rest on hydra")), note="split fire tags"),
    Moment("short-window", ("P8",), ("preset", "fleet-action"), 20.0, ((19.0, "tab weapons"),), size=(1280, 720),
           note="a short window: Target and Weapons fold into the tabs"),
    Moment("tip", ("P1",), ("preset", "dreadnought-duel"), 10.0, ((9.0, "mouse 1250 192"),),
           note="the torpedo line's tip"),
    Moment("printout", ("P10", "P11"), ("preset", "dreadnought-duel"), 15.0, ((14.0, "status"),),
           note="a text display in the map's corner"),
    Moment("comms", ("C4", "C9"), ("preset", "dreadnought-duel"), 14.0,
           ((2.0, "hail wraith Lower your shields and prepare to be boarded."),),
           note="the comms card while the channel is fresh"),
    Moment("activity", ("C1", "C8"), ("preset", "dreadnought-duel"), 20.0,
           ((2.0, "delegate helm"), (2.0, "evasive on")), note="the officers at work, the evasive banner"),
    Moment("conn", ("C8",), ("preset", "dreadnought-duel"), 12.0, ((2.0, "number one, you have the conn"),),
           note="an officer has the conn"),
    Moment("counsel", ("C5",), ("preset", "dreadnought-duel"), 20.0, ((18.0, "key o"),),
           note="the officers' counsel open over the map (O)"),
    Moment("stock", ("C13",), ("preset", "fleet-action"), 30.0, ((29.9, "key space"),),
           note="taking stock: Space on a running fight"),
    Moment("stock-duel", ("C13",), ("preset", "dreadnought-duel"), 40.0, ((39.9, "key space"),),
           note="taking stock in a duel"),
    Moment("tactic", ("C14",), ("preset", "dreadnought-duel"), 26.0, ((20.0, "key space"), (20.0, "key 1")),
           note="a chosen tactic's strip: goal, progress, check-in countdown"),
    Moment("check-in", ("C14",), ("preset", "dreadnought-duel"), 51.5, ((20.0, "key space"), (20.0, "key 1")),
           note="the tactic's officer reports, time slowed"),
    Moment("keys", ("I3",), ("preset", "dreadnought-duel"), 16.0,
           ((12.0, "key w"), (12.0, "key w"), (12.0, "key d"), (12.0, "key tab"), (12.0, "key r"), (12.0, "key x")),
           note="ship keys: W W D Tab R X (warp, course, target, aim and a scan, as the panels show them)"),
    Moment("input-tour", ("I3", "I4", "I5", "I7"), ("preset", "dreadnought-duel"), 30.0,
           ((5.0, "key w"), (5.0, "key w"), (5.0, "key w"), (6.0, "key a"), (6.0, "key a"), (7.0, "key tab"),
            (7.0, "key tab"), (8.0, "key r"), (8.0, "key r"), (9.0, "key x"), (10.0, "key e"), (10.0, "key 3"),
            (10.0, "key 3"), (12.0, "key v"), (13.0, "key g"), (14.0, "key g"), (15.0, "key ."), (16.0, "key ,"),
            (17.0, "key s"), (18.0, "key d"), (19.0, "key f"), (20.0, "key t"), (21.0, "key p"), (22.0, "key e"),
            (22.0, "key escape"), (23.0, "key q"), (23.5, "key F5 warp 6"), (24.0, "key f5")),
           note="every ship key, the wheel (E 3 3: Disable, Engines), speed keys, and F5 bound to 'warp 6' and pressed"),
    Moment("wheel", ("I5",), ("preset", "dreadnought-duel"), 10.0, ((9.0, "key tab"), (9.0, "key e")),
           note="the command wheel on the target (Tab, E), its labels in"),
    Moment("wheel-ring", ("I5",), ("preset", "dreadnought-duel"), 10.0,
           ((9.0, "key tab"), (9.0, "key e"), (9.4, "key 3")),
           note="the wheel's Disable slice opens its second ring (Tab, E, 3)"),
    Moment("voices", ("I9",), ("preset", "dreadnought-duel"), 8.0, ((7.0, "view speech"),),
           note="the Bridge voices page (Esc, Bridge voices; or `speak`)"),
    # the special battles (step 5): each at the moment its feature shows, the cycles found by playing them out
    Moment("cube", ("S1",), ("preset", "borg-cube"), 45.0, (), note="the Borg cube: hunt, its marks and relays"),
    Moment("cube-held", ("S1",), ("preset", "borg-cube"), 23.5, ((1.0, "number one, you have the conn"),),
           note="the cube's tractor beam holds the Trenton, draining her shields; drones aboard her"),
    Moment("cube-late", ("S1",), ("preset", "borg-cube"), 120.0, ((1.0, "number one, you have the conn"),),
           note="the cube later in the fight: adapted to our torpedoes, her relay found"),
    Moment("cube-critical", ("S1",), ("preset", "borg-cube"), 179.0, ((1.0, "number one, you have the conn"),),
           note="a strike through an opening: battery 3 wrecked, her drones dormant, her core critical"),
    Moment("romulans", ("S4",), ("preset", "romulan-ambush"), 30.0, ((1.0, "number one, you have the conn"),),
           note="cloaked Romulans"),
    Moment("boarding", ("S2",), ("preset", "pirate-hunt"), 42.3, ((1.0, "delegate all"), (1.0, "capture burglar")),
           note="our boarding party beams across to the Burglar through her facing shield"),
    Moment("captured", ("S3",), ("preset", "pirate-hunt"), 44.0, ((1.0, "delegate all"), (1.0, "capture burglar")),
           note="the Burglar taken: the prize joins our side"),
    Moment("fleet", ("S5",), ("preset", "fleet-action"), 60.0, ((1.0, "number one, you have the conn"),),
           note="a fleet action a minute in"),
    Moment("starfleet", ("C10",), ("preset", "dreadnought-duel"), 30.0, ((29.0, "view debrief"),),
           note="Starfleet's assessment, opened part way through"),
    Moment("debrief", ("C10",), ("preset", "fleet-action"), 40.0, ((39.0, "view debrief_details"),),
           note="the battle assessment behind it"),
    Moment("controls", ("C11",), ("preset", "dreadnought-duel"), 8.0, ((7.0, "view help"),), note="the Controls page (F1)"),
    Moment("menu", ("C11",), ("preset", "dreadnought-duel"), 8.0, ((7.0, "view menu"),), note="the battle menu (Esc)"),
    Moment("brief", ("C11",), ("preset", "dreadnought-duel"), 4.0, ((3.0, "view help_brief"),),
           note="the brief over the map at the start"),
    Moment("manual", ("C11",), ("preset", "dreadnought-duel"), 8.0, ((7.0, "view manual:torpedoes"),),
           note="the manual in battle (H), a page with a table and examples"),
    Moment("manual-coach", ("C11",), ("preset", "dreadnought-duel"), 30.0, ((29.0, "view manual:coach"),),
           note="the coach page, filled in from the battle"),
)


def pygame_console(m: Moment) -> str:
    """The Pygame screen's --console: orders, and '@N' for the cycles between them."""
    parts: list[str] = []
    now = 0.0
    for at, order in m.orders:
        if at > now:
            parts.append(f"@{at - now:g}")
            now = at
        parts.append(order)
    if m.at > now:
        parts.append(f"@{m.at - now:g}")
    return ";".join(parts)


def godot_script(m: Moment) -> str:
    return ";".join(["0:run"] + [f"{at:g}:{order}" for at, order in m.orders])


def battle_args(m: Moment, godot: bool) -> list[str]:
    kind, value = m.battle
    return [f"--{kind}={value}"] if godot else [f"--{kind}", value]


def shoot_pygame(m: Moment, out: Path, home: Path) -> None:
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", BEGIN_HOME=str(home))
    subprocess.run([sys.executable, "-m", "begin", *battle_args(m, False), "--size", f"{m.size[0]}x{m.size[1]}",
                    "--screenshot", str(out), "--console", pygame_console(m)],
                   env=env, cwd=TREK, check=True, capture_output=True, timeout=600)


def shoot_godot(m: Moment, out: Path, home: Path, godot: str) -> None:
    env = dict(os.environ, BEGIN_HOME=str(home))
    cmd = [godot, "--path", str(TREK / "godot"), "--resolution", f"{m.size[0]}x{m.size[1]}", "--audio-driver", "Dummy",
           "--", "--lockstep", *battle_args(m, True), f"--python={sys.executable}", f"--script={godot_script(m)}",
           f"--skip={m.at:g}", f"--quit-after={m.at:g}", f"--shot={out}"]
    subprocess.run(cmd, env=env, check=True, capture_output=True, timeout=600)


def pair(left: Path, right: Path, out: Path) -> None:
    from PIL import Image

    a = Image.open(left).convert("RGB").resize((SIZE[0] // 2, SIZE[1] // 2))
    b = Image.open(right).convert("RGB").resize((SIZE[0] // 2, SIZE[1] // 2))
    both = Image.new("RGB", (SIZE[0], SIZE[1] // 2))
    both.paste(a, (0, 0))
    both.paste(b, (SIZE[0] // 2, 0))
    both.save(out, quality=88)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--godot", default=os.environ.get("GODOT", "godot"), help="the Godot 4.8 binary")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", nargs="*", default=None, help="moment ids")
    args = ap.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    chosen = [m for m in MOMENTS if not args.only or m.id in args.only]
    lines = ["# Parity stills: Pygame left, Godot right", ""]
    for m in chosen:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            pg, gd = out / f"{m.id}-pygame.png", out / f"{m.id}-godot.png"
            shoot_pygame(m, pg, home / "p")
            shoot_godot(m, gd, home / "g", args.godot)
            pair(pg, gd, out / f"{m.id}.jpg")
        lines.append(f"- `{m.id}.jpg`: {', '.join(m.rows)} at cycle {m.at:g}"
                     + (f"; orders {'; '.join(f'{a:g} {o}' for a, o in m.orders)}" if m.orders else "")
                     + (f" ({m.note})" if m.note else ""))
        print(f"{m.id}: done", flush=True)
    (out / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
