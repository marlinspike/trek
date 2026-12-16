# Writing a screen for BEGIN : TREK

The game can run with no window of its own, as a server that another program draws and commands. The Pygame
window is still the game's screen and its release; the server exists so that a second screen (a Godot one, in the
plan) can be built and compared against it, and so that two players could one day share a battle. This folder is
what someone writing such a screen needs:

- this guide: how a screen starts the game, and what passes between them;
- [methods.md](methods.md): every message and method, written from the server's own tables;
- [schema.json](schema.json): a JSON Schema for every value in a picture and in the news, written from the game's
  dataclasses (`python -m begin.remote.schema`);
- [screen-wording.md](screen-wording.md): the words and choices the Pygame screen still makes for itself, which
  must move into the game before a second screen can say the same thing.

`python -m begin.tools.screen` is a complete screen in about 150 lines of Python, printing what it hears and
sending what you type. It is the reference: when this guide and that screen disagree, the screen is right.

## Starting the game

The screen starts the game, not the other way round, so the screen owns its lifetime.

1. Listen on a TCP port (`127.0.0.1:0` lets the system choose one).
2. Make a one-time password, at least 16 random bytes.
3. Start `python -m begin --serve` with `BEGIN_SCREEN=host:port` and `BEGIN_TOKEN=<password>` in its environment.
   Add `--preset <id>`, `--quick <seed>` or `--patrol <seed>` to go straight into a battle, or nothing to start at
   the menu. `--difficulty ensign|captain|admiral` sets the level; `--lockstep` hands the clock to the screen.
4. Accept one connection. Its first message is `server.hello`; check that its `token` is your password and its
   `protocol` is one you know, and close the connection if not.

When the screen closes the connection or its process ends, the game ends too: it notices a closed socket at once,
and checks every second that its parent process is still the one that started it. A screen that is alive but has
nothing to say should send `screen.alive` every second or so; after three seconds of silence in real time the
game takes it to have hung.

Everything the game writes (settings, tours, the journal of each battle) stays in its project folder, as with the
Pygame game. The screen should never write the game's files itself: change settings with `settings.set`.

## Messages

Each message is a header, `Content-Length: <bytes>\r\n`, a blank line (`\r\n`), then that many bytes of UTF-8
JSON: the base protocol of the Language Server Protocol. Inside is JSON-RPC 2.0. A message with an `id` is a
request and gets a reply with the same `id`; one without is a notice and gets none. The game's own messages are
all notices. A message over 8 MiB, or a header over 1 KiB, ends the connection.

## The menu

Outside a battle the screen works the menus with the `game.*`, `settings.*`, `tours.*` and `battle.start`
methods. `battle.start {preset: "fleet-action"}` begins a battle; `tours.commission`, `tours.ready` and
`tours.launch` fly a tour of duty stop by stop, worked by the same code as the Pygame tour screen, so a tour
flown through the server writes the same log and career, letter for letter (tests/test_remote_outside.py).

## A battle

When a battle begins the game sends `battle.started`: how it was started, a digest of the game's content, the
screen's side, and the **catalogue**, everything a screen needs to draw ships it has never seen (ship classes with
their hulls, the layout of each class's systems, torpedoes, probes, faction colours, the rules' numbers). Then:

- `battle.picture` with `full`: everything this side's screen shows, at one tick. Only what this side knows is in
  it: a cloaked enemy is not, and an enemy's systems are
  there only as far as our scans and hits have shown them. Positions are in game units; times in seconds.
- `battle.picture` with `changes`, as the battle moves: only what changed since the last picture sent to this
  screen. A dict that changed in part lists its changed keys, keys that went away are listed under `"$removed"`,
  and anything else is sent whole. Apply them in order to your copy, recursively. If you ever lose your copy,
  `server.picture` sends a whole one.
- `battle.news`: what happened, in order: log lines (with a tone such as `warn` or `good`, which the screen maps
  to a colour), officers speaking, sounds to play, printouts, prompts, and each tick's events (hits, launches,
  explosions) for the screen to animate. Each item's `kind` is its class (`Line`, `Voice`, `PhaserFired`); the
  few with a kind of their own carry it as `what` (a `Voice` is a `readback`, `proposal`, `report` or `hail`;
  `OrdnanceDestroyed` says `torpedo` or `probe`). Protocol 1 dropped those, so screens need protocol 2.

Words a screen shows are worded by the game, so every screen says the same thing. Since protocol 4 each contact
carries `note`, the line under her name on the map ("FIRING SOLUTION · 12s", "lost 8s", "ENGINES OUT · BLIND",
"OUR 12 ABOARD", a Borg ship's state) with a `tone` and a font `weight`, and `our_boarders`. Since protocol 5
each of our ships carries her helm's standing order (`helm_mode`, `helm_target`, `helm_keep`) and who has the conn
(`conn`), so a screen can draw the captain's pursue or elude tether as the Pygame map does. Since protocol 6 each
of our ships carries her map `label` ("Yorktown · docked", "Uranus — destroyed") and the `lines` under it (our
warp and CLOAKED, an ally's standing orders, a shuttle's away team, "boarders aboard: 3"), notes like a contact's,
where `inline` puts a note on the same line as the one before. Both `orders.say` and `orders.preview` take
`pointing`, the ship under the mouse, so "fire at him" means her. Since protocol 7 the side panels' words come from the game
too (`console/hud_words.py`, `console/target_words.py`): each of our ships carries `panel` (the torpedo, repair,
morale, power and point-defence lines with their tones and tooltips) and `ally_summary`, her tubes carry `state`
and `arc`, a scanned contact's systems carry `aim` and `tip` and the contact her schematic's `rows`, and the
catalogue carries the panels' fixed tooltips (`tips`) and the career styles' names (`styles`).

The screen commands with the battle methods: `orders.say {text: "red alert"}` is a line typed at the console,
exactly as the Pygame console takes it, and the officers answer in the news. `orders.fire_phasers`,
`orders.accept_proposal`, `clock.set` and the rest are the buttons and keys. When the screens leave
(`battle.leave`), the game sends `battle.ended` and the menu methods work again.

## Voice

Spoken orders and the officers' voices work through the server, so a screen needs no speech engine of its own
(remote/voice.py; protocol 3 and later). While the captain holds the push-to-talk key (`voice.ready` says which, and whether
the engine can hear), the screen records the microphone; on release it sends the recording as `voice.hear
{audio}`, base64 of a 16 kHz mono 16-bit WAV, between 0.35 and 15 seconds. The engine chosen in the Voice settings
hears it, with the battle's ship and officer names as hints, and the server sends `voice.heard {kind, text,
seconds}`. What to do with the words is the screen's, as on the Pygame screen: ask `orders.understood {line}`; if
that finds nothing wrong, log the words and run them with `orders.say` (so the journal has them); if it does, leave
them in the order line to be fixed. A misheard order is never guessed at.

The officers speak when the Speech settings say so (off by default): the server says every `Voice` line, each new
proposal and every warning. The computer's own voices speak on this computer by themselves; Piper's voices are
sound, so each line comes to the screen as `voice.say {audio, volume, seconds}` to play, and `voice.hush` cuts it
short. The screen's mute sends `speech.mute {muted}`. `speak ...` and `voice ...` at the console are answered by
the server, which keeps the settings: it changes and saves them and sends `voice.note {text, tone}` for the log,
`voice.ready` when the key or engine changed, and `voice.listen {seconds}` for `voice test`.

## The clock

The game keeps the clock: in real time it steps the battle in fixed sixtieths of a second, however fast the screen
draws, and catches up after a stall at most twelve steps at a time. A screen that draws at a different rate should
move ships smoothly between pictures itself. The Godot screen draws one tick behind and blends between the last two
pictures (godot/world/motion.gd), which needs only positions: our own ships carry `x`, `y`, `course` and `warp`,
and contacts carry `vx` and `vy` as well.

With `--lockstep` the battle moves only when the screen says `clock.step {seconds}`, and the reply comes after
that much battle has been played and sent. Tests, the pressure checks (`python -m begin.tools.server_check`) and
video capture use this, so the same start and the same orders give the same battle every time.

## Falling behind

A screen that reads slowly misses pictures but never news: when the game has more than 256 KB waiting for a
screen it stops sending it pictures, and once it has caught up it sends changes against the last picture that
screen actually got. Above 32 MB waiting, it gives up on that screen. A screen should still read its socket
promptly and draw the newest picture it has.

## Replays

Every battle the server plays is written to `config/logs/journal-*.jsonl`: how it began, then each order with the
step it arrived in. `begin.remote.server.replay(path)` plays it again and gives the same battle, which is how a
bug seen on another screen can be reproduced in Python.

## Several screens

The server can hold several screens at once, each bound to a side and each sent its own picture, so a second
monitor, or later a second player, costs one more picture a tick, and nothing assumes the screens are on the same
machine. For now `--serve` connects to the one screen that started it, and a battle has one side's session:
sharing a battle between two players needs a session for each side, a shared pause and a way to admit the second
screen, which a later phase will add.
