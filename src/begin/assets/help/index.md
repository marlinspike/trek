---
title: Welcome aboard
category: Getting started
order: 0
aliases: index, contents, home, help
summary: How to use this manual, and where to start.
---
This manual covers every command, how each weapon works, and how to win. Open it at any time with **H**, or by typing `help` or `man` in the console. To go straight to one command, type `help <command>`. Short forms work here too, so `help tor` opens the torpedo page.

> **Coach** The [[coach]] page reads the battle you are in and tells you what to do next: whether your target is inside your torpedo envelope, which torpedo and proximity setting suit it, and which shield to turn toward the enemy.

## Start here

- [[welcome-aboard|The captain's manual]]: the powers, your crew, how a battle works, and how to win, in nine chapters.

- [[first-battle|Your first battle]]: a five-minute walkthrough.
- [[controls|Keyboard and mouse]]: every key.
- [[console|The command console]]: how commands are typed, shortened and combined.
- [[fire|Fire]]: everything you can shoot, and how.
- [[weapons-guide|Choosing weapons]]: torpedo and probe types compared, with live numbers.

## What the remake adds

Begin's commands all work as written. On top of them:

- [[crew|Bridge officers]] who run stations for you, [[conn|take the whole bridge]], and [[talking|talk back]], with traits and a response style you can change.
- [[bridge|The bridge]]: officers who read your orders back, a command wheel on every ship, proposals you accept with **Y**, and [[voice-orders|orders you speak aloud]].
- [[alert|Alert conditions]], [[styles|command styles and your officers' trust]].
- [[orders|Named tactical orders]]: a battle plan written before the fight or recorded during it, run with one word.
- [[patrol|Patrols]] and [[tour|tours of duty]]: a fresh mission each time, or battles linked into a campaign.
- [[hailing|Hailing enemy captains]], who can be talked into surrendering or leaving.
- [[missions|Missions]] with a goal beyond holding the field: rescue a stricken ship's people, get a convoy through, stop a runner.
- [[taking-stock|Taking stock]]: press **Space** and the map shows the whole fight, what each enemy is doing, and three tactics to choose from.
- [[counsel|Counsel from the bridge]]: press **O** and each officer lays out a plan from the live fight, or toward a goal you name.
- [[display|Sharp drawing on Retina and 4K screens]], with weapon light on the hulls.
- [[plain-english|Orders in plain English]] with a language model; exact commands and short forms like `tor al` always run at once.
- [[llm|Language models]], including an optional second model for character voices: richer Klingon, Romulan and other alien speech.
- [[repair|Hull repairs]] and an engineer who can direct the crews, [[morale|crew morale]] and `address crew`, and [[helm|evasive manoeuvres]].
- [[sound|Sound]] with a choice of phaser and torpedo sounds, or your own WAV files.
- [[after-battle|Starfleet's assessment]]: the mission, lives, conduct and cost, a commendation when one is earned, and a line from each officer.
- The [[coach]], which also runs a training session from the main menu before your first battle.

## Using this manual

- Type anywhere in this window to search. Press **Enter** to open the best match.
- Click a link to follow it, and press **Backspace** or **‹ Back** to return.
- Lines marked **›** are example commands. Click one to put it in the console, ready to edit and send.

```console
help fire
man tor
coach
```

## Editing the manual

Every page is a Markdown file. You can change the wording, add tips, or write new pages without touching the code. The path of the page you are reading is shown in the bottom-right corner of this window.

- The bundled pages live in `src/begin/assets/help/`.
- To keep your own versions separate, put `.md` files in the project's `config/help/` folder (or in the folder named by `BEGIN_HELP_DIR`). A file there replaces the bundled page with the same name, and new files become new pages.
- Pages reload automatically when the files change.

The page format is described in [[writing-help|Writing help pages]].
