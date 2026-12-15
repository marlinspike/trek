# Begin : Trek

![The title screen: a Klingon battle cruiser decloaks and the Enterprise's torpedo bursts on its shields](docs/screenshots/title-klingon.png)

A real-time 2D tactical starship simulation in Python and pygame-ce, and my own bottom-up rebuild of a game I loved: *Begin: A Tactical Starship Simulation* (Clockwork Software, v1.65 with the Begin 2.0 appendix). It isn't a port. The simulation, AI captains, console, HUD, effects, sound and manual are all new code, written from scratch against Begin's published manual and its rules. Two sources made that possible, and I'm grateful to both. The original manual defined how the game should play. The [fireflyk64/begin](https://github.com/fireflyk64/begin) reverse-engineered reconstruction gave me the original ship statistics and decoded formulas, which I reimplemented so the fights feel like Begin's. Where my version departs from Begin, [docs/DEVIATIONS.md](docs/DEVIATIONS.md) says how and why. It is a personal, non-commercial fan project: see [LICENSING.md](LICENSING.md).

You command a starship from a top-down tactical map and a Begin-style command console. The core is Begin's: six shield sectors, phaser banks that hit harder up close, torpedoes with arming and proximity fuses, heat, power, probes and cloaks. Around it I've built a lot that Begin never had:

- a bridge crew who can fight the ship for you, take orders in plain words, and talk back;
- a bridge you command like a captain: officers read each order back, a command wheel on every ship, proposals you accept with a key, alert conditions, and orders you can speak aloud;
- named battle plans, recorded as you fight or written beforehand, and a coach that reads the fight;
- aimed fire at a ship's systems, and boarding parties that take and keep enemy ships;
- enemy captains you can hail, who are cowed or enraged by what you do to their allies, and who can be talked into surrendering or leaving;
- a campaign: tours of duty that link battle after battle, with a squadron that carries its scars;
- patrols: a random mission each time, from an ambush on two sides to a flagship behind her screen, a distress call, a convoy or a runner;
- officers you shape yourself in a config file, from a new name to a Worf who cooks for the crew, and whose trust in you grows across battles;
- an optional second language model just for the characters, for richer Klingon, Romulan and other alien speech;
- crew morale and hull repairs;
- every ship class drawn as a lit, detailed model, sharp on Retina and 4K screens, with weapon fire that lights the hulls around it;
- synthesised sound and effects, and a HUD that keeps to the essentials until you ask for more.

![Close quarters: the Enterprise's phaser banks on a Klingon battle cruiser, the beams stopping on her lit shield](docs/screenshots/close-quarters.png)

## A campaign Begin never had

Begin was a game of single battles: you fought, you won or lost, and the next fight started from nothing. The biggest thing I've added is the **tour of duty**, and it changes what the game is. You take a squadron of your own choosing out on a patrol of five or six stops, and nothing resets between them. The destroyer that lost half her hull at Tau Ceti limps into Kessik with whatever her crew could patch on the way. The torpedoes you spent on the raiders are not there for the dreadnought. A Klingon frigate your boarding party took is now flying in your line, and a ship you lose is gone for the rest of the tour. If the Enterprise falls, the tour is over.

Between stops you sit in the Ready Room over the patrol chart. The officer who knows the threat best briefs you, including what the enemy has learned about the way you fight: lean on aimed fire and boarding and their captains grow wary; run your magazines dry and they close in. Some stops ask you to decide, such as whether to put in for a refit while the enemy uses the same time. You can call Starfleet for reinforcements, and they arrive when the distance allows, not when you need them. Starbase stops come in waves, with a lull to dock and repair before the next one drops out of warp.

And the tour writes itself down. After each stop your bridge officers report on their stations, each captain in the squadron reports on their own ship, and your own entry is drafted for you to keep or rewrite. With a language model configured, the officers write in their own voices. The whole log is kept as Markdown you can edit, so a tour ends as a story of the patrol you actually flew. More on how it plays is under [Tours of duty](#tours-of-duty) below.

![The Ready Room: Worf's briefing, each officer's view of the next stop, and the squadron as Geordi expects it to arrive](docs/screenshots/tour-ready.png)

## Download and play

No Python needed: the [Releases page](https://github.com/marlinspike/trek/releases) has a ready-to-run game for Windows (`Begin-windows.exe`), Macs with Apple Silicon or Intel chips (`Begin-mac-*.zip`, holding `Begin.app`) and Linux (`Begin-linux-x86_64.tar.gz`). Download the one for your computer and open it. The builds aren't signed with a paid certificate, so the first launch needs one extra click: on Windows choose **More info**, then **Run anyway**; on a Mac, move `Begin.app` into Applications, open it, then allow it under **System Settings > Privacy & Security > Open Anyway**. The release notes walk through it.

The downloaded game keeps its settings in a `Begin config` folder beside itself (beside `Begin.app` on a Mac), never in your home folder. It holds the same plain text files as `config/` below, starts with a README and the example files, and the **Open config folder** button on the main menu opens it. You rarely need to: **Settings** on the main menu changes all of it from inside the game. The officers' language model is optional there too. Run from the project folder, the game keeps its settings in that folder's `config/`. It never writes to your home folder: a copy installed with `pip` and no project folder around it refuses to start and says so (set `BEGIN_HOME` to give it a folder).

Builds are made by GitHub Actions ([.github/workflows/release.yml](.github/workflows/release.yml), with the PyInstaller recipe in [packaging/](packaging/)). They run only when a version tag such as `v0.2.0` is pushed, which builds all four and publishes them as a release. They can also be started by hand (Actions → Build downloads → Run workflow, giving a version); ticking **replace** there deletes that version's existing release and tag once the new builds are ready, and publishes it again from the commit just built. The only check on pull requests and pushes to main is lint (`ruff check`, [.github/workflows/lint.yml](.github/workflows/lint.yml)); run the tests locally with `pytest` before pushing. trek's DevOps is managed by AI Software Factory.

## Run it from source

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
begin                      # or: python -m begin
```

You need Python 3.10 or newer. macOS's system `python3` is 3.9, which is too old, so install a newer Python first (for example from python.org or with `brew install python`) and create the venv with it. On 3.10, `tomli` is installed automatically. Any Python version with a pygame-ce wheel works. The install also brings [moderngl](https://github.com/moderngl/moderngl) for drawing through the graphics card; if your venv predates it, run `pip install -e .` again (without it the game still runs, drawing in software).

If `begin` works but `python -m begin` says `No module named begin`, the venv's `python` link points at a different Python from the one the game was installed into. That happens when a venv first made with macOS's Python 3.9 is upgraded in place. Check with `ls -l .venv/bin/python*`, then rebuild the venv with the newer Python (`python3.15 -m venv --clear .venv`, then reinstall), or just use the `begin` command.

Useful shortcuts:

| Command | What it does |
|---|---|
| `begin --preset border-incident` | Jumps straight into a preset battle (ids are in `src/begin/content/data/presets.toml`). |
| `begin --quick 42` | Starts seeded quick battle number 42: your ship against two enemies. |
| `begin --patrol 42` | Starts patrol number 42: one of five situations (ambush, wolf pack, second wave, escort, flagship) against a random enemy. |
| `begin --renderer software` | Draws without the GPU (see "Sharp screens and the GPU" below); `gpu` and `auto` are the others. |
| `begin --preset fleet-action --cycles 30 --screenshot shot.png` | Simulates 30 cycles headlessly and saves a screenshot. |
| `begin --tournament 20` | Runs 20 headless AI-versus-AI battles and prints a balance summary. |
| `begin --balance 8` | Fights every preset 8 times with AI captains on both sides and prints win rates. |
| `begin --tour-test 6` | Flies every tour of duty 6 times with the officers in command and prints how many were won. A tour with Borg in it is flown again with a scripted captain who fights the cube with guile (the `+guile` row). Add `--difficulty admiral` (or `ensign`) to either to play them at that level. |
| `begin --llm provider=ollama model=lfm3 think=off` | Saves the officers' language model settings. |
| `begin --llm-test` | Asks Spock one question through that model and prints the answer and timing. |
| `begin --llm log_prompts=on log_tokens=on` | Turns on the language model's debug logs in `config/logs/`. |
| `begin --llm-usage` | Prints the token totals: all time and the last ten games. |
| `begin --llm-voice-test klingon` | Hails an enemy captain of that race through the character voice model (or the main one) and prints the answer. |
| `pytest` | Runs the test suite. |

## Playing

### Before you start

The main menu sits over a slowly drifting starfield. Every so often the Enterprise glides across it in a slow straight line, from a new direction and a new distance each time, as if seen from a different vantage point, and on most passes she fires: a phaser volley from the saucer banks that face the unseen enemy, or a spread of torpedoes from the forward tubes. Then she is gone and the stars have the screen until the next pass. Every few passes she meets an enemy instead, the two taking turns: a Klingon battle cruiser decloaks off her beam, or a Borg cube slides out of a green transwarp conduit, drags a cutting beam across her shields, adapts to her phasers and finally breaks up under a heavier spread. The cube comes first, a few seconds after the menu opens; **K** and **B** call either one for her next pass. The menu's sound is quieter than the battle's. From the menu you can start a quick battle (**Enter**), a [patrol](#patrols) (**P**), a [tour of duty](#tours-of-duty) (**T**), a preset or a custom battle; change any setting on **Settings** (**S**; **D** opens it at how the game is drawn, see [Sharp screens and the GPU](#sharp-screens-and-the-gpu), and **V** at the second model for the characters, see [Language models](#language-models-optional)); and **Open config folder** takes you to your settings files. **Quick battle side** under the list picks the faction you command in quick battles and patrols, and **Difficulty** below it chooses Ensign, Captain or Admiral: fewer enemy ships with slower captains, the game as designed, or more ships with sharper ones (the Enterprise is a Dreadnought at every level). New to the game? The first tour, the **Shakedown Cruise**, teaches one part of the ship at each stop, with the officer for that stop talking you through it. Or open **Coach & training** (or **C**). That opens the coach before any battle, with a short training run: how to find and target the enemy, close the range, use torpedoes at long range and phasers up close, and keep a good shield toward them, each with the command to type. **Manual** (or **H**) opens the whole manual.

**Settings** (or **S**) changes the game's configuration without opening a file: display (renderer, interface size, glow), sound, the difficulty and the speed battles start at, the bridge style and its parts, speaking orders, the officers' language model and the character voice model (each with a **Test it** button), and your officers' names, ranks, traits and how they speak. Every change is saved at once to the same files in `config/` (`settings.json`, and `officers.toml` for the officers, where only the line you change is written, so your own comments and personas stay as they are).

![Settings, at the language model](docs/screenshots/settings.png)

![The main menu, with the Enterprise passing and firing a phaser volley](docs/screenshots/menu.png)

![The coach's training run, opened from the menu before a battle](docs/screenshots/manual-coach.png)

### The battle

Every battle starts paused. **Space** runs and pauses the clock, and **[** and **]** change the speed from 0.25× to 4×; one cycle is one second at 1×. You can give orders while paused. Press **F1** for the full controls and **H** for the manual.

Left-click a contact (or press **Tab**) to target it, and **R** cycles precision aim through propulsion, weapons, shields, power and sensors. Right-click the map to steer there, Shift + right-click a ship to pursue it, **W**/**S** change warp and **A**/**D** turn. **F** fires phasers, **T** torpedoes, **P** launches a probe and **X** scans the target. In the weapons panel, each weapon group can be Manual, Assisted or Automatic, and the **PD** button sets the point-defense doctrine.

**Hobble her, then decide her fate.** The Target panel draws the enemy as a schematic of her real systems (drives, weapons, shields, power, sensors, life support), each drawn as your last scan and your own hits showed it, with an estimate of her repairs since; what you haven't seen is drawn faint, never guessed at. Click a system to aim there. Aimed fire does little to her hull and what it breaks repairs slowly, so you can take her apart one system at a time, and the map marks a ship whose drives or weapons are gone. Once her engines are out, Worf asks for your orders with a card you answer with keys 1 to 4: demand her surrender, board her, finish her, or leave her and take the next ship. Boarding needs her shield facing us knocked out and ours facing her lowered; Worf thins her crew with phasers aimed at her life support first, then the boarding party beams across in the transporter's shimmer, and a captured ship fights on your side.

**Close in, it feels close.** When an enemy comes within 3,000 units the map eases in so the knife fight fills the screen, and eases back out once she is past 4,200 (Settings → Battle, Close-up fights). A ship destroyed, surrendered or captured briefly slows the battle so you see it happen (Settings → Battle, Dramatic moments), wrecks keep their scorch marks, and the last blast plays out before Starfleet's assessment opens.

The map shows what your sensors know and nothing more. A phaser bank lights up before it fires, then its beam races to the target and stops on the shield, or reaches the hull and throws sparks if it got through; Klingon and Orion disruptors fly as bolts. Torpedoes are drawn each nation's own way (a turning photon star, a harsh disruptor flare, a wobbling plasma ball) and leave a stream of sparks behind them, and an enemy round heading for you is ringed with its fuse radius. A shield facing that gives way bursts into sparks, breached hulls vent, shields ripple along the struck arc, ships leave engine wakes, shields light up where they're struck, hull hits burst into fire, a destroyed ship blows apart in a flash, fireball and shockwave with her hull torn into burning pieces, and the panel borders pulse red at red alert. When you pick a target, its brackets swing in from wide and close on it, then pulse gently while the lock holds. Zoomed out, every ship is a clean, solid silhouette you can recognise at a glance (a Klingon's pod on its long boom, a bird-of-prey's spread wings), with her speed line running ahead of her bow. Zoom right in on a Federation heavy cruiser and the map swaps the silhouette for the same lit, plated ship as the menu; every other class, the Enterprise's Dreadnought included, has lit art of its own.

![A phaser beam stops on the Wraith's shield while point defense lances a Klingon round; the rounds coming for us are ringed with their fuse radius](docs/screenshots/torpedoes.png)

### How much the HUD shows

The panels show what matters at a glance: warp, course, crew, hull, morale and shield arcs coloured by strength. Course and warp show where they are heading only while they are changing. Hover the mouse over the Own Ship panel to see every number (shield strengths, maximum warp, power in and out, the magazine), or type `hud detail` to keep them all on and `hud simple` to go back. Numbers ease to their new value instead of jumping, and flash briefly when they change: brighter for a rise, warmer for a fall.

![The same moment with `hud detail`: shield strengths, warp limits, power flow and the magazine](docs/screenshots/hud-detail.png)

### The console

Press **Enter** for a Begin-style console. Every command in the Begin manual works in its documented forms, such as `fire phasers 1 2 3 spread 10`, `lock all tubes on bluefin with a dispersion of 45`, `load launchers 1 prox 500 time 20` and `tell the agena to attack the zantha`. As in Begin, any word can be cut to a unique prefix, so `tor al` fires all torpedoes, and filler words such as "the" and "at" are ignored. The status commands (`report`, `damage`, `banks`, `tubes`, `shields`, `fleet`, `chart` and the rest) print Begin's text displays and keep them live in the corner of the map.

The remake adds `autoload`, `mode`, `pd`, `hud detail|simple`, `role`, `target <ship> <subsystem>`, `repair hull`, `evasive` (Federation ships dodge incoming torpedoes and then resume your course), `address crew <words>` to rally a shaken crew, `cease fire` (also `hold fire`, `stop firing`, or `seven, cease fire`) to stop every weapon and the officers' objectives until you fire again or say `open fire`, and `key F5 <commands>` to bind a key.

### Giving orders from the bridge

Every way of giving an order still works (keys, clicks and the console), and the bridge adds to them, the way orders are given on a starship's bridge. None of it takes anything away, and `hud bridge classic` puts the console back exactly as it was.

**Readbacks and subtitles.** The officer at each station reads your order back in a sentence built from the order itself ("Course 090, warp 6.", "Firing all phasers at the Hydra, aiming for her shields."), so a slip is caught at once. Nothing in a readback is guessed: it says what will happen. Officers' words show as subtitles low on the map, one voice at a time, each with their station's mark, placed so they never cover your ship or her target. They speak them aloud too, each in a voice cast for the part from the voices your computer has (Spock calm and exact, Worf deep and clipped, Chekov young and quick); enemy captains answer hails in voices of their own. It's off by default, because a quiet bridge suits most captains; Settings, Officers' voices, or `speak on` in battle turns it on, and sets what is said, how loud and who sounds like whom, and Piper's neural voices can stand in for the system's. The log keeps everything, in a **Bridge** column (who said what) and a **Computer** column.

**The command wheel.** Right-click a ship, or press **E** for your target, and pick an order. An enemy's wheel has eight slices always in the same places (Phasers, Torpedoes, Disable, Close to, Hail, Board, Elude, Target), so your hand learns where they are; a slice marked with a `›` opens a second ring (Disable: shields, weapons, engines or warp core), and keys **1** to **8** pick a slice too. Allies and your own ship have wheels of their own. Every slice is a console line, and the log shows it, so the wheel teaches you the console. Right-clicking empty space still steers, and Shift + right-click still pursues. `config/wheel.toml` makes the wheel your own.

**While you type.** The battle eases to a quarter speed (**tactical focus**: an amber edge on the map, the sound steps back) and runs again as soon as you press Enter, or after eight seconds without a key; `hud focus pause` stops it altogether instead. A faint line under the console says what Enter would do, and the map shows a ghost of it: the course, the ship. **Tab** finishes command, ship, officer and order names. With the mouse on a ship, "fire at her", "pursue him" or "scan that one" means that ship, and the log shows the line with her name in it. The orders you have given are drawn on the map as well: a tether to the ship you are pursuing or eluding, the course the helm is turning to, a tractor beam held, and HOLD FIRE while a cease fire stands.

![Typing an order: the battle at a quarter speed, the readback of the line under the console, and Spock proposing evasive manoeuvres](docs/screenshots/bridge-typing.png)

![The command wheel open on a Klingon dreadnought](docs/screenshots/bridge-wheel.png)

**Proposals.** Now and then an officer at a station you're running offers an order ("Torpedoes inbound, Captain. Evasive manoeuvres?"): **Y** makes it so, **N** belays it, or let it lapse. They are rare by design: one at a time, and an officer at most once a minute. While you type, only an urgent one shows, as a chip above the console that **Ctrl+Y** accepts.

**Alert conditions.** `alert red`, `alert yellow` and `alert green` each run a set of orders at once (out of the box, red raises all shields, sets point defense to balanced and turns autoload on) and show the condition at the top of the map. `config/alerts.toml` changes what each one does, and any console line works there, an order to an officer included.

**Orders you record.** `record <name>`, then fight, then `record stop` saves what you just did as a named order in `config/orders.toml`, tidied up: status displays and repeats are dropped, and pauses of two cycles or more become `wait` steps. `record last 3 as flank` saves the last three lines you ran. The **Orders** tab beside Contacts, Fleet and Crew holds every named order and key macro as a card: click one to run it, right-click to see its steps, or start a recording from its **Record** button.

![Worf proposes a target; condition red, recording an order](docs/screenshots/bridge-proposal.png)

**Command styles and trust.** Before a battle starts you can promise a way of commanding with `style <name>`, and win keeping it for a ribbon: `chair` (never hand a station or the conn to an officer), `book` (every order by its words, no fire, helm or warp keys), `silent` (no hails, never above warp 5), `green` (no proposals, no station handed over) and `iron` (win with the hull above 75%). Separately, each officer's trust in you grows as you fight together and is kept between battles and tours: Green, Steady, Trusted and Veteran. Each level changes something real: a Steady officer's proposals wait longer for your answer, a Trusted one may propose while you are typing, and a Veteran carries out an urgent proposal you leave unanswered. The Command tab shows where each one stands.

**Speaking orders.** Hold **Right Alt** (Option on a Mac), say the order and let go. What was heard goes to the console exactly as if you had typed it, so the parser (and the language model, if you have one) understands it, and the officer reads it back; an order that was misheard waits in the console for you to fix. Four speech engines can hear you, chosen on the voice page (`voice`):

- **Mac speech**, the Mac's own recogniser, on the Mac with no network. The game builds a small helper the first time, which needs Xcode's command line tools (`xcode-select --install`), and macOS asks once for the microphone and speech recognition.
- **Whisper on this computer**: [whisper.cpp](https://github.com/ggml-org/whisper.cpp)'s `whisper-cli` (on a Mac, `brew install whisper-cpp`), with a model the voice page downloads into `config/voice/models/`.
- **A Whisper server**: a `whisper-server` on this computer or another on your network (`voice server <address>`).
- **Cloud transcription**, an OpenAI-compatible service, with its key read from the environment (`OPENAI_API_KEY` by default) and never stored.

The page also picks the push-to-talk key and has a **Test** button that tells you what it heard and how long it took. A chat model such as one on Ollama doesn't hear speech itself: the speech engine hears, then the console (and your model) understands.

![The voice page: four speech engines, the push-to-talk key and a test](docs/screenshots/bridge-voice.png)

**How much of it you want.** `hud bridge full` is everything above (the default), `hud bridge quiet` keeps the tools but puts readbacks in the log, shows subtitles only when urgent and slows nothing down, and `hud bridge classic` is the console as it was. Each part can then be switched on its own (`hud wheel off`, `hud focus pause`, `hud proposals rarely`, `hud subtitles urgent`, `hud readbacks log`, `hud orders off`, `hud preview off`). In the game, `help bridge`, `help alert`, `help styles` and `help voice` cover all of it.

### Bridge officers

I brought my own favourite Star Trek characters onto the bridge. Begin never had officers you could talk to, so I picked the crew I'd most want beside me in a fight: Spock, Worf, Geordi La Forge and Seven of Nine.

Spock (helm), Worf (tactical), Geordi La Forge (engineering) and Seven of Nine (science) can run their stations for you (`delegate tactical`, `delegate all`, or the Command tab, which shows who holds each station and what they are doing, with Hand over and Take it buttons and one click to give every station away or take them all back), or take the whole bridge (`seven, take the bridge`; "I have the bridge" takes it back). Your own orders always override them for a few seconds, and they never retreat, surrender or self-destruct on their own. Talk to them by name, as in `spock, what do you recommend?` or `worf, fire all torpedoes`. Seven also takes standing objectives such as `seven, disable their shields`, and she and Spock can design a tachyon detector to find cloaked ships. Tell her to find one by name (`seven, find the talon`, or `hunt talon`) and she hunts until it shows, then targets it for you. When you need to run the engines hard, ask Geordi for all she's got (`geordi, give me all she's got`, or `boost`): he puts a team on the drives, which then run 40% longer before they overheat for the next 30 cycles, while every other repair goes at half speed until the team is back.

![Seven of Nine has the conn](docs/screenshots/bridge-crew.png)

Taking a station back is as quick as saying so. "I have nav", "I have weapons" (or fire, phasers, torps), "I have shields" or "I have sensors" takes that one station back from whoever has it and stands that officer down, and "I have the conn" takes every station. Taking the helm or the weapons back also ends any attack an officer is running. `stand down` (or `everyone stop`, `knock it off`, `belay all`) takes every station and the bridge back at once, holds fire and stops a running named order; `spock, stand down` or just `spock, stop` does it for one officer. Stops always stop: punctuation doesn't matter (`Cease fire!`), plain words work (`weapons cold`, `don't shoot`, `break off`, `never mind`), a stop can share a line with another order (`cease fire and take evasive action`), and an officer's answer still on its way from the language model is thrown away so nobody opens fire again after you said stop. One line can also speak to two officers at once: `worf, target their shields and spock, take the helm`.

Orders to cripple a ship rather than destroy her read the way you'd say them. "Target their shields", "take out their engines", "hit their shields" and "disable their shields" all mean the same thing: fire is focused on that system until it is out, and then it stops there. The ship is **spared**, so nobody on the bridge and not the fire computer shoots at her again, and your aim goes back to the hull, which is always the default. Name two systems ("target their shields and engines") and both are done in turn. "Target all their torps" does it to every enemy, one after another. Typos and possessives are fine (`target thier sheilds`, `target the other ship's shields`, or `target the orions' shields` for every Orion), and an allied captain told to disable a ship holds back from the kill too: Federation captains always, others when they're loyal and disciplined enough. To finish a spared ship, fire on her yourself or say `target their hull`, `destroy her` or `open fire`.

Two enemies at once? Split your fire. `split tubes 1-4 on the talon, rest on the wraith` (or "torpedoes 1 through 4 on the Talon and the rest on the Wraith", or "phasers on the Talon and torpedoes on the Wraith") locks each group on its own ship, and **F**, **T** and assisted fire send each one at its own target. "Worf, engage the Talon and the Wraith" hands it to him: he divides the tubes and banks by what each ship is in reach of (phasers on the near one and torpedoes on the far one, the tubes shared, or everything on a ship already crippled) and keeps re-dividing as they move. The Weapons panel tags each tube and bank with its ship's letter, and Worf will suggest it himself when two ships are in reach.

Every officer is yours to shape in `config/officers.toml` (copy `config/officers.example.toml`, whose example is a Worf who cooks for the crew): their name, rank and the names you can call them by, their **traits** and **response style** (how long, how formal, what tone), a whole new persona or a background, interests and quirks added to the one they have, and their own lines for any moment, including `idle` lines they say in quiet moments, when no enemy is in sight. The lines work without a language model; with one, the rest shapes how each officer talks. Officers answer from the battle state on their own, and a language model can give them their own words: see [Language models (optional)](#language-models-optional).

### Language models (optional)

You don't need a language model to play. Without one, every system in the game works: the AI captains, the officers running their stations, the coach, named orders written as console lines, and every console command. The officers still report and answer from the battle state, in lines written for them. The bridge's everyday words work too, with no model at all: "red alert", "hard to port", "punch it", "attack the Gorkon", "target the nearest enemy", "damage report", "zoom in", or "make it so" to take an officer's proposal. Your fleet answers the same way: "all ships, attack the Gorkon", "fleet, form up on me", or an ally by name, "Yorktown, defend me". "Her", "them" and "the target" mean the ship you have targeted, or the nearest enemy. `help plain-english` lists them all.

A model only adds a little colour and convenience:

- the officers answer you in their own words, in their own voice, and can chat about anything;
- you can type orders in plain English ("swing round and give them a full spread"). The model turns them into console commands, the parser checks each one before it runs, and it echoes them with a ≈ so you learn the syntax;
- plain-English steps in your named orders are translated once and remembered.

These are small jobs: short prompts, short answers. A small model running on your own machine is plenty. I play with **lfm3** on [Ollama](https://ollama.com), and it keeps up fine. Exact commands, abbreviations included, never wait for the model, and requests run in the background so a slow model never stalls the battle. If a line takes more than 20 seconds to interpret, the console says so and runs nothing. However long the battle runs, each request stays the same small size: every caller sends only its last few exchanges, the oldest are dropped to fit a fixed budget, and the unchanging part of each prompt (the rules and the command list) comes first so a model can reuse it rather than read it again. On Ollama the game sets the context window itself (8,192 tokens by default, `--llm context=<tokens>` to change it), because Ollama's own default can be too small and it cuts an overflowing prompt without a word.

**Local (Ollama).** Install Ollama, pull a model with `ollama pull <model>`, then point the game at it and try it out:

```bash
begin --llm provider=ollama model=lfm3 think=off
begin --llm-test        # asks Spock one question and prints the answer and timing
```

`think=off` turns off a model's long "thinking" step, which these jobs don't need. Add `base_url=http://<host>:11434` if Ollama runs on another machine.

**Cloud.** Use `provider=anthropic`, `openai` or `openrouter` with that provider's model id (`model=` is always required; the game has no default), and put the key in an environment variable: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `OPENROUTER_API_KEY`. Keys are never written to disk. The settings are saved in `config/settings.json`, and `BEGIN_LLM_PROVIDER`, `BEGIN_LLM_MODEL` and `BEGIN_LLM_BASE_URL` override them for one session.

**A second model for character voices.** You can add a second model that speaks only for the game's characters, so enemy captains sound more like their race: a Klingon who swears in tlhIngan Hol, a Romulan whose courtesy is a threat. The main model keeps every job that has to follow the rules (your plain-English orders, the console, judging a hail), and if the second model fails, the main one answers instead. Set it up under **Settings** on the main menu, in **Character voices** (or press **V** there), or from a terminal:

```bash
begin --llm character.provider=ollama character.model=<another model> character.for=captains,taunts
begin --llm character.factions=klingon "character.notes.klingon=Use a few words of Klingon, each followed by its meaning."
begin --llm-voice-test klingon    # hails a Klingon captain and prints who answered
begin --llm character=off         # back to one model for everyone
```

`for` picks the situations: `captains` (answering your hails), `taunts` (calling you unprompted), `officers` (answering you), `chatter` (their remarks in battle) and `log` (their parts of a tour's captain's log). `factions` and `officers` narrow it to some races or some officers, and `notes` adds a line to that character's prompt (`*` for all of them). `only` pins characters to the second model: everything they say goes there, and if it fails they answer offline rather than through the main model (`character.only=worf`, or the **Only this model** buttons on the page). The same keys as the main model work under `character.` (`base_url`, `think`, `timeout`, ...). It lives in `config/settings.json` under `llm.character`.

![Settings, at Character voices: a second model speaking for Klingon captains when they answer a hail or taunt you](docs/screenshots/character-voices.png)

**Watching what the model costs.** Two debug logs, both off by default, show exactly how hard the game is working the model:

```bash
begin --llm log_prompts=on log_tokens=on
begin --llm-usage       # all-time totals, then the last ten games, broken down by who asked
```

`config/logs/llm-prompts.log` records every request in full (the system prompt, the conversation and the reply) with its tokens in and out, who asked (an officer, the console, the captain's log) and how long it took. `config/logs/llm-tokens.json` keeps running totals and one entry per game (a battle, or a tour's captain's log between battles). The counts are the provider's own: Ollama's `prompt_eval_count` and `eval_count`, or the `usage` block from Anthropic, OpenAI and OpenRouter. When a reply has no counts (Ollama leaves the input count out when it reuses a cached prompt), they are estimated at four characters a token and marked as estimates. Turn either off again with `=off`.

### Named orders

Write a battle plan before the fight in `config/orders.toml`: a name and a list of console lines, with `wait N` between steps, "their" meaning whatever you have targeted, and officer orders as steps. In battle, `execute order beta-1` (or just `beta-1`) runs it, `orders` lists them and `belay` stops one (and ceases fire). Orders you `record` in battle are added to the same file, and the **Orders** tab shows them all as cards (see [Giving orders from the bridge](#giving-orders-from-the-bridge)). With a language model, plain-English steps are translated once and remembered in `config/phrasebook.json`, so the same words work at once next time.

![Named orders, from the shipped examples](docs/screenshots/orders.png)

### Allies and fleets

Click an ally to open the **Fleet** tab: escort, defend, attack my target, hold fire, run, withdraw, dock at a base, groups 1 to 3, beaming crew across and taking command of it. With an enemy targeted, the Target panel's **Tractor** and **Board** buttons lock a tractor beam and send a boarding party.

![A fleet action](docs/screenshots/fleet-action.png)

### How the AI fights

Enemy captains, and your allies, fight to their ship's strengths. Each one weighs its loadout against the target's: phaser banks and torpedo tubes on both sides, and how much punishment each hull and shield can take. A torpedo ship facing a phaser brawler holds its distance outside the enemy's banks (at least 1.3 times their reach) and works the tubes; it only closes once the target's scan shows its hull or shields failing. A ship with no tubes closes, because its banks are all it has, and a faster ship that is outgunned stays out of reach. When the shield facing the enemy drops below about a third, the captain turns a fresh one toward them. In AI-versus-AI testing over 420 battles this kept ships out of enemy phaser range noticeably more (27% of the time, against 32% before) and lifted survival in the big fights, for example Fleet Action from 86% to 93%.

They also have Begin's quick reflexes (snap shots at a ship boring straight in, running from a ship about to self-destruct) and dodge torpedoes they would otherwise fly into, as reliably as their skill and their crew allow. Many captains fight in their navy's own style: about half of Klingon captains charge in for a point-blank strike when it is worth it, break away to recharge and come again; about half of Romulans feint, turning to run (under cloak if they can) and then rounding on a pursuer with a full spread; and most Orions raid, making one fast pass and running out past your reach. Since the Enterprise is a Dreadnought in every battle, the enemy fleets are sized to give her a real fight: in balance runs with an AI captain flying her (`begin --balance 24`, 24 seeds a preset) she wins about seven presets in ten, 136 of 192, where she used to win 86% and finish most of them unscathed. [docs/DEVIATIONS.md](docs/DEVIATIONS.md#ai-captains) has the numbers.

### Damage, repairs and morale

Damage-control crews repair systems and now the hull too, slowly in space (up to 75%) and fully when docked; `repair hull` or `repair shields` sets the priority. Every crew has morale from 0 to 100, shaken by damage and losses and lifted by hits, kills and your `address crew`. It nudges repair speed, loading and accuracy, and a shaken AI crew gives up sooner. **I** (or a click on the hull diagram in the Own Ship panel) opens the damage assessment: every system where it sits in the hull, coloured by damage, with what the crews are repairing and the shields' strength around it.

![The damage assessment after a punishing exchange: hull at 61%, reactors and shields damaged, repairs under way](docs/screenshots/damage.png)

### Sharp screens and the GPU

On a high-density screen (a Mac's Retina display, a 4K monitor, Windows at 150% or 200%) the game draws at the screen's real pixel density, so text, hulls and beams are crisp instead of stretched. It does that through the graphics card with [moderngl](https://github.com/moderngl/moderngl), which also adds a soft glow round phaser beams, disruptor bolts and blasts and darkens the very edge of the map a little, like a viewscreen. Text and panels are never blurred or tinted. Phaser beams are drawn as clean anti-aliased strokes and torpedo glows as smooth round falloffs at any density.

Nothing is required. If OpenGL 3.3 isn't there (an old driver, a remote desktop, a virtual machine drawing on the CPU), the game uses pygame's own drawing as before. **Settings → Display** on the main menu (or **D**) shows what is drawing now and why, and lets you choose: *Automatic* (the default), *Graphics card* or *Software*, with a **Restart now** button since a window can't change renderer while it's open, and *Light and glow* on or off, which takes effect at once: weapon fire lighting the hulls near it, soft shadows under the panels, and (with the graphics card) the halo round weapon light. The choices are saved as `"renderer"` and `"bloom"` in `config/settings.json`; `begin --renderer ...` overrides them for one run.

### Sound

The game synthesises all of its sound when it starts. You only hear what you can see, panned to where it happens on the map. **M** mutes, `sound 40` sets the volume, and `sound phaser a` or `sound torpedo b` picks one of four versions of each (rays and buzzes, pulses and thumps). To use your own, drop `phaser.wav` or `torpedo.wav` into `config/sounds/` and it replaces the game's.

### Missions and counsel

Some battles carry a mission beyond holding the field. On a **rescue** a crippled ship of ours drifts with people aboard and a failing reactor: close to transporter range and lower the one shield that faces her, while a hunter goes for her and the rest come for you. On an **escort** a freighter sails for a point and cannot fight. On an **intercept** a runner makes for the edge of the sector with her report, already out on the flank, and a stern chase loses her. The mission card on the map shows how it stands, and a failed mission changes what happens later in a tour.

Press **O** for counsel and your four officers each lay out a way forward from the live fight, from their own station: Worf the sword, Spock geometry and the mind, La Forge keeping the ship alive to win, Seven knowing before striking. Every plan is a few console lines, rebuilt as the battle changes. Go all in on one with **1** to **4**, or click single steps from several; in testing over 210 battles both ways won. Aim it at a goal (`counsel disable all their engines`, `counsel kill all the borg cubes`) and each officer plans toward that instead. The battle slows while the panel is open, and **Space** stops it. Officers who want a ship fought at a range now say so with a hold-range order, `pursue gorkon at 9000`, which keeps her there instead of running off the map.

![Counsel during a rescue: four officers' plans on the left, the mission on one line at the top](docs/screenshots/counsel.png)

### After the battle

**Starfleet's assessment** reads the battle as Command will: the mission, the lives saved and lost on both sides, how you treated those who yielded, what it cost, a commendation when one is earned (the Karagite Order of Heroism, the Palm Leaf of Axanar Peace Mission, the Grankite Order of Tactics), and a line from each officer whose work showed. **Details** opens the full record: the score, your ship's record, every ship's damage and hits, and the officer who did the most for you.

![Starfleet's assessment after a rescue: everyone safe, a decisive victory and the Grankite Order of Tactics](docs/screenshots/assessment.png)

### Patrols

**Patrol** on the main menu (or **P**, or `begin --patrol <number>`) makes up a fresh single battle each time: one of five situations against an enemy picked at random, and the briefing at battle stations tells you which. An **ambush** puts a group on each side of the patrol lane, so turning to face one puts the other on your stern; a **wolf pack** is many fast, light ships spread out; a **second wave** drops out of warp once the first is beaten, or soon anyway; on an **escort** you have wingmen and the enemy has brought more to match; and a **flagship** is an enemy heavy behind a screen that makes you pay for going straight at her. The enemy is sized against your flagship, so it is a fair fight rather than an easy one: an AI captain flying the Enterprise wins about seven in ten, and Romulans are the hardest. Each patrol has a number in its title, and the same number always gives the same patrol.

![Patrol #1, an ambush: three Klingon escorts and a battle cruiser close from one side of the lane while a frigate comes in from the other, and the officers proposing targets and evasive manoeuvres](docs/screenshots/patrol-ambush.png)

### Tours of duty

**Tour of duty** on the main menu (or **T**) strings battles into a patrol. Pick your escorts within the tour's fleet budget, then fly stop after stop: every ship keeps her damage, casualties, empty torpedo racks and morale from one fight to the next, prizes you board join the squadron, and a ship you lose stays lost. Between stops you are in the Ready Room, over the patrol chart: an officer briefs you on the next stop (and on what the enemy has learned about how you fight), each officer gives their view of it in two sentences, you make the stop's decision, such as a refit that costs time, and Geordi shows how each ship will arrive after the crews patch her up on the way. You can call Starfleet for reinforcements there or in battle with `request reinforcements`; the ship drops out of warp after a delay, with her ETA on the map. Starbase stops come in waves, with a lull between them for docking.

After each stop your officers write up their stations, each captain reports on their ship, and your own entry is drafted for you to rewrite. With a language model configured, the officers rewrite theirs in their own voices. The log is kept as Markdown in `config/tours/`, and you can edit your entries there too. Enemy commanders who get away become rivals: they come back on later tours, sharper each time, and hail you by name. As your officers come to trust you, and as you bring tours home, you earn starting squadrons: named escort groups with a perk (veteran crews, a supply tender, or an extra call to Starfleet). Four tours ship with the game, a fifth is generated fresh each time (rising threat, two choices, and the enemy commander at the end), and your own go in `config/tours/*.toml` (see [docs/EXTENDING.md](docs/EXTENDING.md#a-tour-of-duty)).

![Assembling the squadron within the fleet budget](docs/screenshots/tour-squadron.png)

![The captain's log after a stop, written by the bridge officers and the squadron's captains](docs/screenshots/tour-log.png)

### The Borg

The Borg are not another navy. They don't bargain, retreat or surrender, and a hail gets the Collective's flat answer and nothing more. Every weapon that hurts them teaches the whole hive to shrug it off, their hulls grow back, and their drones beam aboard to turn your crew into more drones. Trading shots loses. You win by learning them first and then striking hard.

Seven of Nine knows the Collective from the inside, and she takes one duty at a time. She can tune your shields so their transporters can't lock on, keep scanning their ships, or remodulate your phasers before they adapt. Her gauge in the activity panel shows how far she has got. Halfway through a survey she finds the ship's **vinculum relay**. Destroy it and every drone aboard goes dormant: the ship goes dark, with no shields, no weapons and no healing. While she sleeps, hit her warp core and stand clear for the chain reaction, or send Worf across in the Galileo to plant charges. You can hail the shuttle while the team is out. Finish the survey and you have her shield harmonics, and harmonic torpedoes go straight through her shields.

Three presets teach it (a probe, a sphere and the cube), and **The Collective** is a tour built around it. The hive remembers your weapons from one stop to the next. Halfway through, you decide whether to break the Treaty of Algeron and fit Spock's cloak, built from Romulan salvage. If the drones take the Enterprise, the tour ends there.

The cloak refit fires from under her cloak, and the enemy sees only the flash where she fired. Any ship with a badly damaged warp drive vents plasma at warp, cloak or no cloak, and any sensor can follow it. Tell Seven to look for exhaust, and a cloaked ship leaking plasma shows as an exhaust contact: a rose-coloured wake ending in a wavering ring. Then have her program a torpedo to follow the trail, and it flies every turn she made. The same holds for you, so repair the drive, or cloak and go to full stop.

### The ships

Every class in the game, Federation, Klingon, Romulan and Orion, is drawn as a lit model: plated hulls with panel lines, lit windows, glowing nacelles and impulse engines, and the light always falling from the same side as she turns. You see them in the squadron screens and on the tactical map once you zoom in close; zoomed out, each becomes a single smooth silhouette of the same shape. The Klingon line follows the classic plan, a broad command pod on a long boom ahead of swept wings and nacelles, and their escort is a bird-of-prey with a disruptor cannon at each wingtip. Each picture is built from the same hull layout the game uses for weapon arcs and system damage, so what you see is where the phasers fire from and where the hits land.

![Every ship class in the game](docs/screenshots/fleet.png)

![Zoomed in on the tactical map: the Enterprise, two escorts and a pair of Orion raiders](docs/screenshots/fleet-close.png)

### The manual and coach

**[The Captain's Manual](docs/MANUAL.md)** is the whole game in one book. Its first part, *Command*, covers the powers you'll meet, your officers, how a battle works underneath, every way to give orders, the arsenal, tactics with a playbook for each enemy, and the moves no button tells you about. Its second part is the reference for every command. It is built from the same pages as the in-game manual and from the game's own data, and a test keeps it current.

`help` (or `man`) opens the in-game manual. It covers every command, grouped by station, with search, links and examples you can click into the console; `help tor` opens a command's page. `coach` reads your battle and suggests what to do next, most urgent first: whether the target is in your torpedo envelope, which warhead and proximity suit it, which shield to turn toward it. The manual is Markdown in `src/begin/assets/help/`, and a page of yours in `config/help/` replaces the bundled one.

### Hailing enemy captains

Every enemy ship has a captain with a temper and a stubborn streak of their own, and `hail <ship> <your words>` (or the **Hail** button on the Target panel, or "Worf, open a channel to the Gr'oth") lets you talk to them. Demand they surrender, tell them to leave, threaten them, bluff, or just ask who they are; offering fair terms such as decent treatment of prisoners makes a demand more persuasive.

What decides the answer is what they have watched happen. Every shield you collapse, every torpedo into an ally's hull and every ship of theirs destroyed or taken is seen by the captains still fighting. A cool-headed captain is cowed by it and grows readier to yield or withdraw, and a hot-headed one is enraged, fights harder and goes after your ship. Each loss also wears down their obstinacy, so even a stubborn Romulan comes round once they have seen enough. Klingons tend to rage, Romulans start very stubborn, and Orion pirates fold quickly. Their own damage, their crew's morale and the odds as they see them count too, and a bluff fails if their scans show your ship is battered.

A captain who surrenders lowers their shields and powers down their weapons. You can keep firing, and every hit goes straight into the hull. Or you can beam six or more across, and the ship is yours without a fight, her crew held as prisoners of war. Fire on a ship that has surrendered and the other captains stop trusting your terms. A captain who agrees to withdraw holds fire and leaves, and firing on them voids the deal.

The comms card in the top right of the map shows who is on the channel: their race's emblem, name and ship, their mood, our officers' read of their resolve, fear and anger, and the last words exchanged, with one-click demands under it. On the map, an enemy ship whose captain is enraged, shaken or wavering carries a small mark (a flame, a falling chevron or a wave), and a surrendered ship flies a white flag. Your science officer reads each answer for you, and Worf has advice about Klingons.

Without a language model the captains answer from lines written for their race and mood (`config/hails.toml` can change or add them). With one, the model plays the enemy captain: it reads your actual words, judges how persuasive they are, answers in character, and hails you on its own when the captain's mood turns. The battle still decides whether they agree.

On a tour of duty, word of how you treat a surrender travels ahead of you, making later captains readier to yield or more determined to fight to the end. Prisoners can be handed to Starfleet in the Ready Room for supplies and extra reinforcement calls, or offered back to an enemy over a hail in exchange for their withdrawal.

![Hailing: an Orion raider has surrendered and lowered her shields, while her shaken wingman carries a falling chevron on the map](docs/screenshots/hailing.png)

## Your config folder

Everything you set lives in the project's [`config/`](config/README.md) folder, which git ignores apart from its README and the example files:

| File | What it holds |
|---|---|
| `settings.json` | Window, speed, volume, mute, sound versions, chatter, custom battle choices, the renderer and *Light and glow*, the language model and the optional character voice model, the Bridge and voice settings, and your officers' trust and ribbons. The game writes it. |
| `officers.toml` | Your officers, shaped however you like: names, ranks, traits, response styles, personas, backgrounds, quirks and their own lines. |
| `orders.toml` | Your named tactical orders, including the ones you record in battle. |
| `wheel.toml`, `alerts.toml` | Your own command wheel and alert conditions (copy them from `src/begin/content/data/`). |
| `phrasebook.json` | Plain words the language model worked out once, remembered so they work at once next time. |
| `voice/` | The local Whisper models and the Mac speech helper, when you use them. |
| `hails.toml` | Your own lines for enemy captains, read over the shipped ones race by race. |
| `tours/` | Your tours of duty in progress (`<tour>.json`), their captain's logs (`<tour>-log.md`) and tours you write yourself (`*.toml`). |
| `sounds/` | Your own WAV files, replacing the game's sounds. |
| `begin2.key` | Begin 2.0 key macros. |
| `help/` | Manual pages of your own. |
| `logs/` | The language model's debug logs, only when you turn them on: every prompt and reply, and token counts per game and in total. |

API keys never go there: they come only from environment variables.

## Project layout

```
src/begin/
  content/   TOML data (ship classes, ordnance, factions, doctrines, hulls, presets) and its typed loader
  core/      angles, vectors, deterministic RNG
  sim/       the authoritative simulation: ships, systems, commands, events, observations, world, scoring
  ai/        ship computer (point defense, assisted/automatic fire) and Begin-derived AI captains
  console/   the command parser, Begin's text displays, plain-English translation and named orders
  help/      the manual library (Markdown topics) and the live coach
  crew/      bridge officers: delegation, officer AI, conversation, rapport, traits, the end-of-battle review
  tour/      tours of duty: the tours, the squadron between battles, reinforcements and the captain's log
  session/   one battle played for a captain, with no screen: clock, orders, officers, hails, news; the Session contract and orders as JSON
  remote/    the game as a server for screens in other programs: the battle's picture and changes, the methods, menus and tours, the socket (docs/protocol)
  llm/       optional LLM providers (Anthropic, OpenAI, OpenRouter, Ollama) on a background thread, the character voice router, and their debug logs
  assets/    fonts and the manual's Markdown pages
  ui/        pygame presentation of a Session: the GPU and software presenters, tactical map, HUD panels, command wheel, menus, effects, synthesised sound, microphone
  voice/     speech-to-text engines for spoken orders (Mac speech, whisper.cpp local or server, cloud)
  battle.py  builds a World with AI attached from a battle description
  modes.py   the game modes the main menu offers
godot/       the Godot screen (phase 2 of the move off Pygame): plays the game through the game server (godot/README.md)
config/      your settings, officers, orders, sounds, key macros and manual pages (gitignored apart from README and examples)
docs/        REFERENCE (mechanics digest), PLAN, ARCHITECTURE, EXTENDING, DEVIATIONS; protocol/ for writing a screen in another program
tests/       headless tests
packaging/   the PyInstaller recipe, release notes and the config folder a download starts with
tools/       content importer, the ship-art bakers (render_ship.py, render_klingon.py, render_fleet.py), the app icon and the frame-time bench (bench.py)
```

Start with [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the pieces fit together, and [docs/EXTENDING.md](docs/EXTENDING.md) to add ships, weapons, AI policies or HUD panels. [docs/DEVIATIONS.md](docs/DEVIATIONS.md) lists where the remake departs from Begin and why, and [LICENSING.md](LICENSING.md) covers the code, the original game and the fonts.
