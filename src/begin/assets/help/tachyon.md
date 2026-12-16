---
title: Tachyon detector torpedo
category: Ship systems
order: 4
aliases: tachyon, design, collaborate, invent, detector, detector torpedo, cloaked ships, find cloaked, tachyon spread, spread, fan
summary: Spock and Seven build a set of torpedoes whose bursts light up cloaked ships; fan them where she may be.
see: cloak, crew, torpedoes, talking, nebula
---
Your sensors can't see a cloaked ship at all. When you think one is out there, Spock and Seven of Nine can work together on torpedoes that carry a tachyon emitter instead of a warhead. Where it bursts, the particles scatter off any cloaked hull nearby and outline it for about 30 cycles, long enough to target it and fire.

## Asking for one

Talk to either of them, in your own words or the console:

```console
spock, there's a cloaked ship out there
seven, can you build a tachyon detector?
design tachyon
```

They take about 20 cycles with a full crew (longer if the ship has lost crew) and make a set of three. When they are ready, the rounds go into three tubes (empty ones if possible; a torpedo already in a tube goes back to the magazine), and they tell you which.

## Firing it

```console
tachyon spread talon
tachyon spread
tachyon 45 8000
tachyon gorkon
tachyon
```

- `tachyon spread <ship>` fires every detector you hold at once, fanned around where she should be by now: one on her dead-reckoned position, then one to each side of her track, in case she turned. Seven knows a Romulan stalks: a patient captain comes for you under the cloak, so against one the second round goes down the corridor between where she vanished and you, and the third to one side. The bursts overlap, so the fan leaves no gap, and with three rounds it sweeps a band about 30,000 units wide. With no ship named it goes for your target if you've lost her, else the nearest ship that has probably cloaked. When detectors are loaded and a ship has vanished, Seven offers the spread as a tactic. With science handed to the officers, Seven builds the set as soon as a Romulan is identified, before she ever cloaks (a build takes twenty seconds, and a duel is often over in forty), and fans it herself when the ship vanishes.

- `tachyon <bearing> <range>` bursts it at that point, which is what you want when you only have a guess.
- `tachyon <ship>` bursts it at a ship's last known position, which works well for a ship that just vanished.
- A bare `tachyon` aims at your current target's last position.

The burst lights up every cloaked ship within 6,000 units, and every ship hiding in [[nebula]] gas there, and the round can reach about 39,000 units. It does no damage. Once a round is fired, its tube goes back to loading ordinary torpedoes, and you can ask for another set.

## Where to aim

A ship that cloaks keeps moving, so aim a little ahead of where it vanished along its last heading. The science officer reports the last fix when a contact is lost. If you have ships in a fleet, only your ship needs to burst it: every ship on your side sees what the particles reveal.
