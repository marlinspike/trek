# Game server methods

Protocol version 10. Written by `python -m begin.remote.reference` from the server's own tables; don't edit by hand. README.md in this folder explains how a screen connects and what each kind of message is for; schema.json describes every value in a picture and in the news.

## What the server sends

| Notice | Params | When |
| --- | --- | --- |
| `server.hello` | `{token, protocol, game, lockstep, step, battle, outside}` | the first message on a connection |
| `battle.started` | `{start, content, side, catalogue}` | a battle has begun; its full picture follows |
| `battle.picture` |  | {tick, full} for a whole picture, or {tick, changes} against the last one sent |
| `battle.news` | `{items}` | the officers' words, sounds, printouts and each tick's events, in order |
| `battle.ended` | `{why}` | the screens left the battle; the menu services are there again |
| `server.bye` | `{why}` | the server is stopping |

## Answered by the server itself

| Method | Params | What it does |
| --- | --- | --- |
| `screen.alive` | `{}` | nothing to say, but still here (real time: say something every few seconds) |
| `clock.step` | `{seconds}` | run the battle this far, 0 to 60 seconds (lockstep only); replies {tick, n} |

## Voice: spoken orders and the officers' voices

These work with or without a battle. The screen records the captain and plays Piper's lines; the server hears and speaks (remote/voice.py). It also answers `speak ...` and `voice ...` said at the console itself, with the notices below.

| Method | Params | What it does |
| --- | --- | --- |
| `speech.hear` | `{part}` | say a line in their voice |
| `speech.mute` | `{muted}` | the screen's mute: hush the officers' voices too |
| `speech.page` | `{}` | the Bridge voices page: the switches, and each officer's and race's voice |
| `speech.recast` | `{part, step}` | the voice before (-1) or after (1); it says a line; replies the page |
| `speech.set` | `{enabled?, speak?, captains?, volume?, rate?}` | change them; replies the page |
| `speech.uncast` | `{part}` | back to the voice cast for them; replies the page |
| `voice.hear` | `{audio, kind?}` | a spoken order recorded (base64 of a 16 kHz mono WAV, kind order or test); replies {seconds}, and voice.heard follows |
| `voice.ready` | `{}` | {enabled, engine, key, listen, problem}: whether spoken orders can be heard, and the push-to-talk key |

| Notice | Params | When |
| --- | --- | --- |
| `voice.heard` | `{kind, text, seconds}` | what a recording said (kind order, test or error) |
| `voice.say` | `{audio, volume, seconds}` | an officer's line to play (base64 WAV; Piper's voices only) |
| `voice.hush` | `{}` | stop the line being played |
| `voice.note` | `{text, tone}` | the answer to `speak ...` or `voice ...` at the console, for the log |
| `voice.ready` | `{enabled, engine, key, listen, problem}` | the voice settings changed |
| `voice.listen` | `{seconds}` | `voice test`: record this long, then send it as voice.hear kind test |
| `voice.page` | `{}` | `speak` alone at the console: open the Bridge voices page |

## Outside a battle: menus, settings, tours

These work whenever the server was started from its menu (`server.hello` says `outside: true`).

| Method | Params | What it does |
| --- | --- | --- |
| `battle.leave` | `{}` | leave the battle (a tour stop is written up) |
| `battle.start` | `{preset \| quick \| patrol, difficulty?, situation?}` | begin a battle |
| `game.menu` | `{}` | the presets, difficulty levels and the game's version |
| `settings.get` | `{}` | the settings a screen may read |
| `settings.set` | `{values}` | change settings, checked as the Settings page checks them |
| `tours.choose` | `{choice}` | the stop's decision |
| `tours.commission` | `{tour, escorts?, seed?, squadron?}` | begin a tour |
| `tours.edit` | `{entry, text}` | rewrite the captain's entry on a page of the log |
| `tours.launch` | `{}` | set course for the next stop and fight there |
| `tours.list` | `{}` | the tours of duty, each one's saved state, and the starting squadrons |
| `tours.log` | `{}` | the captain's log |
| `tours.prisoners` | `{}` | hand over the prisoners; replies with Starfleet's word |
| `tours.ready` | `{}` | the Ready Room |
| `tours.reinforce` | `{}` | ask Starfleet for reinforcements; replies with their word |
| `tours.reroll` | `{}` | another generated patrol in place of the one on offer |
| `tours.reserve` | `{ship}` | leave a ship at the starbase for a refit, or take her back |
| `tours.resume` | `{tour}` | pick up a saved tour |

## In a battle

These need a battle under way. Those marked \* change the game, so they go in the journal and a replay repeats them.

| Method | Params | What it does |
| --- | --- | --- |
| `channels.ally_report` \* | `{ship}` | ask an allied captain for a report |
| `channels.dismiss` \* | `{}` | close the comms card |
| `channels.hail` \* | `{target, words}` | hail a ship (null: everyone) |
| `channels.open` \* | `{ship}` | open a channel to a ship |
| `channels.show` \* | `{ship}` | bring up the comms card for a channel |
| `clock.set` \* | `{paused?, speed?}` | pause or run the battle, at 0.25 to 4 times |
| `crew.answer_check` \* | `{how}` | answer a check-in: next, keep or stock |
| `crew.counsel` \* | `{force?}` | each officer's plan from here |
| `crew.counsel_order` \* | `{words}` | tell the officers what to plan for, or null |
| `crew.follow` \* | `{plan, lines?}` | run a plan (by its number in the last counsel) |
| `crew.stock` | `{}` | taking stock: the fight read at a glance and three tactics, or null |
| `crew.tactic` \* | `{tactic}` | run a tactic (by its number in the last crew.stock) |
| `crew.tactic_check` \* | `{}` | the chosen tactic's check-in, once its time is up, or null |
| `display.bridge` \* | `{key?, value?}` | change a bridge setting ('hud wheel off'), or read them |
| `display.debrief` | `{rows?}` | the battle's debrief |
| `display.set` \* | `{chart_auto?, captain_typing?, busy_elsewhere?}` | how the screen wants the bridge to behave |
| `display.starfleet` | `{}` | Starfleet's assessment of the battle |
| `display.watch` | `{displays}` | the live printouts (Printout.live) the picture should carry |
| `help.contents` | `{}` | the manual's pages by category |
| `help.page` | `{id? \| query?}` | a page as blocks of styled text, live blocks filled in |
| `help.search` | `{words}` | the pages that mention every word, best first |
| `orders.accept_proposal` \* | `{choice?}` | yes to the waiting proposal; replies true if taken |
| `orders.belay_proposal` \* | `{}` | no to the waiting proposal; replies true if there was one |
| `orders.complete` | `{line}` | the line after one press of Tab, and the options |
| `orders.fire_phasers` \* | `{banks}` | fire these banks, or all with null |
| `orders.fire_torpedoes` \* | `{tubes}` | fire these tubes, or all with null |
| `orders.launch_probe` \* | `{}` | launch a probe at the target |
| `orders.order_ally` \* | `{ally, order, target?, value?}` | tell an allied ship |
| `orders.preview` | `{text, pointing?}` | what a line would do, parsed but not run |
| `orders.say` \* | `{text, pointing?}` | a line typed or spoken at the console; pointing is the ship under the mouse |
| `orders.style_check` \* | `{order?, why?}` | the captain did this by hand |
| `orders.submit` \* | `{order}` | an order in the wire format; replies with a problem or null |
| `orders.take_command` \* | `{ship}` | beam across and command her |
| `orders.toggle_reserve` \* | `{bank}` | hold a phaser bank back, or release it |
| `orders.understood` | `{line}` | null if the console understands it, else why not |
| `server.picture` | `{}` | a whole picture now; the next changes are against it |

## Errors

| Code | Meaning |
| --- | --- |
| -32700 | the body wasn't JSON |
| -32600 | not a JSON-RPC 2.0 request or notice |
| -32601 | no such method |
| -32602 | the params don't fit the method; the message says what does |
| -32603 | the method failed inside the game (a bug: the server's log has the trace) |
| -32001 | the method exists but can't be used now: no battle, no tour in hand, or clock.step in real time |

## Session members with no method of their own

The Pygame screen calls the session (session/interface.py) directly. Most members it uses are methods above under their group's name (`say` is `orders.say`); the rest are here, with where a screen finds them instead.

| Session members | Where instead |
| --- | --- |
| `allies`, `condition`, `counsel_goal`, `in_battle`, `in_command`, `inbound`, `lesson`, `live_chart`, `mission`, `named_orders`, `nearest_base`, `obs`, `observe`, `officer_activity`, `officer_name`, `officers`, `player`, `player_id`, `prefs`, `proposal`, `recording`, `repair_officer`, `running_order`, `ship_name`, `style`, `style_broken`, `tick_length`, `title`, `trust` | the picture |
| `acc` | the screen's own clock, from the picture's tick |
| `close` | the server closes the battle when the last screen goes |
| `comms` | the picture; channels.show and channels.dismiss |
| `find_officer` | the screen looks in the picture's officers |
| `finish_tour` | the server, when the screen leaves a tour stop (battle.leave) |
| `help_context` | help.page fills a page's live blocks from it |
| `join_tour` | the server, when a tour stop begins (tours.launch) |
| `situation` | the picture's mission |
| `subscribe` | the news |
| `tactic_view` | the picture's tactic |
| `update` | the server keeps the battle's clock |
