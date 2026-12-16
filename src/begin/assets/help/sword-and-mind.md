---
title: The sword and the mind
category: Captain's manual
order: 7
aliases: strategy, tactics guide, how to win, winning, playbook, playbooks, doctrine, principles
summary: How to win: the principles that decide every fight, a playbook for each enemy, and the many ways a battle can be won.
see: tactics, hidden-depths, the-powers, coach
---
Every battle is decided by a handful of things: who chooses the range, which shields take the hits, whether fire lands together or piecemeal, and who knows more about the other. Get those right and the dice matter far less.

## The principles

### Choose the range

The side that chooses the range usually wins. Look at your weapons and at hers, then decide where you want to fight:

- **Torpedo-heavy ships** want to stand off inside their torpedo envelope and outside her phasers.
- **Phaser-heavy ships** want to close fast and stay close, where every hit is strongest.

Use `pursue <ship> warp <w>` to hold a chase, `elude <ship>` to keep away, and `pursue <ship> at 9000` (or `elude <ship> at 9000`) to hold her at a chosen range: the helm closes when she is beyond it, opens when she is inside, and circles her in between. The [[coach]] tells you which side of each envelope you are on. Remember that her motion moves the envelope: a ship charging at you shrinks your minimum range, and a ship running away stretches it.

### Fight with your shields

You have six shields, and she can hit only the one that faces her. When the forward shield weakens, turn so a fresh one takes the next volley. Then work her shields the same way:

- Keep hitting the face she shows you until it collapses.
- If she turns, go after the new face.
- `reinforce` the shield you will keep toward her.
- When power is tight, lower the shields facing away from every enemy, so the ones that matter hold.

### Mass your fire

Shields absorb a volley and then recharge. Fire that arrives a little at a time is soaked up. Fire that arrives all at once breaks through:

- Fire the whole salvo, not a tube at a time.
- Let banks charge, then fire them together.
- Tell your allies to attack the same ship (`tell 1 attack gorkon`).

Against the Borg this matters doubly, because every hit teaches them. Potshots teach them for free.

### Strip, then strike

A ship with no weapons can't hurt you, and a ship with no engines can't run. Once a shield is down, aim through it at what matters most right now:

| Aim at | When |
|---|---|
| **weapons** | she outguns you |
| **engines** | she is about to run |
| **shields** | you want a permanent hole, one her crew can't simply recharge |
| **life support** | you mean to take her |

A system knocked out by aimed fire stays out three times longer than one knocked out by a lucky hit.

### Spend power on purpose

Warp, shields, cloak and weapons all draw on one budget. Racing in at top warp leaves less for your shields when you arrive. Fight at the speed you need, keep the drives below their limit, and remember that a burned-out drive is gone for the rest of the battle, and for the rest of a tour until a starbase rebuilds it.

### Know before you commit

A scan tells you her shields, her damaged systems, her crew, and how many banks are charged and tubes loaded. A ship that has just emptied her tubes is a ship you can close on. Scans go stale, but your own hits keep you current: the log reports what each volley took off her shield. Use data probes to see past your own sensors.

### Use your bridge

You can't watch everything, and you don't have to:

- Hand the helm to Spock while you fight the guns.
- Hand Seven a job: disable their shields, take out her torpedoes, find that cloaked ship.
- When the battle is too big, give an officer the conn and step in only where it matters.

When you aren't sure, ask the whole bridge at once: **O** opens the [[counsel]], four plans from four perspectives, each a few console lines you can run whole or a step at a time.

Your orders always come first. See [[your-crew|Your crew]].

### Know when to stop

Not every fight should be fought to the end. A beaten crew can be talked into surrender, and a Klingon into withdrawing with honour. A ship that gets 60,000 units clear of every enemy for ten cycles escapes, and on a tour an escaped ship is a ship you still have. See [[hailing]].

## The playbooks

### Against Klingons

They want to come to you, and they will once they are angry or your tubes are down. Most Klingon captains charge: a run to point-blank range, a massive volley, a break to recharge, and then they come again. A cool-headed one waits at the edge of your guns for your tubes to fall first.

- Meet the charge with a full torpedo salvo fired early, while they are still beyond your minimum range.
- Turn a fresh shield into the alpha strike.
- Punish the break with phasers as they turn away and show you a new shield.
- Their point defense is trigger-happy, so **bait** it: one torpedo first, the salvo a cycle later.
- Watching their friends die makes them angry, not afraid. Expect the survivors to come for you, tubes working as they come: an angry Klingon fires heavier salvos, sooner, and one whose hull is nearly gone fires everything left.
- **They fight as a pack.** Hurt one badly and the others turn on the ship that did it. That draws them off a hurt escort of yours, or into your torpedo spread.
- **Their temper is their flaw.** A Klingon hit again and again from beyond her own guns' reach takes it as an insult, and a taunt over a hail stings worse. Angry enough, her captain goes **headlong** at the ship they blame: flat out, straight in, no dodging, no fresh shield turned toward you, no breaking off to recharge. The map marks her with a flame trailing two chevrons, Worf calls it, and Take stock says *coming headlong, not dodging*. A ship on a straight line is the easiest torpedo shot there is: meet her with full spreads all the way in, and take her weapons before she arrives. She still arrives fast and angry, with every bank charged, so don't bait one you can't stop. Worf offers it as a tactic: **Goad the Gargoyle into a charge**.
- Held off at torpedo range, a Klingon who wants you close stops weaving and runs you down flat out, so a faster ship can't simply be kept away.
- Don't demand a surrender. Offer a way to **withdraw** with honour.
- Keep your distance from a beaten Klingon, who may ram or blow up the ship.

### Against Romulans

They decide when you see them.

- **One sure strike.** A Romulan fires late and seldom: a single plasma round when the hit is near certain, and the rest kept back for a moment that counts. A shield of yours failing toward her is that moment, so keep a fresh one turned her way.
- **Make the plasma fly far.** Plasma homes in but fades as it travels, so open the range and keep it open. Every unit it flies is damage it loses.
- **They are patient.** A Romulan under the cloak closes unseen and waits for an opening: a shield toward her failing, your hull hurt, or your ship turning to leave. Only then, or once she is close in, or when her patience runs out, does she show herself and strike. So an opening can be offered. Turn away as if you're leaving and she strikes early, from far out, where her plasma has faded by the time it reaches you. Spock offers it as a tactic: **Draw the Talon out**.
- **Fan the tachyon detectors.** Spock and Seven build three at a time. `tachyon spread` fires them all around where she should be by now, one on her track and one to each side ([[tachyon]]).
- **Don't chase blindly.** The feint is a turn and a run, often under cloak, that ends with a full spread at the ship that followed. Pursue at an angle, keep a fresh shield toward where she will turn, and keep your tubes loaded for the moment she shows.
- **When she vanishes:** your science officer gives the last fix and heading. Say `hunt <ship>`, or burst a tachyon detector a little ahead of where she was going. At close range, turn your bow toward her and use the deflector pulse.
- **When she is hurt:** a damaged warp drive vents plasma at warp, cloak or no cloak. `sweep` finds the trail and a plasma-seeker follows it. Better still, `strike <ship> shields`: Seven fires the seeker and, the moment it hits, a salvo into her shields while she is lit up. See [[cloak]].
- Their point defense is disciplined, so it won't take the bait. Use Seven's ring salvo instead ([[disable]]).

### Against Orions

They are fast, brittle and not here to die.

- **They want an easy prize.** Pirates go for the smallest or most hurt ship in reach before the strongest one, so your escorts and your hurt allies draw them, not the Dreadnought. Put yourself between them and their prize, and they have to come through you.
- **No prize is worth dying for.** A pirate whose hull is half gone breaks off and leaves the field. Hurt them quickly and they scatter; they don't fight to the last.
- **Trigger-happy.** Orions fire early, from far out, a tube or two at a time, so their rounds are spread thin and easy to stop. Corner one and she fires everything left at once.
- **No loyalty.** An Orion leaves a hurt partner to take it rather than come to her aid. Hurt one badly and the pack thins around her.
- They raid: in, one volley, and out. Don't race after them and burn your drives. Hold a central position and let them come.
- Against fast ships, use the fastest torpedo you have, a wider proximity and a fan.
- **Aim at the engines** of a runner and the chase is over.
- They frighten easily. Once a few of them are battered, **hail** the rest: a surrender demand with fair terms often ends the fight without another shot.
- Their point defense is the most trigger-happy of all.

### Against the Borg

Learn first, then strike hard. See [[borg|Fighting the Borg]] for the whole method. In short:

1. Keep the range open while Seven surveys the ship (`duty harmonics`).
2. Tune your shields before the drones come (`tune shields`).
3. Hold your fire until you can mass it, and `remodulate` when they adapt.
4. When Seven finds the vinculum relay, destroy it (`target cube relay`), or send Worf across to do it ([[away-team]]).
5. While she sleeps, hit her warp core and stand well clear, or board her: plant charges, or steal her shield harmonics.
6. Then bring the sword. Aimed fire through her open shields **wrecks** what it hits: one full salvo into her shields, the next into her drives (`target cube propulsion`). Every drive you wreck may set off her core.
7. Cloak, and finish her through the holes. She can't beam to, or lock on to, a ship she can't see.

### Against bases and outposts

A base can't move, so it can't dodge.

- Use the heaviest warhead and the slow, hard-hitting probes.
- Fight from outside its phaser reach: a Klingon outpost carries eight banks.
- Strip its screen of escorts first, so it can't be relieved.

### Leading a squadron

Allies follow standing orders until you change them:

- `tell <ally> attack <ship>` concentrates fire.
- `escort` and `defend` keep a guard on a damaged ship, or on you.
- `run` and `withdraw` save a ship before she is lost.
- Group allies (`tell excalibur join 1`) and order the group by its number.
- A crippled ally can be towed to a starbase with `tow`. Docked, she can't be hit and repairs twice as fast.

See [[tell]].

### Missions

A mission changes what winning means ([[missions]]):

- **Rescue.** The hunter goes for the stricken ship first, so kill or draw her off, then close to 3,000 and lower only the shield that faces the wreck. Keep the armoured side to the enemy, or have a wingman screen you.
- **Escort.** Get between the hunters and the freighter early; once she is under fire it is already late. Disabling a hunter's drives works as well as killing her.
- **Intercept.** Don't chase her stern. Lay a course that meets her (Spock's "Cut her off" works one out), and leave her escorts for later unless they stand in the way. Disabling her engines ends it as surely as destroying her.

## More than one way to win

The best battles are often won in ways the enemy didn't expect:

- **Take her instead of destroying her.** Open a hole in her shields, aim at her life support, then board her (`capture <ship>`). On a tour she joins your squadron for good.
- **Talk her out of the fight.** A shaken captain will often yield. A frightened Orion pack may simply leave. Offering their own prisoners back makes a captain far readier to withdraw.
- **Bluff, carefully.** A claim of strength works only if her scans of you don't give you away.
- **Taunt to draw her in.** An enraged captain closes on you, which is exactly what a phaser-heavy ship wants.
- **Change ships.** If the Enterprise is crippled but the fight isn't over, `beam` to an ally within 3,000 units and fight on from there.
- **Use the starbase.** In a defense with waves, dock damaged ships between waves. A docked ship can't be hit.
- **Hold her still.** A tractor beam pins a ship for your torpedoes and your boarders.
- **Write the battle plan before the battle.** A named order runs a whole manoeuvre with one word, and `record` saves a move that worked.

For the moves that aren't written on any button, read [[hidden-depths|Hidden depths]].
