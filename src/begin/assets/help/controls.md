---
title: Keyboard and mouse
category: Getting started
order: 1
aliases: controls, keyboard, mouse, shortcuts, hotkeys, hud, detail, display
summary: Every key and mouse action in battle, and the keys of the main menu.
see: console, keys
---
## Time

| Key | Action |
|---|---|
| **Space** | While the fight runs: take stock (stop it and read it on the map, with three tactics on keys 1 to 3); press again to go back to the fight. During an officer's check-in: take stock. While paused: run. See [[taking-stock|Taking stock]]. |
| **1** / **2** at a check-in | Take the officer's next tactic / keep at this one. See [[taking-stock|Taking stock]]. |
| **[** and **]** | Slower or faster: 0.25×, 0.5×, 1×, 2×, 4×. One cycle is one second at 1×. |

## Helm

| Key or mouse | Action |
|---|---|
| **W** / **S** | Warp up or down by one |
| **A** / **D** | Turn 15° to port or starboard (hold **Shift** for 5°) |
| Right-click the map | Steer toward that point |
| **Shift** + right-click a ship | Pursue it |

## Weapons and targeting

| Key or mouse | Action |
|---|---|
| Left-click a ship, or **Tab** | Select a target (**Shift+Tab** goes backwards) |
| **R** | Aim at a subsystem: propulsion, weapons, shields, power, sensors |
| **F** | Fire phasers |
| **T** | Fire torpedoes |
| **P** | Launch a probe at the target |
| **X** | Scan the target |
| **V** | Cycle the point-defense doctrine |
| **G** | Raise or lower all shields |

## Bridge

| Key or mouse | Action |
|---|---|
| Right-click a ship, or **E** for your target | Open the command wheel. See [[bridge]]. |
| **1**–**8** with the wheel open | Pick a slice |
| **Y** / **N** | Make an officer's proposal so, or belay it |
| **Ctrl+Y** while typing | Accept the urgent proposal shown above the console |
| **O** | Open or close the counsel: each officer's plan from here. See [[counsel]]. |
| **1**–**4** with the counsel open | Go all in on that officer's plan |
| **Tab** while typing | Finish a command, ship, officer or order name |
| Hold **Right Alt** (Option on a Mac) | Speak an order; let go to send it. See [[voice-orders]]. |

## View

| Key or mouse | Action |
|---|---|
| Mouse wheel, **+** / **−** | Zoom (or type `range 8000`) |
| Drag, arrow keys | Pan the map |
| **C** | Centre on your ship and follow it |
| **Q** | Show phaser arcs |
| **I** | Damage view |
| **M** | Sound on or off. See [[sound]]. |
| Mouse wheel over the log | Scroll the console log |

## Console and help

| Key | Action |
|---|---|
| **Enter** or **/** | Open the command console. See [[console]]. |
| **↑** / **↓** in the console | Previous and next commands |
| **H** | Open this manual |
| **F1** | Open this page |
| **F2–F8, F10–F12**, **Ctrl+letter** | Run a key macro. See [[keys]]. |
| **Esc** | Close the counsel, the open window or text display, or open the battle menu |

## How much the panels show

The panels show what matters at a glance: warp, course, crew, hull, morale, and shield arcs coloured by strength. The Own ship panel's **Torpedoes** line says how many tubes are loaded and with what ("6/8 loaded · MK7 · 34 left") on every window size, and its **PD** button sets point defense. In the Weapons panel each tube names the torpedo it holds, green and with a full bar when loaded, amber and filling while it arms, "—" when empty and DMG when damaged; the count under **Tubes** is how many are loaded. On a short window the Target panel, and then the Weapons panel, become tabs at the bottom of the column, so nothing runs off the screen. Hover over the Own ship panel and it shows every number: shield strengths, maximum warp, power in and out, the magazine. Numbers ease to their new value instead of jumping, and flash briefly when they change: brighter for a rise, warmer for a fall.

| Command | What it does |
|---|---|
| `hud detail` | always show every number |
| `hud simple` | back to the essentials (hover a panel for the rest) |
| `hud` | say which it is |


## The main menu

| Key | Action |
|---|---|
| **Enter** | Quick battle |
| **P** | Patrol |
| **T** | Tour of duty |
| **C** | Coach & training |
| **H** | The manual |
| **F1** | This page |
| **S** | Settings (**D** opens Display, **V** Character voices) |
| **K** | The Enterprise's next pass meets a Klingon battle cruiser, which decloaks and fights her |
| **B** | Her next pass meets a Borg cube, which comes out of a transwarp conduit, trades a few salvos with her, adapts to her phasers and is destroyed |
| **Esc** | Quit: press it twice, so one Esc too many never ends the game (the **Quit** button needs only one click) |

Each button shows its key at its right end.

Left alone, the menu shows a pass that meets an enemy every few passes: the Borg cube first, a few seconds after the menu opens, then the Klingon and the Borg taking turns.

### The title screen of the new (Godot) screen

The new screen opens on the same title, drawn in 3D: the Enterprise sails past the nebula, now and then dropping out of warp in full view or jumping to warp with a flash and a streak of light, and trading phaser fire and torpedoes along the way. Every few passes she meets an enemy, in turn:

- **The Borg cube** comes out of a green transwarp conduit, sweeps her shields with its cutting beam and fires a caged torpedo. Her phasers hit its hull, then hit a green wall once it adapts, and her last torpedoes set off a chain of fires that breaks it apart.
- **A Klingon battle cruiser** decloaks beside her and opens fire with disruptors and torpedoes. Her phasers flare on its shields; it comes about and fires every gun at once. She holds a phaser on its shields until they fail and the beam sets its hull burning, then a salvo of torpedoes starts fires inside it and it breaks in three.
- **A strike**: she drops out of warp onto a Klingon cruiser waiting under cloak, destroys it, and goes back to warp.

Her passes keep clear of the title and the menu. The keys are those of the menu above, with **Enter** for a quick battle, **P** for a patrol, **K** and **B** to call up the Klingon and the Borg, and **Esc** twice to quit. The new screen's menu has only Quick battle, Patrol and Quit for now; the rest of the menu is in the classic screen.
