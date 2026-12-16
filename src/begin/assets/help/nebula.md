---
title: Nebulae
category: Sensors and status
order: 5
aliases: nebula, nebulae, cloud, gas, gas cloud, dust cloud, ion cloud, devron, hide, hiding, shroud, impulse, blind, sensors blind, silent, silent running, run silent, picket, probe nebula, glimpse, blind salvo, ambush in the gas
summary: Clouds of gas that hold every ship to impulse and hide what is inside them from ship sensors.
see: probes, tachyon, chart, helm, cloak
---
Some battles are fought beside a nebula, a cloud of gas bigger than the whole field of a normal battle. It shows on the map as a slow, faintly glowing shape with its name at its top edge. Two things happen to a ship inside it.

**Impulse only.** Her best speed falls from her own maximum at the edge to warp 3 in the core. A fast dive carries her some way in before she slows. Nobody can leave the battle from inside a cloud.

**Sensors are blind to the gas.** Ship sensors see nothing of a ship deep in a nebula, at any range, even point-blank. A sensor line that crosses the gas is blocked too, so a ship inside sees nothing outside, and a ship behind the cloud is hidden from one in front of it. In the thin outer fringe (the first 5,000 units), a ship shows only as a hazy, unidentified contact.

The rule holds for both sides. When you vanish into the gas, the enemy has only the ring at your last fix, and you have only theirs.

## What does see into the gas

- **A sensor probe close by.** A Data-2 probe sees any ship within 4,000 units of it, gas or no gas, and every ship on your side sees what it sees. A ship running silent shows to it only within 2,000.
- **A tachyon burst.** A [[tachyon]] detector round lights every ship within 6,000 units of its burst, cloaked or in the gas, for 30 cycles. Your torpedoes can home on her while she shows.
- **A glimpse.** A sharp science crew close in (within 8,000) now and then catches a fleeting fix on a ship moving through the gas: a rough, unidentified contact for about three seconds, long enough to launch a spread. The better your sensors and your crew's spirits, the nearer you are and the faster she moves, the likelier it is. Against a ship running silent it is next to impossible. The enemy's crews glimpse you the same way, by their own skill.

Torpedoes fired into the gas fly to the last position your side knows. Point defense in the gas can only see incoming rounds through a probe, so torpedoes are deadlier there, for both sides.

## Sensor probes that stop and listen

A sensor probe sent to a place coasts there, stops, and listens for two minutes before it goes dark. A stopped probe is quiet: an enemy ship notices it only within 1,500 units. You don't need to load Data-2 probes first; the launcher swaps one in.

| Order | Short | What it does |
| --- | --- | --- |
| Seven, probe the nebula | `probe neb` | Three probes into the nearest gas, 7,000 apart: first to where you lost ships in it, then to the thick gas nearest you. |
| Probe the Gorkon | `probe gor` | One probe to where you lost her, if that was in the gas. (Out of the gas, `probe gor` still fires a probe at her.) |
| Probe bearing 62, range 12,000 | `probe 62 12000` | One probe to that point. |
| Drop a picket | `picket` | One probe parked 1,500 off your port beam, to hear what you can't. |
| Find the Gorkon | `hunt gor` | Seven sends probes to her last fix and out to each side of her track, waits on them, and bursts a tachyon round if one is built. |

## Hiding

| Order | Short | What it does |
| --- | --- | --- |
| Take us into the nebula | `hide` | The helm runs at cruise speed (as fast as the drives hold without overheating) for the nearest deep gas, then slows to warp 1. Any other helm order calls it off. |
| Rig for silent running | `silent` | Warp 1 at most, active scans off: a probe must come within 2,000 to see you, and glimpses all but stop. SILENT shows beside your warp under the ship's name while it lasts. A helm order faster than warp 1 ends it, as does `silent off`. |

## Using it

```console
hide
silent
probe neb
picket
hunt gorkon
```

- **Break contact.** Outgunned, run for the gas (`hide`). Once you are deep in, they lose you, and you can patch the ship while nothing is shooting at you. Go silent and only a probe that all but touches you will find you.
- **See them before they see you.** Probes stopped in the gas give you her position without giving away yours.
- **Strike on the fix.** The moment a probe or a glimpse shows her, Worf will urge a spread: she may be gone again in seconds. Then go in at impulse to finish her.
- **The counsel knows the gas.** Your officers propose running for it when you're outgunned, going silent once inside, probing for ships you lost there, and striking a fresh fix.

## Enemy captains in the gas

The enemy is as blind in the gas as you are, and each navy deals with that its own way. When you vanish, they lose you at your last fix, and give you a few seconds' grace before they start looking.

| Navy | When you vanish into the gas | When they are beaten |
| --- | --- | --- |
| Klingon | Holds off the edge nearest your last fix, sends sensor probes after you, and now and then puts a blind salvo into the gas where you should be (three at most until he finds you again). Goad him first and his blood takes him straight in after you. | Often runs for the gas to lick his wounds. |
| Romulan | Waits at the edge with probes, and seldom follows you in. Before a fight she may slip into the fringe of a cloud near you, go silent, and fire first from the gas when you come within reach (or when her patience runs out). | Usually runs for the gas. |
| Orion | Doesn't follow; he'll take an easier prize. | A hurt raider runs for the nearest gas, goes quiet, and slips away if you don't find him. |
| Starfleet allies | Go in after the enemy with probes ahead of them. | Sometimes take cover in the gas. |
| Borg | Never enter a cloud. The hive waits at its edge and fires into it at your last fix. | They don't run. |

Whatever navy, a fix changes things. The moment one of their probes or a glimpse finds you, they know where you hide, and any captain willing to enter the gas comes in after you. A captain hiding in the gas runs silent and holds his fire, unless you blunder within phaser range of him: then he takes the shot.

- **Their probes give them away.** Science calls it when enemy sensor probes come into the gas while you are hidden. A probe on its way to listen shows on the map as a diamond; once stopped, it is hard to see. Move off before it settles, or go silent so that it must all but touch you.
- **They don't give up.** Their probes aim at where you should be by now, along your last track, and the longer you stay missing the wider they search, each ship sweeping its own part of the gas. Sitting still at warp 1 only buys time: they will find you. Go silent, turn once you're out of sight, or use the time to strike first.
- **A beaten enemy in the gas isn't gone.** Probe for him before he slips out the far side.

The **Shroud** battle puts four Klingon battle cruisers against the Enterprise beside the Devron nebula.
