---
title: Giving an officer the bridge
category: Crew
order: 1
aliases: conn, take the bridge, you have the bridge, i have the bridge, command, the conn, hand over command
summary: Let Spock, Seven, Worf or La Forge command the whole ship, and take it back whenever you like.
see: crew, talking, tachyon
---
Any of your officers can take command of the whole ship. They run every station at once, with their own personality, while you watch, step in on the decisions you care about, or take the bridge back.

```console
seven, take the bridge
spock, you have the conn
conn worf
I have the bridge
conn captain
```

- **Giving it:** tell an officer to take the bridge (or the conn, or command), or type `conn <officer>`.
- **Taking it back:** say "I have the bridge" (to anyone, or to nobody in particular), type `conn captain`, or click the officers' card at the top left of the map, which says who has the conn.
- While an officer has it, the officers' card at the top left says so on its first line ("SPOCK HAS THE CONN", with *click to take it back*) and below it what they are doing; while the counsel is open or you are taking stock, when that card steps aside, a banner across the top of the map says it instead. The **Command** tab shows them in command of every station, with a **Take bridge** button.

## Who fights how

The officer in command uses their own judgement and temperament: Worf closes fast and hits hard, Spock keeps a careful, calculated range, Geordi looks after the ship first, and Seven is efficient and relentless. They pick a target only when you haven't, and they never retreat, surrender or self-destruct.

Spock and Seven will also go after cloaked ships on their own: if an enemy vanishes, they build a [[tachyon]] detector and fire it where the ship should be.

## Flying the ship

An officer at the helm, whether they have the conn or just the helm station, flies like a captain who wants to live:

- **Dodging torpedoes.** Enemy torpedoes fly straight at where your ship would be if it held its course. The moment a salvo is launched, the helm works out where each round will pass under a spread of possible turns and speeds, using your ship's real turn rate and acceleration, and takes the one that makes them miss. A big ship at high warp turns slowly, so it can't dodge everything, but in test battles it cut the share of enemy torpedoes that hit by a quarter to over a third.
- **Flying for Seven.** When Seven is working on an objective (see [[disable]]), the helm sets up her shots: with a salvo loaded it brings the ship just inside torpedo range and outside the enemy's phasers, and keeps the strongest shield toward the enemy. A faster enemy that is already close can't be held off, so then the helm fights it head on rather than show it the stern.
- **Fighting at our range.** With no objective, the helm holds every armed ship at torpedo range: at least twice her phaser reach, inside our torpedo envelope, so she is hurt before she can answer. It keeps off whichever armed ship is nearest, not only the one we are shooting at. Only one thing ends the standoff: she is *weakened*. That means her weapons are out, or her hull is nearly gone, or she is opened up (a shield down, or her hull under half) and can no longer fight or run as she did (her engines out, or most of her weapons). Then, if no whole armed ship is near her, the helm closes so phasers can finish her, or so boarders can take her. Worf asks whether to board her (even while another officer has the conn, since it is your call), and *Board her* always has a place when you [[taking-stock|take stock]]. He asks once about each ship, and only when boarding is safe: she is within 8,000, not running, no whole armed ship is near her, her hull isn't nearly gone (the volleys that open her shield and thin her crew would destroy her), no whole armed ship is near us either, and we still have six in ten of our crew aboard. Parties stop going across at that floor too, and a boarding breaks off if whole enemy ships close in on us while it is under way. His *Your orders for…* question about a beaten ship also comes once per ship. A faster ship that gets inside is not fought there while she can still answer: the helm keeps opening the range and the tubes keep working, so take her engines first and she can't follow.
- **Crippling her first.** The tactical officer aims at a ship still outside her phaser reach. Her engines come first when she is as fast as we are, because a ship without drives can never close. Her weapons come next, so that if she does reach us she has nothing to fight with. If another armed ship comes in much closer than the one we are on, the officer switches to her and deals with her first. A target or system you choose yourself is never changed.
- Otherwise the officer closes and fights as an AI captain would.

## Seeing what they are doing

While an officer has the conn or the helm, or is working an objective, a panel at the top left of the map shows each of them: their job, what they are doing right now ("Evading 4 torpedoes, coming to 229 warp 6", "Salvo of 8 on a ring around Wraith") and how the job stands ("Wraith 3/6 shields out, weakest up 15%"). On the map, the helm's chosen course is a dashed arrow (amber while dodging, with the torpedoes being dodged marked in red), Seven's target is bracketed with what she is after, and her last salvo's ring of bursts fades out over a few seconds. An officer at the helm turns the bow only when a new course is clearly better, and once a fresh shield is turned toward the enemy it is held there for a few seconds while it lasts, so the ship doesn't swing back and forth in a close fight. A torpedo in the water still gets an immediate turn.

They also say what they are doing as each step starts, even with chatter off, and when the job is finished Seven sums up what it took.

## Stepping in

You are still the captain. Any order you give, such as `target gorkon`, `helm 90 warp 6` or `fire all torpedoes`, overrides the officer for a few seconds, then they carry on from there. To keep one station for yourself, `assume <station>` takes it back while the officer keeps the rest. When you take the bridge back, the stations go back to whoever ran them before.
