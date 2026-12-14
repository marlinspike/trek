---
title: Targeting
category: Weapons
order: 7
aliases: target, t, tgt, designate, subsystem, subsystems, aim, warp core, life support, precision fire
summary: Select a target, and aim at a part of it.
see: lock, scan, fire, split-fire
---
Your target is the ship your weapons and the fire computer concentrate on. Click a ship, press **Tab**, or use `target`. On the map its brackets swing in and close on it, then pulse gently while the lock holds.

```console
target gorkon
target #7
target gorkon warp core
aim life support
aim hull
target off
```

## Aiming at her systems

Add a system to aim at part of the target, or say `aim <system>` once she is targeted. You can aim at:

- **shields** (shield generators): a destroyed generator leaves a permanent hole in her shields, which your transporters can beam through once it faces you.
- **warp core** (`power`, reactors and batteries): without power her shields fail, and then her life support.
- **life support** (`crew`, the crew decks): every aimed hit that lands kills a slice of her crew.
- **weapons**, **phasers**, **torpedoes**: her phaser banks and torpedo tubes.
- **engines** (`propulsion`, warp drives and impulse).
- **sensors** (sensors and computer), and **cloak**.

Press **R** to cycle through them, or pick them in the Target panel (below). Aimed fire only works on hits that get through her shields, so knock the facing shield down first. Each hit that gets through goes for what you aimed at, keeps after a system it has already hurt, and does only about a third of the usual damage to her hull (a fifth when aimed at life support). Torpedoes carry your aim too, though a warhead is less precise than a phaser. A system knocked about by aimed fire takes her crew about three times as long to repair in space, so what you knock out stays out. A shot that misses its mark is a single stray hit somewhere else. Accuracy is best close in, with a narrow phaser spread (`spread 10`) and a fresh `scan`. Fire at the hull (`aim hull`) when you simply want her destroyed.

## Her systems in the Target panel

The Target panel draws her from above, as your sensors know her, with every system where it sits in her hull, and beside it a row for each part you can aim at: **Hull**, **Engines**, **Weapons**, **Shields**, **Warp core**, **Sensors**, **Life support**, and her **Cloak** or **Tractor** if she has one. Click a system on her schematic, or its row, to aim at it; click it again to go back to her hull. The system you are aiming at is ringed in amber.

Each row says how that part of her stands: **3/5** whole, **OUT** when nothing of it works, or how many you have hurt. A dot is green when whole, amber to red as it is hurt, and a cross when wrecked; a hollow ring is a system you know nothing about yet. Hover any of them for its name and state.

The picture is only what your side has seen. A **scan** shows everything at once. Between scans, your own hits show what they damaged, and the rows keep count of her repairs the way Spock would: **back in ~25s** is the estimate of when her crews will have the first of those systems mended. Systems your aimed fire wrecked come back slowest, and a cloaking device can't be mended in space at all. An estimate is only an estimate: her engineers may surprise you, and a fresh scan settles it.

Once you know she is hobbled, the map says so under her name, in red: **ENGINES OUT** (she can't run), **WEAPONS OUT** (she can't fight back), **BLIND** (her sensors are gone), and **DEAD IN THE WATER** when she can neither run nor fight. Your tactical officer calls each of those the moment it happens, and your science officer warns you when she gets her engines back. Every system you wreck flares where it sits on her hull, and once the map is close enough to show her art, each badly hurt system stays marked on it as a charred spot with a small ember, so you can see at a glance where she is broken. When a proud captain first finds her ship helpless, she says so on the open channel, in her own people's voice.

## When she can't run

The moment you know her engines are out (she can't run, though she may still shoot), your tactical officer asks what becomes of her, low on the map, with four choices:

1. **Demand her surrender**: a [[hailing|hail]] demanding she strike her colours. A captain whose ship is dead in the water (no engines and no weapons) is more afraid than her damage alone would make her, but a proud captain with most of her hull still whole may refuse; your officer reads her answer for you.
2. **Board her**: the `capture` order, handed to your tactical officer (see [[disable]]). The number is the boarding party your transporters would send.
3. **Finish her**: the `destroy` order, handed to your tactical officer.
4. **Leave her**: turn to the nearest other enemy, or hold fire if she was the last.

Press **1** to **4** (or click one); **Y** takes the first, **N** belays all four, and you won't be asked about her again for a while. The choice waits longer than an ordinary proposal, and it goes away by itself if she surrenders, is taken, or is destroyed. If you have handed the tactical station to an officer, they don't ask.

While a boarding party is aboard her, the map says **OUR 125 ABOARD** under her name, and the Target panel shows the fight for her decks: our people against her crew as last scanned, with a bar. Each party is seen going across the way a transporter looks: our people dissolve into columns of glittering light on our hull, a faint line of glints crosses, and the columns gather and glow on hers as they materialise, then fade as they become solid. The light is the colour of the transporter that sends them: Starfleet blue-white, Klingon amber-red, Romulan green.

## Dramatic moments

When a ship is destroyed, surrenders or is taken, the battle slows to under a third of its speed for about a second and then eases back to the speed you set, so the moment registers before the fight moves on. It never stops the battle and never touches the pause. Turn it off in Settings > Battle > **Dramatic moments**.

> **Tip** To toy with her, keep her hobbled: knock her engines out, watch the estimate, and put another aimed volley into them just before her crews finish. A ship that can't run and can't fight is yours to decide: hail her for her surrender, board her, or finish her.

> **Tip** `capture <ship>` hands the whole job to an officer (see [[disable]]). To do it yourself: aim at her **shields** until a generator is destroyed, then at her **life support** until her crew is gone, then turn that hole toward you and [[transport|board]] her. Spare her **engines** if you mean to keep her: warp drives are the slowest system to repair, and a destroyed one has to be rebuilt from nothing.
