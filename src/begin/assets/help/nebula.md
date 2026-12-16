---
title: Nebulae
category: Sensors and status
order: 5
aliases: nebula, nebulae, cloud, gas, gas cloud, dust cloud, ion cloud, devron, hide, hiding, shroud, impulse, blind, sensors blind
summary: Clouds of gas that hold every ship to impulse and hide what is inside them from ship sensors.
see: probes, tachyon, chart, helm, cloak
---
Some battles are fought beside a nebula, a cloud of gas bigger than the whole field of a normal battle. It shows on the map as a slow, faintly glowing shape with its name at its top edge. Two things happen to a ship inside it.

**Impulse only.** Her best speed falls from her own maximum at the edge to warp 3 in the core. A fast dive carries her some way in before she slows. Nobody can leave the battle from inside a cloud.

**Sensors are blind to the gas.** Ship sensors see nothing of a ship deep in a nebula, at any range, even point-blank. A sensor line that crosses the gas is blocked too, so a ship inside sees nothing outside, and a ship behind the cloud is hidden from one in front of it. In the thin outer fringe (the first 5,000 units), a ship shows only as a hazy, unidentified contact.

The rule holds for both sides. When you vanish into the gas, the enemy has only the ring at your last fix, and you have only theirs.

## What does see into the gas

- **A sensor probe close by.** A Data-2 probe sees any ship within 4,000 units of it, gas or no gas, and every ship on your side sees what it sees. Load them with `load launchers pxd2` and fire them into the cloud on a course (`fire probes 1 course 80`) or at a lost contact's last fix (`fire probes 1 at gorkon`). A Data-2 has no warhead, so it doesn't stop at the first ship it passes: it flies on, watching, until its 30 cycles run out.
- **A tachyon burst.** A [[tachyon]] detector round lights every ship within 6,000 units of its burst, cloaked or in the gas, for 30 cycles. Your torpedoes can home on her while she shows.

Torpedoes fired into the gas fly to the last position your side knows. Point defense in the gas can only see incoming rounds through a probe, so torpedoes are deadlier there, for both sides.

## Using it

```console
course 80
warp 6
load launchers pxd2
fire probes 1 course 80
tachyon 80 20000
```

- **Break contact.** Outgunned, run for the gas. Once you are deep in, they lose you, and you can patch the ship while nothing is shooting at you.
- **See them before they see you.** A probe ahead of you in the gas gives you her position without giving away yours.
- **Strike from outside.** With a probe or a burst lighting her, fire torpedoes from beyond the cloud at her engines and weapons, then go in at impulse to finish her.

The **Shroud** battle puts four Klingon battle cruisers against the Enterprise beside the Devron nebula.
