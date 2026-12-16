---
title: The bridge
category: Getting started
order: 5
aliases: bridge setting, hud bridge, subtitles, readback, readbacks, focus, tactical focus, wheel, command wheel, proposals, proposal, make it so, preview, completion, tab, pointing, him, her, that one, map orders, full, quiet, classic
summary: Giving orders the way a captain does: officers read them back, a wheel on every ship, proposals you accept with Y.
see: console, orders, alert, styles, voice-orders, crew
---
Every way of giving an order still works: keys, clicks, the console. The bridge adds to them.

## Readbacks and subtitles

Every order you give through the console (and the wheel, a proposal or your voice, which all go through it) is read back by the officer at that station, in a sentence built from the order itself: *"Course 090, warp 6."*, *"Firing all phasers at the Hydra, aiming for her shields."* If what you hear back isn't what you meant, say it again.

Officers' words show low on the map, one voice at a time, with their station's mark: helm a chevron, tactical a diamond, engineering a hexagon, science a ring. The log keeps every word in two columns: **Bridge** (who said what) and **Computer** (everything else).

Some words go only to the log, because the map already shows them. An officer flying the ship or working a job says each step as it starts ("Opening the range from the Cromoer to 4,400"), and that step is the line on the officers' card at the top left, so it isn't said again across the bottom of the map; only a step you may need to act on, dodging torpedoes, comes up as a subtitle. The same goes for the officer with the conn calling targets to the rest of the bridge ("Mr. Worf, concentrate on the Freen"): the brackets on the map show it, and the log has the words.

## One card at a time

A big fight is when you most need a calm screen, so the map shows one card at a time, in this order: the counsel when you open it, an officer's proposal waiting for your yes or no, the comms card while you are talking to a captain or one is shaken enough to be talked round, an urgent warning, the mission card when the mission has news, and then the officers' everyday lines. Whatever isn't the one waits: a subtitle goes to the log (which keeps every word), and the mission and comms cards fold to a single line at the top right. Rest the pointer on the mission's line to see the whole card, or click the comms line to bring the channel back. A captain who taunts you unprompted stays on that one line, with the words in a subtitle and the log: a taunt isn't worth a quarter of the map.

## Names in a crowded fight

Every ship's name looks for a clear place beside her: to the right, to the left, at a corner, or a row further out, with a faint line back to her. It keeps clear of other names, other hulls and the cards on the map, and keeps the same side while that side stays clear, so names don't hop about. Your own ship, your target and the ally you've selected always have their name; a ship with nowhere clear to put hers goes without (she's still drawn, and the contacts list has her). Ships flying in close formation share one name (*"Wraith (DR)  +3"*), and when the map is crowded, the names of ships far from yours fade, so the fight near you stands out.

## The command wheel

Right-click a ship (or press `E` for your target) and pick an order. Eight slices, always in the same places for an enemy: Phasers, Torpedoes, Disable, Close to, Hail, Board, Elude, Target. Rest on a slice with a `›` for its second ring. Keys `1`-`8` pick a slice too. Your own ships and your own ship have wheels of their own.

Every slice is a console line, and the log shows it, so the wheel teaches the console. Right-clicking empty space still steers; Shift+right-click still pursues. Make the wheel your own in `config/wheel.toml` (copy it from the game's `content/data/wheel.toml`).

## While you type

The battle eases to a quarter speed while you type an order (**tactical focus**: an amber edge, the sound steps back), and runs again as soon as you press Enter, or after eight seconds without a key. Under the console, a faint line says what Enter would do, and the map shows a ghost of it: the course, the ship. `Tab` finishes the word you're typing: a command, a ship, an officer, a named order.

Point and say: with the mouse on a ship, "fire at **her**", "pursue **him**" or "scan **that one**" mean that ship. The log shows the line with her name in it.

## Proposals

Now and then an officer at a station you're running proposes an order: *"Torpedoes inbound, Captain. Evasive manoeuvres?"* `Y` makes it so, `N` belays it, or let it lapse. While you type, only an urgent one shows, as a chip above the console: `Ctrl+Y`. They're rare: one at a time, an officer at most once a minute.

## The Bridge setting

| Command | What it does |
|---|---|
| `hud bridge full` | everything above (the default) |
| `hud bridge quiet` | readbacks in the log only, subtitles only when urgent, no focus, no proposals |
| `hud bridge classic` | the console as it was: "acknowledged", nothing more |
| `hud wheel on\|off` · `hud focus slow\|pause\|off` · `hud proposals often\|rarely\|off` | one part at a time |
| `hud subtitles all\|urgent\|off` · `hud readbacks voiced\|log\|off` · `hud orders on\|off` · `hud preview on\|off` | |

The setting is kept in `config/settings.json`.
