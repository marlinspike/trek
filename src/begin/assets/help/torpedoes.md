---
title: Torpedoes
category: Weapons
order: 2
aliases: tor, torp, torps, torpedo, torpedoes, tubes, tube, envelope, proximity
summary: Long-range warheads with proximity fuses. Types differ in speed, punch and reach.
see: fire, loading, lock, weapons-guide, coach, split-fire
---
Torpedoes are fired from **tubes**. They fly in a straight line at a fixed speed (plasma torpedoes home in) and explode when they pass within their **proximity** distance of a ship. Unlike phasers, their warhead does not weaken with range, apart from plasma, which fades as it travels.

On the map a torpedo is a pulsing point of light with a fading trail behind it, so you can see where a spread is heading at a glance.

## The torpedo envelope

A torpedo is harmless until it has flown long enough to **arm**, and it self-destructs when its time fuse runs out. Together these set the band of ranges where a shot can work:

- **minimum range** = arming time × closing speed. Fire closer than this and the torpedo passes the target before it arms.
- **maximum range** = (arming time + time fuse) × closing speed.

If you order a volley when every target is inside the minimum range, the ship refuses it and keeps the tubes loaded: the reply names the range to open to. Open the range, or close in with phasers instead (a narrow spread such as `fp all s 10` hits much harder up close). Officers holding the weapons station make their own call.

The closing speed includes the target's own motion. A ship charging at you shrinks the minimum and stretches the maximum; a ship running away does the opposite. The [[coach]] works this out for your current target.

> **Tip** Torpedoes miss more often the farther they fly, because the target has longer to change course. The nearer half of the envelope gives the best hit rate.

## Torpedo types

{{torpedo_table}}

- **Warp** is the torpedo's speed: faster torpedoes arrive before the target can react, and reach farther.
- **Warhead** is the blast strength. Shield-bore warheads damage shields but not the hull.
- **Arms at** and **Reach** are the envelope against a stationary target.
- **Max prox** is the widest proximity fuse the type allows.
- **Reload** is how many cycles a tube takes to charge for the next torpedo.

## Firing

```console
fire all torpedoes
fir tor 1,2,3
torp all
ft at gorkon
```

## Loading, proximity and type

Tubes reload by themselves (**autoload**). Use `load` to change the proximity, `autoload` to change the torpedo type, and `unload` to empty a tube so it can be reloaded with new settings. The Weapons panel shows each tube by number with the torpedo in it (MK7, green with a full bar) or the one it is arming (amber, the bar filling); the Own ship panel's **Torpedoes** line sums it up: tubes loaded, the mark, and how many torpedoes are left in the magazine.

```console
load tubes prox 400
load tubes 1 2 350
autoload tor mk8
unload tubes 1 2
disable tubes 3 4
enable all tubes
```

> **Coach** A torpedo bursts the moment its target comes within the proximity distance, and its blast fades to nothing at the edge of its reach: 50 × the warhead (a little more for Federation designs), so 920 units for a Mark 7. At proximity 800 a Mark 7 bursts near that edge and barely scratches the target. At 460 it delivers about 70% of its punch, and at 200 nearly 90%. A wide proximity still catches nimble ships, so the [[coach]] suggests a setting that balances the two (half the blast reach at most).

## Shields soak up hits

A shield facing the blast absorbs damage up to its strength before anything reaches the hull, and each hit drains it by only a fraction of what it absorbed. Heavy ships such as the Klingon Dreadnought have shields strong enough to swallow whole volleys. After each volley the log tells you what happened ("Hits on Wraith: 8, all absorbed (shield 1 now 87%)"). Keep hitting the same shield until it collapses, or turn to strike a weaker one; a `scan` shows them all.

## Leading and dispersion

Tubes locked on a ship aim where it will be, using its speed and course. A **dispersion** angle fans a salvo around that point. Against a ship that is jinking, a fan gives one or two hits instead of a clean miss.

```console
lock all tubes on gorkon
lock tubes 1 2 on gorkon 0
lock all tubes on gorkon with a dispersion of 30
```

To put some tubes on one ship and the rest on another, `split tubes 1-4 on gorkon, rest on talon`; see [[split-fire]].

You can also fan a single salvo as you fire it, without changing the locks. The angle is the whole width of the fan, centred on the lead point, with the torpedoes evenly spaced across it:

```console
fire all torpedoes spread 10
fire tubes 1 2 3 4 at gorkon fan 20
```

Pick the angle with the proximity fuse in mind. Each torpedo already bursts anywhere within its proximity of the target, so a fan only helps once its width at the target's range is more than that. At 6,000 units, 2° spans only about 210 units, well inside a Mark 7's 800 proximity, so it changes nothing. 10° spans about 1,050 units and 20° about 2,100: wide enough to cover a sharp turn, with the torpedoes about 1.4° and 2.9° apart in an eight-tube salvo. Too wide a fan leaves gaps between torpedoes bigger than the proximity, and a target in a gap is missed by all of them.

## Status

```console
tubes
```

The table shows each tube's charge, lock, mark, contents and proximity. A tube shown at 100% loads its torpedo on the next cycle.
