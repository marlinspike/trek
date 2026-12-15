# Words and choices made inside the Pygame screen

Everything the captain reads should come from the game, so that every screen says the same thing. Most of it
already does: log lines, officers' lines, readbacks, displays and proposals arrive as finished words in the
session's news and in the battle's picture (`src/begin/remote/feed.py`). This list is what the Pygame screen
still decides for itself: the 46 functions under `src/begin/ui/` that return text, found by their return type.
Drawing code also builds short labels inline; the parity board in phase 3 catches those screen by screen.

Before a second screen draws one of these, the function moves into a Pygame-free module (or its result joins
the picture), so both screens share it. Layout helpers stay with each screen.

## Battle screen: game words or game choices (move before phase 3 uses them)

| File | Function | What it decides |
| --- | --- | --- |
| ui/battle/stage.py | `pick` | which one card the map shows: counsel, proposal, comms, urgent, mission or subtitle |
| ui/battle/render.py | `_pick_card` | the same, for this frame |
| ui/battle/bridge.py | `preview_text`, `wheel_line_for`, `_with_pointing` | the order a preview or the command wheel will give |
| ui/battle_scene.py | `issue`, `ship_name` | an order line from a click; a ship's name as the screen shows it |
| ui/counsel_view.py | `_done_line` | the line when counsel's plan is done |
| ui/hud.py | `name`, five `tab_label`s | panel and tab titles |
| ui/orders_panel.py | `tab_label` | the Orders tab's title |
| ui/subtitles.py | `speaking` | which officer's line is showing |
| ui/tactical.py | `_hive_note` | the line under a Borg ship's name |
| ui/target_view.py | `soon`, `_tip` | "~25s" estimates; the schematic's tooltips |
| ui/wheel.py | `fill`, `_short` | the command wheel's entries |
| ui/battle/speech.py | `speech_summary` | the spoken-voices setting in words |
| ui/battle/voice.py | `voice_summary` | the voice-orders setting in words |

## Outside the battle (phase 4)

| File | Function |
| --- | --- |
| ui/menu_scene.py | `_key_label`, `roster`, `_side_name` |
| ui/settings_hub.py | `_short_name`, `_server`, `_address`, `_officer_set` |
| ui/tour_scene.py | `_enemy_words`, `_stop_title`, `_short` |
| ui/manual.py | `open`, `_page_text`, `titled` |
| ui/zoom.py | `label` |
| ui/app.py, ui/present.py | `started_with` |

## Layout and the screen's own business (stay with each screen)

`ui/theme.py` `fit`, `ui/officer_view.py` `_fit`, `ui/orders_panel.py` `_fit`, `ui/battle/common.py` `ratio`,
`ui/battle_scene.py` `_beam_style`, `ui/fleet_art.py` `sprite_name`, `ui/widgets.py` `_clipboard`.
