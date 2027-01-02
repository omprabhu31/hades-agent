# hades-agent

An agent that learns to play [Hades](https://www.supergiantgames.com/games/hades/) (Supergiant Games) on macOS. The aim is to beat the final boss at Heat 0, without God Mode, playing through the keyboard and mouse with only the information a human player can see on screen.

This is a hobby project. It is not affiliated with or endorsed by Supergiant Games, and it needs your own copy of the game.

## Status (1 January 2027)

**On 27 December 2026 the agent beat the game for the first time: it defeated Hades at Heat 0, without God Mode, at normal speed, on what a player can see on screen.** It won again on 28 December, this time on the first attempt of the session and without losing a single one. The aim now is to do it reliably.

**It clears Tartarus regularly, has beaten all three Furies (Megaera, Alecto and Tisiphone), and on 18 December 2026 beat the Bone Hydra, Asphodel's boss, for the first time. On 26 December 2026 it beat Theseus and Asterius, Elysium's bosses, for the first time and reached the last region, the Temple of Styx. On 27 December 2026 it reached Hades himself for the first time and lost (live119), and two sessions later it beat him (live121); it has beaten him in twenty-eight sessions since, twice in eight of them (live125, live128, live131, live134, live136, live138, live139 and live142 to live159, live161 to live163).** It plays full escape attempts on its own: it fights, picks boons and hammers, clicks through dialogue, collects rewards, buys from Charon's shop, chooses doors, and between attempts walks through the House of Hades to buy Mirror of Night upgrades, give gifts and equip keepsakes.

Megaera was first beaten on 29 November 2026; Alecto and Tisiphone on 7 December 2026; the Bone Hydra on 18 December 2026; Theseus and Asterius on 26 December 2026; Hades on 27 December 2026 (all at Heat 0, normal speed, no God Mode).

| Milestone | State |
|---|---|
| Read the game state (visible information only) | Done |
| Drive the game with synthetic keyboard and mouse | Done |
| Play rooms, boons, doors, dialogue, the House, unattended | Done |
| Permanent upgrades: Mirror of Night, Nectar gifts, keepsakes | Done |
| Permanent upgrades: other weapons unlocked, first aspect of the sword | Done: all six weapons unlocked by 26 December 2026, the sword's first aspect at its fifth and last rank since 31 December (live143) |
| Buy from Charon's shop | Done (verified in the game) |
| Record every run (parameters, metrics, clips) | Done |
| Clear Tartarus, beat Megaera | Done (live116: 1 of 1; live118: 2 of 2; live120: 1 of 1) |
| Beat Alecto and Tisiphone (the other Furies) | Done, not yet reliably (live097 to live101: Alecto 4 of 6, Tisiphone 9 of 9; live104: 1 of 1 and 2 of 2; live107 to live109: 1 of 1 each; live110: Alecto 1 of 1; live111: 2 of 2 and 1 of 1; live112: 1 of 1 each; live113 and live114: Alecto 1 of 1, Tisiphone 2 of 2 each; live115: 1 of 1 each; live116: Tisiphone 2 of 2; live117: Alecto 2 of 2, Tisiphone 1 of 1; live118: Alecto 2 of 2; live119: Alecto 1 of 1, Tisiphone 1 of 1; live120: Alecto 2 of 2, Tisiphone 1 of 1; live121: 1 of 1 each; live122: Alecto 1 of 1; live123: Alecto 2 of 2; live124: Megaera 1 of 1, Alecto 2 of 2; live125: Tisiphone 1 of 1; live126: Tisiphone 1 of 1, Alecto 2 of 2; live127: Megaera 1 of 1, Alecto 2 of 2; live128 to live136: all 25 Fury fights won; live139 to live150: all 30) |
| Clear Asphodel, Elysium and the Styx | Asphodel cleared 129 times, the last in live163; Elysium cleared 66 times in 79 tries at its bosses (live114, live116 to live121, live123 to live128, live130 to live136, live138, live139, live141 to live163); the Temple of Styx crossed forty-eight times, with the sack for Cerberus (live119, live121, live124 to live126, live128, live130, live131, live134, live136, live138, live139, live141 to live163) |
| Learning pipeline (behaviour cloning, then PPO) | **Restarted on 1 January 2027, now the main work; nothing trained yet.** The goal is a trained agent, and every win so far is the hand-written policy's. The first learned policies (until 5 December) gave no reliable gain over it and saw attack cues from off screen, so they are retired. The new one starts from the hand-written policy and learns when to do something else. First it only tries alternatives at random and records what comes of them (428, merged on 2 January; first session live163); then a policy is fitted on the recordings of several sessions (430, merged on 2 January; the first fit needs one more session) and has to beat the hand-written one in a live comparison, room by room |
| Play through the story's ending | Done on 31 December 2026 (live143), with corrections to the code on the way (below) |
| Beat Hades at Heat 0 | **Done on 27 December 2026 (live121), again on 28 December (live125), twice on 29 December (live128 and live131), four times on 30 December (live134, live136, live138 and live139) and eighteen times on 31 December (live142, live143, live145, live150 to live152, and twice each in live144, live146 to live149 and live153) twice more in live154 (31 December and 1 January 2027) once each in live155 and live156, twice in live157 and once each in live158 and live159 and twice in live161 (1 January), once in live162 and twice in live163 (2 January 2027)**: thirty-nine wins in forty-seven fights against him; not yet reliably. The first (live119) was lost with 16% of the first of his two health bars left, the third (live124) after the agent had come to him on low health, the fifth (live126) at the start of his second bar, the thirteenth (live141) with 19% of the second left |

### Latest session: 2 January 2027 (live165), stopped by a low battery in the Styx

The third session that collects data for the learner (seed 170). One attempt: all 33 rooms cleared, the three bosses on the way beaten, in the Styx with 220 health when the Mac, running on its battery, was down to 20% and the session ended itself. 597 choices, no fault. Hades was not met, so it stays at 39 wins in 47 fights, none by a learned policy. New since: the learning step that turns these sessions into a policy (430) and a way out from between vases (432) are merged. The first fit comes after the fourth collecting session.

### 2 January 2027 (live164), cut short by a macOS prompt

The second session that collects data for the learner (seed 169). Two attempts: one died in Tartarus at depth 5, wedged between vases under the beams of three crystals (fix in review), the other was in Asphodel with 190 of 200 HP when a macOS prompt opened over the game and stayed for more than 30 minutes. 83 choices in 21 rooms, no fault. New since: an interruption slows the game to 1/200 of its speed, not to a tenth (431).

### 2 January 2027 (live163), the first with the learner, Hades beaten twice

The hand-written policy still plays, but in three rooms of four the learner swaps some of its moves for random alternatives while an attack is visible, and records what comes of them (seed 168, normal speed, Heat 0, no God Mode). There is no learned policy yet, so these are not wins of a trained agent. 1,044 such choices in 66 rooms, 427 of them something other than the hand-written move, no fault. Three attempts: the first was lost in Asphodel when a macOS prompt opened over the game for 17 minutes (the agent never presses a key under such a prompt, so it cannot pause either); the other two beat Hades, with 82 and 185 of 275 HP left.

### 2 January 2027 (live162), Hades beaten at the first attempt

One batch of 45 minutes of the hand-written policy with the sword (seed 167, normal speed, Heat 0, no God Mode), the first with 422 to 427. One attempt from the House to Hades without a death, won with 75 of 350 HP left.

### 1 January 2027 (live161), all 89 fights won, Hades beaten twice

One batch of the hand-written policy with the sword (seed 166, normal speed, Heat 0, no God Mode), with 418 to 421. All 89 fights won, no death: Furies 3 of 3, the Hydra 2 of 2, Theseus and Asterius 2 of 2, Hades 2 of 2 (62 of 300 and 111 of 250 HP left). 2,070 HP were lost. At the House Dusa took a Nectar and he owns her keepsake now.

### 1 January 2027 (live159 and live160), Hades beaten once

Two batches with the sword (normal speed, Heat 0, no God Mode), the first with 418 and 419, the second also with 420 and 421.

| Session | Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---|---:|---:|---:|---|---|---|---|
| live159 | 84 | 83 | 1 | 3 of 3 | 3 of 3 | 1 of 1 | 1 of 1 |
| live160 | 85 | 83 | 2 | 3 of 3 | 2 of 2 | 2 of 2 | not reached |

live159 beat Hades on its second attempt with 74 of 250 HP left; the fight cost 176. live160 got to the Temple of Styx twice: once he arrived there worn out by Theseus (424 HP in that fight) and died, once time was up. 2,084 and 2,816 HP were lost.

live160's other death was a bug. In one Asphodel room he stood in front of a single enemy for four minutes and lost 427 HP to it, every cast still in hand: his route planner kept sending him through a gap his own safety checks would not let him walk, while an open way lay beside it. A fix is in review (422).

At the House he handed a fish to the chef for the first time, by the new way round Dusa, and had his first talk with her.

### 1 January 2027 (live158), Hades beaten, nine prophecies collected

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 416 and 417.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 78 | 77 | 1 | 3 of 3 | 3 of 3 | 1 of 2 | 1 of 1 |

The first attempt beat Hades with 116 of 275 HP left; the fight cost 297. The second died to Theseus, with Asterius already down: three ordinary rooms of Elysium had cost 517 HP and two extra lives on the way there. The third had beaten the Hydra when time was up. 2,444 HP were lost in all.

On the first visit to the House the Fated List gave up nine prophecies in under four seconds (1,000 Darkness and three bottles of Nectar among the rewards). The second attempt brought home a fish, but the chef could not be reached: Dusa hovers in the one gap between the lounge's tables and the kitchen. A way round her is being made offline (420).

The next session is the first with a shorter way out of lava (418) and with an end to casts that do nothing (419).

### 1 January 2027 (live157), Hades beaten twice, and a death in the lava

One batch with the sword (normal speed, Heat 0, no God Mode), on the code of live156.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 83 | 82 | 1 | 3 of 3 | 2 of 2 | 2 of 2 | 2 of 2 |

The first attempt beat Hades with 50 of 200 HP left; the fight cost 295 and an extra life. The second beat him with 207 of 375 left (168). The third died in an ordinary room of Asphodel, to nothing but the lava he stood in: to keep clear of a blast he left the lava by a way of 2,173 units in place of one of 130, held on to it, met an obstacle the map does not show and pressed against it until 79 HP and three extra lives were gone. That is being changed offline (418). In the Temple of Styx he also walked up and down before a single Snakestone for five minutes before he struck it. 2,369 HP were lost in all.

Two changes come with the next session: clicks on the Fated List's titles and a way out of the corner of live156 (416), and a way through the lounge to the chef who takes the fish (417).

### 1 January 2027 (live156), Hades beaten, the first fish, and three minutes in a corner

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 415.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 87 | 85 | 1 | 3 of 3 | 2 of 3 | 2 of 2 | 1 of 1 |

(One more, the first room, was interrupted by a pause.) The first attempt died to the Hydra, and not in a fair fight: a dash had carried him over a rock into a pocket beside the lava. There he stood for three minutes under the Hydra's darts, because the rule for leaving such spots asked for 10 units of room to the lava and he had 9.6. That is changed offline (416). The second attempt beat Hades with 13 of 225 HP left (the fight cost 165). The third had beaten Theseus and Asterius and was in the Temple of Styx when time was up. 2,280 HP were lost in all.

He met two fishing spots and caught a fish at each, both "perfect" (405, 412). He did not find a way to the chef who takes them. The Fated List opened on both visits with nine prophecies ready, but the click missed: only the title takes one, and it ends left of the place he clicked (also 416).

### 1 January 2027 (live155), a win and a loss to Hades

One batch with the sword (normal speed, Heat 0, no God Mode), on the same code as live154.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 81 | 80 | 1 | 2 of 2 | 2 of 2 | 2 of 2 | 1 of 2 |

The first attempt beat Hades with 66 of 275 HP left; the fight cost 209. The second came to him with full health, 250, and lost it all, a good part of it to the sword Shades he calls. It was the first death since live152. Theseus and Asterius had cost that attempt 375 HP. The third was in Tartarus when time was up. 2,250 HP were lost in all.

New for the next session: between attempts the agent opens the Fated List and collects the prophecies that are fulfilled (415).

### 31 December 2026 to 1 January 2027 (live154), every fight won again, Hades beaten twice

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 412, 413 and 414.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 94 | 94 | 0 | 3 of 3 | 2 of 2 | 2 of 2 | 2 of 2 |

The first attempt beat Hades with 17 of 300 HP left (the fight cost 283), the second with 130 of 325 (195). The third had beaten Tisiphone when time was up. 2,339 HP were lost in all.

Both changes to the aim passed their checks. With him away from the middle of the picture, 16% of his sword blows from a stand went more than 10 degrees off the way he had chosen, against 51 to 82% in the six sessions before (413). Of his casts 13% flew more than 7.5 degrees off the nearest enemy, against 39% (414). The share that hit, given here as 74% at first, was counted wrongly: casts with Dionysus' boon all counted as misses. Without them it is 80%. No fishing spot was met, so 412 is still untried in the game.

### 31 December 2026 (live153), every fight won, Hades beaten twice

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 410.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 100 | 100 | 0 | 3 of 3 | 3 of 3 | 2 of 2 | 2 of 2 |

The first attempt beat Hades with 307 of 307 HP left, a fight that cost only 33; the second with 127 of 250 left, after 123. The third had just reached Elysium when time was up. 1,958 HP were lost in all, against 3,061 in the session before. The dearest single thing was a row of saw traps in one room of the Temple of Styx (160 HP).

The giant rat, for which 410 was made, was not met. New for the next session: the aim starts from where he stands on the screen (413), casts go straight at the enemy instead of along one of eight directions (414), and he fishes from floor beside the spot (412).

### 31 December 2026 (live152), a win over Hades and a death to a crystal

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 409.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 82 | 81 | 1 | 3 of 3 | 2 of 2 | 2 of 2 | 1 of 1 |

The first attempt died in a small room of the Temple of Styx. The agent had knocked a Snakestone, a crystal that fires beams, off the edge of the floor and then swung at it for 40 seconds under its beams without a hit. Every swing went the wrong way: the agent placed the cursor round the middle of the picture, but near a room's edge the camera stops and he is not in the middle. That is fixed offline (413) and first played in live154. The second attempt beat Hades with 105 of 250 HP left; that fight cost 314. The third was in Asphodel when time was up. 3,061 HP were lost in all.

Patroclus took the Nectar on the visit after the agent had read his page in the Codex (409), and his keepsake, the Broken Spearpoint, was worn on the third attempt. The agent also met its first fishing spot, but gave up at once: it looked for a free line to the spot, which lies beyond a rail. That is fixed offline too (412). New for the next session: dodges timed to the giant rat's two attacks (410).

### 31 December 2026 (live151), a win and a loss to Hades

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 408.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 95 | 94 | 1 | 2 of 2 | 2 of 2 | 2 of 2 | 1 of 2 |

The first attempt beat Hades with 138 of 275 HP left; the fight cost 275. The second lost to him. It had won a mini-boss fight in the Temple (the giant rat) for 260 HP and left the last small room before him with 14 of 300. The third was in Tartarus when time was up. 3,378 HP were lost in all.

All 12 Nectars offered to gods and characters were taken as planned. Patroclus, in Elysium, offered to take none on either visit. The likely reason is that his page in the Codex has never been read, so the next session opens it after talking to him (409).

### 31 December 2026 (live150), a win and a loss to Hades

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 404 to 406.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 86 | 85 | 1 | 3 of 3 | 3 of 3 | 2 of 2 | 1 of 2 |

The first attempt beat Hades with 204 of 380 HP left; the fight cost 95. The second lost to him: it came to him with 31 of 300 HP, after 274 HP to Theseus and Asterius, 170 to beams in one room of the Temple and 125 in another. The third had just beaten the Hydra when time was up. 3,001 HP were lost in all.

The agent now gives a Nectar to each god and story character who offers to take one in a run: all 15 offers were taken as planned (406), the longest in 11 s, and new keepsakes came with them. It also bought the fishing rod (405), but met no spot to fish at yet. Two changes have passed their checks: Theseus alone with Aphrodite's cast (399) and the saw blades' warnings with a boon of Demeter (403).

New for the next session: poisoned, he no longer lets axes on a pressure plate bar his way to a cure pool (408).

### 31 December 2026 (live149), two wins and no death

One batch with the sword (normal speed, Heat 0, no God Mode), with the same code as live148.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 88 | 88 | 0 | 3 of 3 | 3 of 3 | 2 of 2 | 2 of 2 |

Both full attempts beat Hades, with 145 and 138 of 375 HP left. The third had just beaten the Hydra when time was up. 3,259 HP were lost in all, 659 of them to Hades. The closest calls were an elite rat brute's poison in the Styx (261 HP in one room, 20 HP left) and the mini-boss Spreader in Asphodel (1 HP left). The way out of an armoured Pest's bomb (402) has passed its check: 1 hit in 106 rings that lay on him, against 6 in 119 before.

New for the next session, so far tested offline only: he goes to where a thrown cast reaches a Brimstone that floats where he cannot stand (404, the stall of live148); he buys the fishing rod, fishes where a spot is drawn once a room is clear, and brings the catch to the House's chef (405); and he gives one Nectar to each god and story character who offers to take it during a run (406). 405 and 406 are the first pieces of the longer goal, playing the whole game and not only winning it.

### 31 December 2026 (live148), two wins and no death

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 402 and 403 below.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 92 | 92 | 0 | 2 of 2 | 2 of 2 | 2 of 2 | 2 of 2 |

Both full attempts beat Hades, with 57 of 350 and 150 of 300 HP left. The third was in Tartarus when time was up. 3,048 HP were lost in all, 545 of them to Hades. No bomb of an armoured Pest hit him in 62 rings that lay on him (402; the verdict comes at 100); the saw blades were met without a boon of Demeter only, so 403 has not been tried yet.

One fault: in one early room (A_Combat03) he stood off a Brimstone and a Witch for over four minutes without attacking either, and the room had to be started over after its limit of 1,800 steps. He lost no health to it. The same decisions come out of the code before 402, so it is an older fault: the Brimstone hung over the river, out of the sword's reach, and he looked only for places to swing from (404).

### 31 December 2026 (live147), two wins and no death

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 396 to 399 below.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 81 | 81 | 0 | 3 of 3 | 2 of 2 | 2 of 2 | 2 of 2 |

Both full attempts beat Hades, with 70 of 350 and 34 of 300 HP left. The third had just beaten Tisiphone when time was up. 3,188 HP were lost in all, 767 of them to Hades. The live checks of 396 to 399 need more fights before a verdict.

New after it: he should leave the ring of an armoured Pest's bomb also when there is poison beside it (402), and he is told where the Temple's saw blades are also while he holds a boon of Demeter (403).

### 31 December 2026 (live146), two wins and no death

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 394 and 395 below.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 82 | 82 | 0 | 2 of 2 | 2 of 2 | 2 of 2 | 2 of 2 |

Both full attempts beat Hades, the first with only 4 of 325 HP left, the second with 175 of 350. The third was in Tartarus when time was up. 3,143 HP were lost in all, 655 of them to Hades. The assassin mini-boss was not met, so 394 is still untested live.

New after it: Hades' blows are timed anew when Demeter's Chill slows him (396), brutes in the way no longer keep the agent from a cure pool in the Styx (397), it leaves the marks Athena draws for Theseus (398), and it no longer spends Aphrodite's cast on Theseus' shield (399).

### 31 December 2026 (live145), the thirteenth win

One batch with the sword (normal speed, Heat 0, no God Mode), the first with a gift and a talk on each visit to the House (393).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 87 | 86 | 1 | 3 of 3 | 2 of 2 | 2 of 2 | 1 of 1 |

The first attempt died in a side chamber of the Styx to the rats' poison (171 HP there). The second beat Hades with 188 of 375 HP left. The third was in Asphodel when time was up. 3,687 HP were lost in all, 832 of them to Theseus and Asterius together. In the House the agent gave Nyx and Persephone a Nectar each and talked to both.

New after it: an answer to the assassin mini-boss of Tartarus, his stab and his darts (394), and Hades' beams when he fires them from outside the picture (395).

### 31 December 2026 (live144), two wins and no death

One batch with the sword (normal speed, Heat 0, no God Mode), the first after the story's ending.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 90 | 90 | 0 | 3 of 3 | 2 of 2 | 2 of 2 | 2 of 2 |

The first session with two wins over Hades, and no death in it. The first attempt won with only 2 of 300 HP left, the second with 127 of 325. The third was in Asphodel when time was up. 3,003 HP were lost in all, 820 of them to Hades.

Since then: on each ordinary visit to the House the agent gives one Nectar and talks to one character, those whose keepsakes it still lacks first (393).

### 31 December 2026 (live143), the tenth win and the story's ending

One batch with the sword (normal speed, Heat 0, no God Mode), the first with the sword's aspect at its fifth and last rank, paid for by the Broker's trades (387).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 81 | 80 | 1 | 3 of 3 | 2 of 3 | 2 of 2 | 1 of 1 |

The first attempt lost to the Hydra. The second beat Hades with 130 of 300 HP left. In the third, Hades no longer fought: after nine meetings with Persephone the story lets Zagreus pass. 2,955 HP were lost in all.

The session's time was up in the middle of that last talk with Hades, and its code did not know the ending yet. So the new code for it (389) took over from there, in the same attempt. It stopped once: Persephone stood further from the road than on her earlier visits, and the agent waited where the road ends. With that corrected and the agent started again, it went by itself through the talk, the boat ride with the credits, the family's reunion and the portrait. This visit does not count as a win over Hades. The ending has not been played in one go without a restart; the story shows it only once.

Since then: the agent opens a bedroom door shut by the story, by looking at the portrait in Hades' bedroom (388).

### 31 December 2026 (live142), the ninth win

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 382 to 385 (below).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 38 | 38 | 0 | 1 of 1 | 1 of 1 | 1 of 1 | 1 of 1 |

One attempt, from the House to the surface without a death, for 1,713 HP; he beat Hades with 89 of 286 HP left. The session then ended early in the House: this win brought on the story event in which Zagreus must look into his father's bedroom before he can leave the Hall, and the agent does not know that yet. It stood at the shut door until its watchdog ended the batch. That is being corrected (388).

New for the next session: the agent trades spare Keys, Nectar and Diamonds with the Wretched Broker for Titan Blood, to raise the sword's aspect (387). The step had existed since 211, but the mod never saw the stall.

### 30 and 31 December 2026 (live141), close to a ninth win

One batch with the sword (normal speed, Heat 0, no God Mode), with the same code as live140 below.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 81 | 79 | 2 | 3 of 3 | 3 of 3 | 1 of 2 | 0 of 1 |

The first attempt went from the House to Hades without a death and lost to him with 19% of his second and last health bar left. The second lost to Theseus and Asterius. The third had beaten the Hydra when time was up. 3,658 HP were lost in all, 754 of them to Hades. The sword Shades' overhead wave has passed its check: 3 hits in 79 launches since the agent dodges it (45 in 123 before). The ordinary Gorgons' shots stay under watch: 21 hits in 56 (212 in 307 before), 13 of them in one room.

Merged for the next session, tested offline only: a macOS prompt over the game pauses the run (382), a movement key the game still holds is noticed by the way he faces and freed (383), the elite Bow Shades' rapid fire is dodged in the Soul Catcher's room (384), and the elite Shield Shades' spin is expected also when the punch before it was missed (385).

### 30 December 2026 (live140), cut short by a system prompt

The first session with 358 and 378 to 381 (below). It won 56 of 59 fights and lost 2,490 HP, with two deaths: to the Hydra and in Elysium at depth 32. In the first, the game kept a movement key held after half a second of input was lost, and the agent could not walk down any more. In the third attempt a macOS prompt took the keyboard in the Hydra's fight, and the session ended there. Both faults are corrected for the next session (382, 383).

### 30 December 2026 (live139), the eighth win

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 374 (after Thanatos again when he has moved), 375 (Hades' turning beams remembered while he is out of the picture) and 377 (characters known only where the agent sees them or last saw them).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 86 | 85 | 1 | 2 of 2 | 2 of 2 | 2 of 2 | 1 of 1 |

The first attempt died in the Temple of Styx at depth 44. The second beat Hades with 122 of 375 HP left: the first win without the places of characters the agent cannot see (see live138). The third was in Tartarus at depth 8 when time was up. 3,809 HP were lost in all. The search for characters worked in all four rooms that needed it: about 3 s in both visits to Sisyphus, 4.4 s to Patroclus, and 15 s of walking for Thanatos after his contest; the agent left each room. The ordinary Gorgons' shots, which it dodges since live138, hit 6 times in 23 (212 in 307 before).

Merged after it, first played in live140: the thrusts and the leap of Elysium's spear Shades (378, 379), Snakestones that hang over a pit out of the sword's reach (380; in live139 the two visits with such crystals cost 454 of the 683 HP lost to Snakestones' beams, about 146 of it while he could reach none of them), walking round with Hades' turning beams (381), and estimated shots that go on past an outline which stops only walking (358).

### 30 December 2026 (live138), the seventh win

One short batch with the sword (normal speed, Heat 0, no God Mode), the first with 372 (off the line of the ground wave of the sword Shades' overhead blow) and 373 (the freezing shots of ordinary Gorgons).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 34 | 34 | 0 | 1 of 1 | 1 of 1 | 1 of 1 | 1 of 1 |

One attempt, from the House to Hades without a lost fight: he was beaten with 44 of 375 HP left, 362 HP of the 1,267 lost in all went in that fight. The overhead waves hit 2 times in 21 (45 in 123 before; 50 are needed for a verdict); no Gorgon shot at the agent, so 373 is untested.

**A limit on the results so far:** reviews on this day found that in Tartarus, Asphodel and Elysium the mod gave the agent the place of characters (Sisyphus, Eurydice, Patroclus, Thanatos after his contest) also while they were out of the picture. A person has to look for them. In live131 to live136 this decided where it walked first in all 16 visits to story rooms, and after 7 of 10 contests with Thanatos he had left the picture. It concerns walking after or between fights, not the fights, but the sessions up to live138, all seven wins included, were played with it. This is corrected since live139 (377): the agent goes only to characters it sees, or to where it last saw them, and otherwise looks round the room.

New for the next session: the agent goes after Thanatos again when he has moved, instead of standing in a locked room until the time is up (374, the hang of live137), reads the pause menu in the misreadings of its text recognition, and lets Hades' turning beams turn on in its memory while he is out of the picture (375).

### 30 December 2026 (live136), the sixth win

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 367 (out of the boulders of the Hydra's main head; that head did not come up in it, so the change is still untested).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 80 | 79 | 1 | 3 of 3 | 3 of 3 | 1 of 1 | 1 of 1 |

The first attempt died in Elysium at depth 32. The second beat Theseus and Asterius, crossed the Temple of Styx and beat Hades with 208 of 325 HP left. The third was alive in Elysium at depth 32 when time was up. 3,285 HP were lost in all, most of it to sword Shades and Chariots. A short session after it (live137) stopped in its eleventh room: after a contest with Thanatos the game took no more input and the exits stayed locked (374). New for the next session: he keeps off the line of the ground wave of the sword Shades' overhead blow (372) and dodges the freezing shots of ordinary Gorgons (373).

### 30 December 2026 (live135)

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 353, 354, 355, 357 and 360 to 363 (see live134 below). Hades was not reached.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 81 | 79 | 2 | 3 of 3 | 3 of 3 | 1 of 2 | 0 of 0 |

The first attempt beat Theseus and Asterius and died in the Temple of Styx at depth 49, where it had come into the room with 46 of 300 health. The second died to Theseus and Asterius, the third was alive in Elysium at depth 29 when time was up. 2,814 HP were lost in all, the least in a full session since live126; the three Hydra fights cost 59, 23 and 28. New for the next session: the agent walks out of the place where the Hydra's main head drops its boulders, and stays out until they land (367).

### 30 December 2026 (live134), the fifth win

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 347 (a dash just before Theseus' spin while Demeter helps him) and 350 (the true lines of the bolts that Alecto's lunge fires).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 86 | 84 | 2 | 3 of 3 | 3 of 3 | 1 of 1 | 1 of 1 |

The first attempt died in Elysium at depth 34, the second to Asterius alone at depth 30, reached with 1 HP. The third beat Theseus and Asterius, crossed the Temple of Styx and beat Hades with 150 of 300 HP left. 3,341 HP were lost in all. New for the next session: Asterius' axe swings counted to their end, and slower while Demeter's Chill lies on him (353, 355), the marks of Poseidon's help for Theseus (354), the shots of ballistas and the Hydra seen with a boon of Demeter too (357), beams of Snakestones that burn on under her Chill (360), the elite shield Shades' punch and spin (361), cure pools that fill up again out of view (362), and a dash before the Roars of the Hydra's side heads (363).

### 30 December 2026 (live133)

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 335, 339, 341, 342, 344 and 345. Hades was not reached.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 76 | 74 | 2 | 3 of 3 | 3 of 3 | 1 of 1 | 0 of 0 |

The first attempt died to Asterius alone at depth 30, reached with 52 of 250 health, the second in the room after him at depth 31. The third beat Theseus and Asterius and was in the Temple of Styx at depth 48 when time was up. 2,987 HP were lost in all, 397 of them in three fights with Asterius alone: each of his axe swings ends behind him on one side, where the agent believed itself safe (353, in review). New for the next session: a dash just before Theseus' spin begins while Demeter helps him (347), and the true lines of the bolts that Alecto's lunge fires (350).

### 29 December 2026 (live132)

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 334, 336, 337 and 338. Hades was not reached.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 84 | 82 | 2 | 3 of 3 | 3 of 3 | 1 of 2 | 0 of 0 |

The first attempt beat Theseus and Asterius and died in the Temple of Styx at depth 48. The second died to them; there Demeter helped Theseus, whose spin chills the hero as it begins: at 30% of his speed he does not get away, and 10 of the last 16 spins hit (347, in work). The third was at depth 34 when time was up. 3,370 HP were lost in all. New for the next session: the shops of the Styx' small rooms are used and healing there comes before saving (344), Asterius' leaps are counted rightly (341), a crystal thrown to the picture's edge is not forgotten (339), puddles thrown without a wind-up are seen as such (335), and the marks of Theseus' god are logged, not yet used (342, 345).

### 29 December 2026 (live131), the fourth win

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 333 (shops when hurt, a Death Defiance before saving, a dash to a much better boat).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 84 | 83 | 1 | 3 of 3 | 3 of 3 | 1 of 2 | 1 of 1 |

The first attempt died to Theseus and Asterius; the second beat Hades with 26 of 325 HP left; the third had just beaten the Hydra when time was up. 3,678 HP were lost in all. New for the next session: more room for a dodge while Theseus aims his spear (337), two mistakes corrected when he is out of the picture (338), a falling stone no longer taken for the end of the wind-up of Hades' spin (336), and cure pools near the picture's upper edge used against the rats' poison (334).

### 29 December 2026 (live130)

One batch with the sword (normal speed, Heat 0, no God Mode), the first with 327 (the waves of the Hydra's side heads), 330 (a dash at Spreaders whose fans block the way) and 331.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 88 | 86 | 2 | 3 of 3 | 3 of 3 | 2 of 2 | 0 of 1 |

The first attempt died in the Styx at depth 50, the second to Hades; the third had just beaten the Hydra when time was up. 3,940 HP were lost in all. In seven fights with Hades the agent has now won three. New for the next session: it goes to shops when it is hurt, buys a Death Defiance before saving for the next shop, and dashes to a much better boat across a strip of lava (333).

### 29 December 2026 (live129)

One short batch with the sword (normal speed, Heat 0, no God Mode): 23 of 23 fights won, Megaera and the Hydra among them, no death, 714 HP lost. It ended after 28 of 105 minutes, because the agent could not walk round a corner to the character in a story room of Elysium and then stopped the whole batch. Both are corrected (331). The walking fault was not confined to that room: it stopped 37 of 525 random test walks. New for the next session: the agent sees the waves of the Hydra's side heads and dashes across them (327).

### 29 December 2026 (live128), the third win

One batch with the hand-written policy and the sword (normal speed, Heat 0, no God Mode), the first with 323 (a cheaper search for ways beside the lava) and 325 (the armoured Pests' bombs).

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 83 | 81 | 2 | 3 of 3 (Megaera, Alecto, Tisiphone) | 3 of 3 | 1 of 2 | **1 of 1** |

The first attempt went from the House to Hades without a death and beat him with 9 health left. The second died in Elysium at depth 32, the third to Theseus and Asterius when time was nearly up. 3,409 HP were lost in all. None of eight bombs thrown by armoured Pests hit (before 325, 29 of 95 did). Decisions that took over 0.3 s to compute fell from 0.17% to 0.07% (323). Steps in which the game's data came late rose to 5% while offline work ran beside the game, so less of that runs during sessions now. The fight with Hades showed why his arc combo hits, which 329 is about.

### 29 December 2026 (live127)

One batch with the hand-written policy and the sword (normal speed, Heat 0, no God Mode), the first with the changes 310, 311, 315, 316, 318, 319 and 320.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 81 | 79 | 2 | 3 of 3 (Megaera 1, Alecto 2) | 2 of 3 | 2 of 2 | not reached |

The first attempt died at depth 55 in the Temple of Styx, shortly before Hades, mostly to bombs thrown by the armoured Pests (325 is about these); the second died to the Hydra; the third had just beaten Theseus and Asterius when the time was up. Merged since: poisoned by the Temple's rats, it now dashes across a pit to a cure pool on the other side, and waits there until the puddles it knows of have dried (324). Against the mini-boss Soul Catcher in Elysium it now dashes over the pits of the room instead of running round them (322). And when Theseus spins, which hit it in 53 of 205 cases, it now walks to where a dash can take it out of the second strike (326). Against Hades it no longer turns back into the second swing of his arc combo (329), and with the hammer upgrade Flurry Slash it stops swinging just before a blow it means to dash, because those swings hold the dash back (328).

### 29 December 2026 (live126)

One batch with the hand-written policy and the sword (normal speed, Heat 0, no God Mode), the first with the changes 303 and 314.

| Fights | Won | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 85 | 81 | 3 | 3 of 3 (Tisiphone 1, Alecto 2) | 3 of 3 | 1 of 1 | 0 of 1 |

One further fight, the one with Hades, was logged in two parts, so 81 and 3 leave one over. Two attempts ended in Elysium, one of them against the mini-boss Soul Catcher after a fight of 91 seconds; the third reached Hades and died at the start of his second health bar. It had lost 320 health to the poison of the Temple's rats on the way. Three things are being worked on from it: that long fight, the poison (it stands in the puddles while poisoned, and the poison stacks), and slow decisions beside the lava of Asphodel.

### 28 December 2026 (live125), the second win

One batch with the hand-written policy and the sword (normal speed, Heat 0, no God Mode), the first with the changes 307, 308 and 312.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 37 | 37 | 0 | 1 of 1 (Tisiphone) | 1 of 1 | 1 of 1 | 1 of 1 |

The first attempt went from the House to the end in 38 minutes and 51 seconds on the game's clock, with Shadow Slash as a hammer and Ares on its attack and cast. It had 69 of 350 health left and no Death Defiance. The session ended there: a small window of another app lay over the victory screen's Close button and took the agent's clicks, which is corrected (314). Merged for the next session as well: with a boon of Demeter the agent now sees the shots of three kinds of enemies, as it does without one (303). Merged since, for the session after live126: it gets out of the way when Asterius charges and when he throws Theseus (310), and it talks to Achilles in the House, which should let Patroclus take a gift (315). It also ranks three boons higher that did well in the earlier sessions (319). After a dash through a blow it now holds its weapons back for a quarter of a second, because pressing one seems to end the dash's protection (311). In the Temple of Styx it no longer takes cover from the crystals' beams behind worn pillars and arches, which do not stop them (320). Against Hades it now walks out of the blast of the urns he breaks (316). And the short time for which its own cast holds it in place no longer passes for a wall, which used to send it sideways (318). Merged for the session after that: a cheaper search for its way beside the lava, for quicker decisions there (323). And in the Temple of Styx it keeps track of when each bomb thrown by the armoured Pests lands and leaves its ring in time (325); those bombs did most of the damage that ended the first attempt of the session after live126, at depth 55, shortly before Hades.

### 28 December 2026 (live124), the Adamant Rail for a whole session

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 105 minutes, the first with the changes 299, 301, 302, 304, 305 and 306.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades | Deepest |
|---:|---:|---:|---|---|---|---|---:|
| 84 | 80 | 3 | 3 of 3 (Alecto twice, Megaera) | 2 of 2 | 1 of 2 | 0 of 1 | 50 (Hades) |

The first attempt went from the House to Hades and lost to him. Over the whole session the Rail did clearly more damage than the sword only against the Furies, so the sword stays the usual weapon. In one Tartarus room the agent stood for two and a half minutes firing at a Witch its shots never hurt, until the room's time was up; that is in work. Merged for the next session: it buys Fated Persuasion from the Mirror and rerolls weak boon offers (308), steps out of the way of the Soul Catchers' butterflies (307), and treats a healing pool as ready or used up only as it last saw it (312).

### 27 December 2026 (live123)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 66 minutes, the first with the changes 286, 288 to 291, 293, 294, 297, 298 and 300.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Deepest |
|---:|---:|---:|---|---|---|---:|
| 53 | 52 | 1 | 2 of 2 (Alecto) | 2 of 2 | 1 of 1 | 47 (the Temple of Styx) |

The first attempt died in an Elysium mini-boss room it entered with 8 health. The second beat Theseus and Asterius and was still alive in the Temple of Styx when the time was up. Alecto's thrown saws cost the most. The agent now keeps clear of them better than it used to (12.5 health a throw since live112, 24 before), but one that comes from behind can fly along with it and hit again and again; it now dashes out of that (302, not yet tried live). Also merged since, for the next session: Snakestones' beams that it feels but did not see fired (299), going for the enemies Hades calls up before Hades himself (301), noticing the Splitters' shots being fired up to near the edge of the picture (304), and stepping out of the landing rings of the armoured Pests' bombs in the Temple, also when the Pest that threw them is out of view (306).

### 27 December 2026 (live122), a trial of the Adamant Rail

A short session with the Adamant Rail instead of the sword (24 minutes). It did about half as much damage again as the sword in Tartarus and Asphodel. Health lost a minute was about the same in Tartarus and higher against Alecto and in the three Asphodel rooms it played, too few to judge, so a full session with it comes next. Its first attempt ended in lava after a fight it had won, which is corrected (300).

### 27 December 2026 (live121), the first win

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), planned for 105 minutes and over after 78, the first with the changes 280, 281, 284 and 285.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Theseus and Asterius | Hades |
|---:|---:|---:|---|---|---|---|
| 54 | 53 | 1 | 2 of 2 (Tisiphone, Alecto) | 2 of 2 | 1 of 1 | 1 of 1 |

The second attempt went all the way, from the House to the surface in 48 minutes. It took Zeus' lightning on its attack, Piercing Wave as a hammer and Ares' Call, and had 419 health at the end. It met Hades on 282 health with two Death Defiances left, lost 492 health in that fight in about three minutes, used both Defiances, and won with none to spare. Every frame from the House to the win was at normal speed, Heat 0 and without God Mode, with no gap in the log. The first attempt died in an Elysium mini-boss room (depth 30). The session ended early on something no session had met before: after a first win the way out leads through the Pact of Punishment, and an announcement over that menu took the agent's clicks. That is corrected.

### 27 December 2026 (live120)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 110 minutes, the first with the changes 277 to 279.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 84 | 81 | 3 | 4 of 4 (Alecto twice, Megaera, Tisiphone) | 3 of 3 | 43 (the Temple of Styx) |

The second attempt beat Megaera, the Hydra and Theseus and Asterius and died in a crowded room of the Temple, to a Snakestone's beams, the poison of rat brutes and of a gas trap, and saw blades. The other two died in Elysium. Changes from the session, merged since: chilled shield Shades' slower spins (284), and Soul Catchers, whose butterflies cost the agent more than almost anything else in the last sessions, come before other enemies (288). It also gets through the gap behind two spear statues of Elysium in front of which it used to pace (289), and the dodge for the Pests' bombs has their aim and flight right (291). The agent now also dodges the Temple's saw blades (290) and some of the enemies that Hades calls up (286). It no longer stands still in the crossfire of two or more elite Witches (294). A Well of Charon was used for the first time (278).

### 27 December 2026 (live119)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), ended after an hour, the first with the changes 272 to 276.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 53 | 52 | 1 | 2 of 2 (Alecto, Tisiphone) | 1 of 1 | 56 (Hades) |

The first attempt is the best so far. It cleared 38 rooms in a row, beat Alecto, the Hydra and Theseus and Asterius, found the sack in the Temple of Styx, gave it to Cerberus and met Hades on full health with two Death Defiances left. It lost the fight after about three minutes, with 16% of the first of his two health bars left. A third of the damage came from the rings that the stones of his skulls give off, a third from the skulls themselves. The agent knew both attacks from the game's data only; the recording shows where that was a little off, and the corrections are in work (281). In the Temple itself it lost most to poison, from rat brutes and gas traps: the first has a rule since (279), the second is in work (280).

### 27 December 2026 (live118)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 110 minutes, the first with the changes 262 to 267 and 269 to 271.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 83 | 80 | 3 | 4 of 4 (Megaera twice, Alecto twice) | 1 of 2 | 49 (the Temple of Styx) |

One attempt beat Theseus and Asterius, the fourth win over them, and got deeper than any before. It died in the Temple after beating three rat brutes: it stood in the poison they had shaken off for four seconds, which took 165 health. The agent has no rule for those puddles; that is the next change (279). The other two died in Asphodel, one in a mini-boss room it had entered on 15 health after pacing for about 100 seconds opposite Gorgons across the lava. It now goes for such enemies sooner (276), and may land a little short of their bank (277). It also passed every Well of Charon by, because the state it reads lost sight of an open Well after a second (278). None of the three had been in play yet.

Checked in the game: the dodge for the elite shield Shades' spin (3 of 24 hit, against 20 of 45 before, 258), the one for Theseus' spin in his second phase (4 of 19, 269), and the talk with Nyx that opens the Mirror's second sides (263).

### 26 December 2026 (live117)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 95 minutes, the first with the changes 258 to 261.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 74 | 70 | 3 | 3 of 3 (Alecto twice, Tisiphone) | 2 of 3 | 43 (the Temple of Styx) |

The first attempt beat Theseus and Asterius for the third time and died soon after to the closing beams of Snakestones in the Temple. It has a way out of those beams now (267, in play since the next session). The second died to the Hydra, the third to Theseus and Asterius. The fourth was ended by hand: a Wretched Pest had filled the way with small mines, the agent took every one of them for a wall, and stood behind them for over four minutes. In Elysium it paced beside a statue that was missing on its maps; the statues have been added since (272).

### 26 December 2026 (live116)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 110 minutes, the first with the changes 254 to 257.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 86 | 83 | 3 | 3 of 3 (Tisiphone twice, Megaera) | 2 of 2 | 48 (the Temple of Styx) |

The second attempt is the deepest so far: it beat Theseus and Asterius for the second time, for 253 health, and got to depth 48 in the Temple of Styx. There two Megagorgons shot at it from the far side of a pit, and it paced on its own side until it died. It can cross such a pit in a fight now (261, tested in simulation only). The first attempt died to sword Shades in Elysium: the agent dodged their wind-up, took the short rest after its dash for a wall and walked back in (fixed in 260). The third died in Asphodel opposite a Wave-Maker on the next island, because its search for a way over the lava had used up its budget; that is being worked on (262).

Running on from Flame Wheels after the dash works: 1 wheel in 21 hit, against 14 in 30 before (256). The shield Shades' slam now hits in 9 of 47 cases over three sessions (9 of 15 before, 242). Merged as well and not yet tried in the game: the elite shield Shades' spin (258) and fewer Trials of the Gods when health is low (259).

### 26 December 2026 (live115)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 110 minutes, the first with the changes 250, 251 and 253.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 89 | 86 | 3 | 4 of 4 (Megaera twice, Alecto, Tisiphone) | 3 of 3 | 36 (Theseus and Asterius) |

All three attempts that had the time beat the Hydra, for 82 to 152 health, and died in Elysium: one to Theseus and Asterius, one to Asterius alone in his earlier mini-boss fight, one in an ordinary room. There a Soul Catcher lived for 78 seconds while the agent stayed about 1,570 units away, and its butterflies did 161 damage. For the last 16 seconds it was the only enemy left, and the agent walked to and fro behind a pillar instead of going round it; that fault in its route-finding is now fixed (257), tested on the recording but not yet in the game. The fourth attempt was alive at full health when the time ran out.

Two dodges passed their checks: the Thugs' blow (0 hits in 107) and the Numbskulls' charge (24 in 431, against 188 in 1,035 before). The dodge for Flame Wheels (240) failed its check: 14 of 30 wheels went off with a hit, against 19 of 54 before. The agent dashes through a wheel as planned, but the wheel turns round and reaches it before the next dash is ready; it now keeps running in between (256, merged, not yet tried in the game; in simulation 0.41 hits a wheel instead of 0.47). The wait beside lava (251) got shorter but not short enough: 132 seconds of slow steps in Asphodel, where 40 was the goal. Merged since: a shorter pause after a hang (254) and going first for the mini-boss Soul Catcher that keeps calling new enemies (255).

### 26 December 2026 (live114)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, the first with the changes 230, 234 to 238 and 240 to 248.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 71 | 68 | 3 | 3 of 3 (Tisiphone twice, Alecto) | 2 of 3 | 44 (the Temple of Styx) |

The first attempt was the best so far: it beat Theseus and Asterius in 77 seconds for 165 health, found its way through the Temple's hub and cleared four wing rooms. It died in the fifth, poisoned, with a cure pool 480 to 850 units away: its map treated every axe trap in the room as swinging, even those at rest, and saw no way there. That is fixed since (250), and so is a Satyr whose long-held aim the agent forgot (253). The second attempt died at the Hydra, the third in an Elysium mini-boss room.

Several new dodges now have their proof from the game: ballista bolts (1 hit in 234), bow Shades' arrows (10 in 150, against 36 in 217 before) and faster walking in Asphodel (226). A god's Call works (48 of 49 presses). The trial of the sword's special (218) is over: across three sessions it did 1.07 times the damage of plain swings, with a 90% interval of 0.92 to 1.24, so it is not adopted. Exploding Flame Wheels still hit in 6 of 15 cases and stay under watch (240). In one Asphodel room the game's state stopped arriving for about 20 seconds with a key held down, and the hero walked into lava; the cause is not known yet.

### 26 December 2026 (live113)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, the first with the changes 224 to 229 and 231 to 233.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 78 | 75 | 3 | 4 of 4 (Megaera, Alecto, Tisiphone twice) | 3 of 4 | 29 (Elysium) |

Two attempts died in Elysium, both in rooms with exploding Chariots, for which the agent has no rule yet; one died at the Hydra; the last was still alive when the session ended. A Bone-Raker's chain of strikes now hits it in 16% of cases (42% before, 224), and in Asphodel's fights it walks at 237 units a second instead of 184 with no more steps into lava (226). The costliest room was B_Combat05: three Spreaders hovered over lava for five minutes, mostly 500 to 800 units away, while the agent casts from 550 at most. Its cast reaches farther than that, so this is the next change (239). The sword's special between two swings (218) now does 1.21 times the damage over two sessions, with a 90% interval of 1.05 to 1.40; one more session decides. No attempt reached Elysium's boss, so the dodges made for that fight are still untried. Merged since: walking across a bow Shade's line even on the way to an enemy (235). Being written: the way through the last region, the Temple of Styx, and its fights (236, 237).

### 26 December 2026 (live112)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, the first with the changes 218 to 221 and 223.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 78 | 75 | 3 | 4 of 4 (Megaera twice, Tisiphone, Alecto) | 3 of 3 | 36 (Theseus and Asterius) |

All three attempts that had the time beat the Hydra and died in Elysium: one to Theseus and Asterius, two in mini-boss rooms. The Chariots' rams, which hit in 21 of 55 recorded cases before, hit in 6 of 55 with the new dodge (219). The bow Shades' arrows hit in 11%, against 17% before and 8% wanted, so that stays open (the cause is found and fixed since: 235, not yet tried in the game). In half of the rooms the agent played the sword's special between two swings (218); after 39 rooms each way it does no clearly greater damage, and the trial goes on. New since, and first played in the next session: keeping out of a Bone-Raker's six-strike chain in Asphodel (224), stepping off the line of a Numbskull's lunge in Tartarus (225), walking without a stop between steps in most of Asphodel's fights where the floor ahead is clear (226), and the first dodges made for Elysium's boss fight, which has ended all four attempts that reached it: Asterius' pairs of axe swings, Theseus' spear and his spin (227 to 229), a way round Theseus' shield (231), and keeping clear of the sword Shades' second swing (232). Merged after that session had begun: using a god's Call, the strong attack that a gauge pays for, which the agent had left alone until now (230).

### 26 December 2026 (live111)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 79 minutes, the first with the changes 213, 214 and 217.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 55 | 53 | 2 | 3 of 3 (Alecto twice, Tisiphone) | 1 of 2 | 28 (Elysium) |

It ended early beside a boon. The boon's own body kept the agent 75 units away while it tried to get within 60, so it circled until its time ran out. The same fault had cost it 20 seconds or more at nine other rewards in four sessions, and is fixed since (223). Tisiphone's rings, a costly attack earlier in the week, took no health in ten.

### 25 December 2026 (live110)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 70 minutes, the first with the changes 205, 209, 211 and 212.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 57 | 55 | 2 | 3 of 3 (Megaera twice, Alecto) | 2 of 2 | 30 (Elysium) |

Two of three attempts beat the Hydra and reached Elysium; the last was still alive when the session ended. The first was spoilt in Tartarus, where the agent stood for 105 seconds in a gap its map says nobody fits into (fixed since: 214, not yet tried in the game). It met Wave-Makers in three rooms with the new way of crossing lava (203, 206, 207) and cleared all three. The Dracons' darts now hit 15% of the time (72% before). It also unlocked the bow, the shield and the spear. Elysium's ordinary rooms cost the most health now, about 95 a room. The costliest attack there was the hoplite statues' spear, which reaches farther than the agent assumed. It now leaves the whole reach and stays out until the spear has struck: in a replay of 54 recorded strikes, 3 hit instead of 19 (217, not yet tried in the game).

### 25 December 2026 (live109)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), stopped after 53 minutes to try newer code.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 43 | 41 | 2 | 2 of 2 (Alecto, Tisiphone) | 0 of 1 | 24 (the Hydra) |

In Asphodel the agent once stood still for 30 seconds on a narrow ledge between lava, under fire from three Spreaders, until it died. It knew a way off, but waited for a pause in the shooting that never came. It now leaves after six seconds, by a way no shot is crossing (212). It had also taken a boon that turns its ranged attack into a pulse around itself, useless against enemies hovering over lava (5 of 60 hit, against 112 of 126 with other boons); it now leaves that boon alone (213). The other attempt reached the Hydra on 75 health or less, after an Asphodel mini-boss room had cost 255. No Wave-Maker came up, so the fixes 203, 206 and 207 stayed untested.

### 25 December 2026 (live108)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, the first with the changes 200 and 201.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 75 | 70 | 4 | 4 of 4 | 1 of 2 | 27 (Elysium) |

A weaker session than the one before. A quarter of the health lost went to Wave-Makers: in two Asphodel rooms the agent stood opposite one across the lava for four to five minutes and never got to it. This version did not yet have the fixes for that (203, 206). A closer look showed that 206 does much less than its first simulation said, because that simulation's enemy stood still; a further fix keeps the way across when the enemy walks about (207; about half the time in the simulation, not yet played live). The Louts' lunges, which the agent now steps out of (201), hit 5 times in 138, against 16% before.

### 25 December 2026 (live107)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, the first with the changes 196 to 199.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 78 | 74 | 4 | 4 of 4 | 1 of 3 | 36 (Elysium's boss) |

It equals the deepest attempt so far: the agent beat the Hydra, crossed Elysium and died to Theseus and Asterius. The Hydra's darts, given to the agent since 196, hit 2 times in 92 (16 of 35 in live105); the two lost Hydra fights were lost to falling rocks, bites and roars. The fourth death was in Asphodel: the agent paced for more than two minutes on its own island while one Wave-Maker across the lava kept hitting it, because every dodge made it forget its way across. Since then a dodge no longer makes it forget (203; in a simulation of four such rooms it gets across in about half the time, not yet played live). In one other lava room the planner had no way on to an island at all, because its grid was too coarse for the narrow places to dash from; it now looks at finer steps when nothing else works (206, simulation only so far). The mod now also logs where the Hydra's falling rocks will land, as the rings on the ground show; the next session confirmed those positions (192 of 192 rocks), and the agent now walks out of the rings (204, 205; the dodge has not been played live yet).

### 25 December 2026 (live106)

A short batch that ended itself after 20 minutes: 14 rooms played, 14 cleared, no deaths, Megaera beaten (1 of 1), deepest 19 (Asphodel). Thanatos keeps a room's exits shut until he is spoken to, and the agent stood just off the mapped floor, from where it found no way to him. It then failed to read the pause menu when it tried to give up. Both are fixed (198), not yet played live.

### 24 December 2026 (live105)

A short batch with the hand-written policy (normal speed, Heat 0, no God Mode), stopped by hand after 27 minutes.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 21 | 20 | 1 | 1 of 1 (Megaera) | 1 of 1 | 29 (Elysium) |

The agent beat the Hydra, but lost 273 HP and two Death Defiances to it. The new dodge for the side heads' slams (184) worked in this one fight: none of 7 hit, against 23 of 26 before. The dodge for their darts did not: 16 of 35 hit. Most of those darts came from heads outside the picture, so the agent had no warning, although each dart was on screen for at least 0.6 s before it hit. Since then the darts' calculated positions have passed the check on recorded clips of three fights, and the agent is now given those on screen and walks or dashes aside (196; in a plain model darts hit 33% of the time instead of 66%, not yet played live). It also reads the direction of the main head's roar waves correctly now (197). The room for which the longer steps were made (194) did not come up.

### 23 December 2026 (live104)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 85 minutes, the first with five fixes made offline (184 to 188).

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights | Deepest |
|---:|---:|---:|---|---|---:|
| 62 | 59 | 2 | 4 of 4 (Megaera 1, Alecto 1, Tisiphone 2) | none reached | 23 (the shop before the Hydra) |

No attempt reached the Hydra. Two died in the same Asphodel elite room (B_MiniBoss02), one stood boxed in by rocks beside a magma pool at a room's exit for four minutes and was given up (fixed since, not yet played live: he now swings at such rocks when a walk stalls, 190), and time ran out on the last, one room short of it. In that elite room he also stood still between short steps; since then he keeps walking where the floor ahead is clear, which saves about 30 HP a fight in a model and has not been played live (194). None of the five fixes can be judged yet. The Spreaders hit 12 times from 166 volleys (0.07, against 0.09 before), and Alecto's saws cost 16 HP a throw in one fight (24 before). Tisiphone's rings cost 5.2 HP each, no better than before, but the case that fix is for did not come up. Asphodel rooms took longer (median 83 game seconds against 61).

A first try (live103) ended after five minutes without a room: the agent pressed "interact" beside the bed in the House, which starts a story flashback with no way out for it. That is fixed (189).

### 23 December 2026 (live101)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, and the best so far. It is the first with the fixes for getting stuck in Asphodel (179, 180) and with better boon choices and casts (178).

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 81 | 78 | 3 | 4 of 4 (Megaera 2, Alecto 1, Tisiphone 1) | 3 of 3 | 36 (Theseus and Asterius) |

All three attempts that had time to finish got through Asphodel and beat the Hydra; they ended in Elysium at depths 30, 30 and 36. In Asphodel's rooms before the boss the agent lost 38 HP a room on average, against 57 to 83 in the four other sessions since live096 that played more than ten such rooms, and it no longer stood still for minutes. This is one session with several changes at once, so it does not show which of them helped, and a second one has to confirm it.

Shockwaves hit 9 times from 56 launches. The Spreaders' volleys hit 25 times from 155, 19 of them from one elite Spreader, so the good result of the session before was partly luck. The Hydra is now the most expensive fight, at 224 to 301 HP. Merged since, but no Hydra fight has tested it yet: the agent also dodges the slams and darts of its side heads, and the mod reports the wind-up the coloured heads draw before a roar (184). In a reviewer's simulation of these three fights that loses 577 HP instead of 837; the simulation is only good for comparing versions.

A later session the same day (live102) was stopped early: 49 of 52 rooms cleared, 2,395 HP lost, and none of its three finished runs got past the Hydra. Its three Fury fights were won but cost 820 HP. The analysis found three causes; all three have a fix since, first played in live104. Alecto's thrown saws did 404 of the 569 HP she dealt; the agent now follows them as a cloud of likely positions, with a better model of how they leave the walls, and steers clear of it; in a simulation of 26 recorded fights that cuts their damage by about a fifth to a third (187). Tisiphone's rings cost about 2 HP each when the agent sees them being wound up and 22 HP when she winds up off screen, because it then walks into the next ring (185, fixed: it keeps timing a wind-up it has lost sight of and recognises a ring from a wave it sees; in a replay of seven sessions that catches 15 of the 16 rings it missed). And in one Asphodel room the agent stood still for 47 seconds under fire, because it had ruled out every way it could still walk (186, fixed: it now tries a failed direction again once it has moved on, or after 3 seconds). The Asphodel Spreaders' fans of pellets were a further cause: caught between several of them the agent stood still, because every step touched the path of some pellet. It now works out when each visible pellet arrives and takes the walk that meets the fewest (188); in simulation that saves a fifth to a half of those hits, and it is not played yet either.

### 23 December 2026 (live100)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 94 of its 100 minutes.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 68 | 64 | 3 | 4 of 4 (Megaera 2, Tisiphone 2) | 1 of 2 | 34 (Elysium) |

Witch shots hit 0 times from 124, and the Spreaders' volleys 2 times from 176 (23 from 101 before the agent dodged them), so the dodge for those two kinds of shot (168) works. The dodge for the Wave-Makers' shockwaves does much less: 46 hits from 118 launches (0.39), with the session before 51 from 158 (0.32), against 0.42 without it. In one fight the agent stood on the wrong side of the lava for about 170 seconds and took 32 of those hits, because in rooms with lava it never searched the whole room for a way across. That is fixed since (180), as is the ledge of the session before (179).

The batch ended early in Eurydice's room: the agent stuck on a wall corner below the ledge it has to dash over to reach her. That is fixed too (182), first played in live102. Tests and reviews ran on the same computer during this session and may have slowed the agent's decisions.

### 23 December 2026 (live099)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), the first in which the agent also dodges the Wave-Makers' shockwaves (174). It ended after 55 of its 100 minutes: the hero got stuck on a narrow ledge beside the lava in B_Combat01 and stood still for six minutes. That is fixed since (179): after a few seconds the agent now dashes back off such a ledge. Also merged, first played in live101: a better ranking of boons, and one cast at each Bomber or Brimstone on the way in (178). And once he has stalled in a lava room, he may now look for a way across the whole room; before, he paced for minutes when the only crossing was far off (180). All three rest on simulations and replays so far.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights | Deepest |
|---:|---:|---:|---|---|---:|
| 44 | 41 | 2 | 3 of 3 (Megaera, Alecto, Tisiphone) | none reached | 21 (Asphodel) |

Shockwaves hit 5 times from 40 launches (0.13), against 49 from 104 (0.47) for the same kind of Wave-Maker in the three sessions before. Witch shots hit 2 times from 80 (0.03), so 6 from 139 since the agent dodges them, against 30 from 209 before. These are three short runs, and the elite Wave-Maker did not appear, so more sessions have to confirm it.

### 23 December 2026 (live098)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 100 minutes, the first in which the agent dodges Witch and Spreader shots it can see (168).

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 79 | 75 | 4 | 5 of 5 (Alecto 2, Tisiphone 3) | 1 of 2 | 24 (Hydra) |

All four deaths were in Asphodel: an ordinary room, both mini-bosses and the Hydra. Witch shots hit 4 times in 59 (0.07), against 30 in 209 (0.14) in the two sessions before; that is too few shots to be sure of the gain, and no Spreader appeared. The calculated positions of the Wave-Makers' shockwaves passed their check (82 shots the model had not seen, 50 needed), so the agent will also dodge those from the next session on (174).

### 23 December 2026 (live097)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), 95 minutes, before the fixes merged the same night.

| Rooms played | Cleared | Deaths | Fury fights won | Hydra fights | Deepest |
|---:|---:|---:|---|---|---:|
| 85 | 80 | 5 | 4 of 6 (Megaera 2 of 2, Alecto 0 of 2, Tisiphone 2 of 2) | none reached | 23 (the shop before the Hydra) |

Weaker than live096. The agent went into its first Alecto fight with about 44 of 150 health and into the second with about 139, and lost both. One earlier fix now has enough data: the Megagorgon's petrifying shots hit 0.28 times per shot over three visits, inside the limit set beforehand, so it stays (152). The calculated positions of Witch and Spreader shots held up on 542 more shots and pellets.

### 22 December 2026 (live096)

One batch with the hand-written policy (normal speed, Heat 0, no God Mode), and the first in which attack cues from enemies outside the picture no longer reach the agent. Earlier results, the first five Hydra wins included, were played with some cues a person could not have seen.

| Rooms | Cleared | Deaths | Fury fights won | Hydra fights won | Deepest |
|---:|---:|---:|---|---|---:|
| 68 | 64 | 4 | 4 of 4 (Megaera 1, Alecto 1, Tisiphone 2) | 2 of 2 | 30 (Elysium) |

Two of the four deaths were in ordinary Asphodel rooms (B_Combat06, B_Combat22) and two in Elysium (C_Combat09, C_Combat10). It is one session, so it does not show that the agent has become better. The fixes that were waiting for a live test all need more visits before a verdict. The batch ended about 7 minutes early because the agent waited in the House for a HUD that never came back; that is fixed since (167), but not yet tried in the game.

The session also logged enemy shots. The positions calculated for the shots of Tartarus's Witches (90 shots) and Asphodel's Spreaders (65 pellets) were typically about 8 world units from where the shots really ended, and in all 13 clip checks the shot was drawn close to the calculated place. The agent did not use them in that session.

Merged since, first played in live098: the agent dodges those two kinds of shot (168). It gets a rounded position and direction only once the shot should have been on screen for 0.1 seconds, and nothing about who fired it or when. Attack cues are judged against the picture the camera really shows, less the parts covered by the HUD (171), and the learned policy, trap launches and lit fuses now follow the same rule (170). The most expensive visit (B_Combat06, 343 HP) was mostly two Wave-Makers hitting a hero who stayed on the wrong side of the lava for 165 seconds (169). A first fix (172) was not merged: it could retry a crossing for ever and showed no gain.

### Morning of 18 December 2026 (live088 to live095)

Eight batches with the hand-written policy (normal speed, Heat 0, no God Mode): 317 rooms, 303 cleared, 14 deaths. live089 beat the Bone Hydra twice and reached depth 27 in Elysium. No batch stalled, so 142's give-up and reload was never needed and is still untried live.

| Batch | Rooms | Cleared | Deaths | Deepest |
|---|---:|---:|---:|---:|
| live088 | 24 | 23 | 1 | 14 |
| live089 | 95 | 90 | 5 | 27 |
| live090 | 46 | 44 | 2 | 24 |
| live091 | 3 | 3 | 0 | 3 |
| live092 | 27 | 26 | 1 | 20 |
| live093 | 64 | 61 | 3 | 24 |
| live094 | 25 | 24 | 1 | 17 |
| live095 | 33 | 32 | 1 | 20 |

The Witches' Circle (B_MiniBoss02) caused 5 of the 14 deaths, the most of any room (Asphodel's other mini-boss room 1, the Hydra 2). There the first Spreader fix (148) stopped the hero swinging and was reverted; with its rework (148c) in live095 the hero swung 24 times in a 54 s visit against none in live092, but still died there (165 HP lost against 262). That is one visit, not yet proof; the hero still needs to close in on the Spreaders.

### Overnight fixes and live087 (18 December 2026)

live087 (hand-written policy, normal speed, Heat 0, no God Mode) beat the Bone Hydra a third time and cleared three Elysium rooms without damage from the Chariot's ram (the 139 dodge), then stood in an Elysium room with the exits locked until the runner's watchdog ended the batch. The locked room was Thanatos's kill contest: after it, the exits open only once the hero walks up and talks to him. Merged since, each reviewed by two other agents and not yet seen live:

- 140: the Theseus and Asterius fight (Asterius first, safe swings at Theseus, a dash kept for the spear's release and return).
- 141: Elysium's arrow traps, hoplite spear statues and Flame Wheel death blasts, using only traps drawn on screen.
- 142: a stalled escape attempt is given up through the pause menu and the training save reloaded, so one stuck room no longer ends a batch; it checks Profile 1's files and the active save before and after (not yet triggered in a live batch), and never quits through the menus with Profile 1 loaded.
- 143: after a fight, the agent talks to a waiting character (Thanatos) when the exits stay locked.

A ranking of what cost the most health across live084 to live088 (144) led to five more fixes, each reviewed by two other agents and not yet seen live except where noted:

- 145: elite Witches' three-bolt volley (the largest source, 448 HP): stay out of the lane from her charge and keep crossing her line.
- 146: the Brimstone beam, estimated from the visible fire and stopped at walls: step off it for its 2.5 s, keep safe swings.
- 147: Alecto's enraged beam fans below a quarter of her health. Her thrown saws remain her largest damage source.
- 148 (reverted): a guard against the Dire Spreaders' cones in the Witches' Circle (B_MiniBoss02). In live092 it froze the hero, which did not swing for 54 s and lost 262 HP, so it was taken out until a rework keeps the hero attacking.
- 148c: a narrower rework. It never changes the button, only steers idle steps around the Spreaders' estimated pellets, and leaves deliberate holds alone. On recorded fights it cut the hero's standing time (for example 235 to 155 decisions) with swings unchanged. First live visit (live095): 24 swings in 54 s, against none in live092, but the hero still died (165 HP lost). Getting the hero to close in on the Spreaders is still open.
- 150: the Dire Skull-Crusher's touchdown in Asphodel's other mini-boss room (B_MiniBoss01). The blast is an ellipse (420 wide, 252 tall for the Elite), not a circle, so the hero now escapes north or south, remembers the blast until it lands (also while petrified) and never walks back into it. On recorded fights, escape dashes that clear the blast rose from 17 to 38 of 44 and swings from 494 to 509; the room did not come up in live095, so it is not yet checked live. The Megagorgon's petrifying shots, the bigger cost in that room, are still open.
- 149: Elysium's Splitter orbs and the shards they burst into.

### Elysium's boss reached (live086, early on 18 December 2026)

Hand-written policy, normal game speed, Heat 0, no God Mode. The second batch in a row to beat the Bone Hydra. This time the agent bought from the shop before the Hydra (150 Obols spent) and started the fight with 243 of 250 health. It then cleared seven Elysium rooms and reached Elysium's boss, Theseus and Asterius (depth 36), where it died with Asterius at 56% and Theseus at 84% of their health. The batch had 33 rooms, 32 cleared, one death.

The new movement in Asphodel (136) cost little in its first live rooms: 4, 37, 0 and 30 health, against 147 in the same B_Combat07 room in live084. These are single visits. The Elysium rooms that cost most were C_Combat02 (208: elite Longspears, a phalanx trap, an Artemis Trial) and C_Combat14 (215: arrow traps and Flame Wheels). A dodge for the Nemean Chariot's ram (139) is merged and in its first live run.

### First Hydra win (live085b, early on 18 December 2026)

Hand-written policy, normal game speed, Heat 0, no God Mode. In its first escape attempt the agent crossed Asphodel, reached the Bone Hydra with 74 of 225 health and beat it in 145 seconds of game time; it took 82 damage, was healed during the fight and finished on 105. It still left the shop before the Hydra without buying anything, with 644 Obols. It carried on through the post-boss room into Elysium, cleared its first room there and died in the second (depth 28). The batch had 33 rooms, 32 cleared. It was stopped early on purpose to start a batch with the next movement fix (below).

### live084, evening of 17 December 2026

Hand-written policy, normal game speed, Heat 0, no God Mode, one batch.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 50 | 48 (96%) | 2 | 3 of 3 (Megaera 1, Tisiphone 1, Alecto 1) | depth 24 (the Bone Hydra) |

The agent reached the Hydra with 86 of 225 health this time, against about 24 in the two fights before, but still lost, with the main head at a third of its health again. The batch ended early when the hero stood still for four minutes at Eurydice's low wall; the cause is not known yet.

The clearest finding is about movement in Asphodel. When the hero lines up a dash over lava it taps a key for 35 ms and waits until it stands still, which moves it 12 to 18 units in about half a second. In the two costliest rooms of the batch these slow steps took 88 of 173 and 91 of 123 seconds while enemies kept shooting (147 and 364 health lost). That fix is now merged (136) and in its first live run. Two smaller changes are merged: the agent now sees the skull a door shows for a mini-boss room and avoids such doors when its health is low, and it can carry on from the Hydra's defeat into Elysium.

### Live session, late evening of 17 December 2026

Hand-written policy, normal game speed, Heat 0, no God Mode, two batches in one game. Counts are rooms as the batches log them.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 68 | 64 (94%) | 4 | 4 of 4 (Megaera 2 of 2, Alecto 2 of 2) | depth 24 (the Bone Hydra, reached twice) |

Both Hydra fights were lost, but the agent started them with about 24 of 225 health and used its remaining Death Defiances. In the first of them it still took the Hydra to a third of its health. Looking into why it arrived so weak turned up a plain bug: in the shop before the Hydra it ran out of its own time limit on the walk to the counter and left without buying anything, with more than 200 Obols in hand both times. One of the other two deaths was an input fault, a movement key that stayed held after the Mac took focus away from the game.

Fixes for all of this passed the full test suite and are in their first live run: time to reach the shop's wares, dodges for the Hydra's slams and darts, tracking of the magma pools that a player can see on the floor, releasing held keys after an interruption, and a way into Eurydice's room.

### Night of 17 December 2026

Hand-written policy, normal game speed, Heat 0, no God Mode, one batch of 100 minutes. Counts are rooms as the batch logs them.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 87 | 81 (93%) | 6 | 3 of 3 (Megaera 1 of 1, Tisiphone 2 of 2) | depth 24 (the Bone Hydra, reached twice) |

This was the first session with the repaired movement in Asphodel: 11 of 12 ordinary and mini-boss rooms there were cleared, against 6 of 9 and 1 of 3 in the two sessions before. The samples are small. Both Hydra fights were lost. In the first, the agent kept hitting the main head, which takes no damage while its side heads live. Three of the other four deaths were in Tartarus rooms with several elite Witches, where it dodged every weak bolt and hardly ever attacked; the fourth was in Asphodel, chasing an enemy spawner.

All three causes then got a fix (side heads first; close in on the Witches after 1.5 s without a swing; do not let a spawner's summons turn the hero back), and the session above was their first live run.

### Evening of 17 December 2026 (two batches)

Hand-written policy, normal game speed, Heat 0, no God Mode, one batch of 100 minutes. Counts are rooms as the batch logs them.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 92 | 84 (91%) | 6 | 3 of 6 (Megaera 2 of 2, Alecto 1 of 3, Tisiphone 0 of 1) | depth 20 (Asphodel mini-boss) |

From the second attempt on, the agent played with far more permanent upgrades than before: its Mirror of Night buyer had been stopping early and had left 7,413 Darkness unspent. Earlier sessions are therefore not a fair comparison. The two remaining rooms were stalls, both cleared on a retry: standing still in a notch beside a spike plate (a fix is merged, not yet tried live), and spending 11 minutes killing what an enemy spawner sent across the lava instead of the spawner (fixed, see below).

A shorter batch followed (40 rooms, 37 cleared, 2 deaths) with a better answer to Alecto's saw, dodges for Asphodel bombs and the elite Witches' bolts, and more attacking. Alecto lost both fights, which is too few to call her solved. The batch was stopped early because watching it showed why Asphodel goes badly: on any route across lava the agent moved in tiny taps meant for the last step before the edge, at about a tenth of walking speed. It now walks normally and taps only near the edge, and it heads for an enemy spawner across the lava instead of fighting what the spawner sends. In simulations from 15 recorded positions, 11 reach an enemy faster than before or for the first time, and none is worse. The results of its first live run are above.

A full three-hit sword combo is built but switched off; replays suggest it would add only about 3% damage as it stands.

### Earlier on 17 December 2026 (two batches)

Hand-written policy, normal game speed, Heat 0, no God Mode. Two batches, about 2 h 15 min of play; a third, cut short by a low battery after 32 rooms, is left out. Counts are rooms as the batch logs them.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 122 | 112 (92%) | 8 | 4 of 9 (Megaera 1 of 2, Alecto 0 of 3, Tisiphone 3 of 4) | depth 21 (first time past the Asphodel mini-boss) |

The agent beat the Asphodel mini-boss for the first time and went one room further. Five of the eight deaths were Fury fights, three of them against Alecto, and three were in Asphodel. Two more logged rooms are one visit in which it got stuck (see step 4 below).

### Earlier session (15 December 2026)

Hand-written policy, normal game speed, Heat 0, no God Mode, one batch of 100 minutes. Counts are rooms as the batch logs them.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 91 | 84 (92%) | 7 | 5 of 5 (Megaera 2 of 2, Alecto 1 of 1, Tisiphone 2 of 2) | depth 20 (Asphodel mini-boss) |

Every Fury fight was won, though three of the five ended with 10 health or less. Asphodel is now the wall: five of the seven deaths were there, in 10 rooms. One session is a small sample, and one Alecto win does not show that the reworked saw response is the reason.

### Previous session (14 December 2026)

Four batches, about 5 h 40 min of play.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 318 | 283 (89%) | 24 | 13 of 22 (Megaera 4 of 8, Alecto 2 of 7, Tisiphone 7 of 7) | depth 20 (Asphodel mini-boss) |

Tisiphone is no longer a problem: the agent beat her in all seven fights. Alecto is now the main Tartarus wall: both wins came in the first batch, and the agent lost all four fights after the new homing-saw response went in, so that response was reworked before the 15 December session. Nine of the 318 rooms were won Fury fights that the batch logged as timeouts, because the game confirms a boss clear several seconds after the death animation starts; that was fixed before the third batch, which logged no timeouts. Half of the 24 deaths (12) were in Asphodel, where the agent's movement around lava and fire attacks is the next thing to fix.

Recent fixes, each checked offline against recorded fights and reviewed by two other agents:

- **Tisiphone's whip**: the agent steps off the line of her drawn whip charge. Whip damage in her fights fell from about 120-130 per fight (7 December) to 8 in the one fight on 12 December.
- **Fury lightning**: the agent walks or dashes out of drawn lightning circles. Lightning damage across the Fury fights fell from 825 to 24 between the 7 and 12 December sessions.
- **Stuck at an edge**: when the agent cannot match the hero's position to the room map, it no longer keeps pressing into a wall it has already failed to move through. Edge-stall damage in Tisiphone fights fell from 20 to 10 or less.
- **Tisiphone's ring of orbs**: the agent's model of the orbs now turns the way the game data says, covers the gaps between orbs far from her and allows for orbs that arrive slightly late. Together these cut recorded ring hits the model called safe from 51 to 10 of 66.
- **Alecto's rage bolts**: during her rage build the agent works out where her ten bolt lines will run from her drawn position and facing, and moves into a gap between them instead of standing on one. In replays of recorded fights, volleys landing on the hero fell from 91 to 23 of 210. Not yet tested in the game.
- **Reward hacking**: three agents audited the learning code for ways a learned policy could raise its reward without playing better. Fixed: a charmed or despawned enemy no longer counts as a kill, healing and Death Defiance can no longer hide damage taken, enemy healing no longer pays twice, a room clear must be confirmed by the game, and PPO learns from the actions it actually chose. The audit also found that the mod passes positions of enemies that are off screen; that is not fixed yet.

### What is being worked on next

1. **Asphodel movement**: the agent turned back and forth about twice as often in Asphodel as in Tartarus. An analysis of recorded runs traced 80% of it to a close-range step-away, step-back loop (mostly against bomb-throwing enemies), with lava re-entry a smaller cause. The fix cuts these reversals from 16.6 to 3.1 per minute in replays of recorded fights, keeps the hero moving between swings at bombers, blocks stepping straight back onto lava, and leaves Tartarus and Fury play unchanged. In its first live session, damage per Asphodel combat room was 52 against 72 the day before, and lava damage 6 against 10, but over only 9 rooms, so this is not yet proof.
2. **Off-screen enemies**: pass the policy only enemies inside the camera view. Done offline: attack cues of enemies out of the picture have been withheld since 162, and since 26 December (234) the agent no longer knows their true place either. It remembers where it last saw them and searches the room when they are gone. Next: see in the game how long the searches take. Earlier steps: The game has no direct query for it, so the mod now logs what the scripts ask of the camera (zoom, lock and pan targets). A first box round the hero, fitted on recorded clips (agreeing with 93 of 94 hand-labelled enemies), is in place behind a filter that is still off: the 15 December session logged the camera fields and confirmed the box width in Asphodel, and showed that the camera follows the hero in Fury fights too. Near room edges the camera follows only part of the hero's movement or stops, so the hero is then off centre; recorded camera requests now explain this in Tartarus. An audit on 19 December showed that the hand-written policy also reacted to attacks of enemies off screen, which a human could not see. Out of 181,082 recorded decisions from 18 December's sessions and the ones just before, its attack timer read such a pose in 4,330 and its dodge for ranged attacks in 1,819 (estimated from a model of the camera). **All results above, including both Hydra wins, were played with that help.** The policy now ignores attack poses and firing times outside a cautious view box (not yet tried live); it will dodge less until it can see enemy shots that are drawn on screen. The checks that hide attack signals of off-screen enemies now follow the camera where it stops at a room edge, instead of assuming the hero is in the middle of the picture (22 December, not yet tried live).
3. **Alecto's homing saw**: about half her damage, and not visible once thrown. For 4 s after her drawn saw charge the agent now circles her instead of standing still or swinging close to her. The agent lost all four live fights with the first version. A follow-up, which won its one live fight with 10 health left, keeps ordinary combat moves inside the circle, never stands still casting or swinging next to her, and steps round the saw's launch path instead of freezing; in replays, changes of circling direction fell from 46 to 16 and standing-still decisions from 197 to 163. Her enraged saws still did most of the damage in that fight (112 of 140).
4. **Asphodel**: its enemies, lava and mini-bosses. The shockwave-punching Bloodless were the main damage in two of the five latest deaths. In one room (B_Combat03) the agent also spent about 400 seconds wandering on the far side of the lava from two enemies before closing in. A fix is in place, not yet tried live: when the enemy moves, the agent now keeps a lava crossing that is still useful instead of dropping its route. Across the two latest sessions, shockwave-punching Bloodless caused 27% of Asphodel damage (590 of 2,215 health). The agent now sidesteps their wave: in a simulation on the 15 December session's recordings, wave hits fall from 39 to 9 of 41 with no extra lava entries. In two live sessions on 17 December, 3 of 14 waves hit, against 41 of 60 on 15 December, over few rooms; B_Combat03 did not come up, so that fix is still untried live. Those sessions also brought two new faults, both fixed. When a Gorgon petrified the hero, the agent only held movement keys, which do not break the stone; it now taps attack and special, and broke out 23 times in under 0.9 seconds each. And in B_Combat02 the hero stood still for 7 minutes on a strip of dry ground too narrow for the agent's own safety check; after a long stall it now accepts a smaller margin (not yet tried live). Bomb throwers were the largest source of Asphodel damage in the earlier 17 December sessions; a dodge for their bombs is merged, not yet tried live. When the search for a way over the lava gives up, the agent now takes one worked out beforehand for each island (262): in a model of four recorded fights it gets to the enemy in 30 of 31 runs, before in 21. Not yet seen in the game. In live118 this was not enough: he paced for minutes opposite Gorgons and a Wave-Maker on the next island. Since 27 December he also crosses when his target hovers over the lava itself, and finds his way to the crossing along the bank (276; in a model of that visit he wins 12 of 12 fights in 42 s, before 4 of 12 in 100 s; not yet seen in the game). Since 27 December a dash over the lava may also land a little short of the enemy's bank, for a few health, instead of waiting for a launch from which every landing is dry (277); in models of five recorded rooms it joins the enemy in 10 to 36 s instead of 21 to 106, not yet tried in the game.
5. **Stuck in A_Combat11**: the 14 December session's final two rooms both ran out of time there, with the hero wedged on a pit-ledge tip while enemy spawners across the pit kept sending enemies. The combat route search only looked in a fixed area round the hero, and the only way to the spawners left it. The fix searches the whole room once that search has genuinely failed; in replays from the stuck spot the hero reaches the spawner 12 times in 12, against 1 before. The room came up once in the 15 December session and cleared normally; whether the hero met the same ledge has not been checked.
6. **The Bone Hydra and its mini-boss**: arrive with more health (the shop fix above), then see whether the new dodges for the Hydra's attacks hold up live. A further cause of weak arrivals turned up on 19 December: the agent scored every shop door low, however hurt it was and however much money it had, so it walked past shops it could afford. It now prefers a shop when badly hurt and able to pay, unless a free heal or a first hammer is on offer (not yet tried live). Once inside, a hurt agent could also spend the price of a meal on a smaller health upgrade standing nearer; it now looks for food first (not yet tried live). In the Hydra fight itself, the agent counted its dash as still recharging for too long beside lava and so missed chances to dodge; that is fixed, there and in the other rooms (not yet tried live). The Megagorgon mini-boss on the way costs up to 200 health with its freeze shots; two versions of a dodge for them did not help enough in replays and were dropped. A third, merged on 19 December, estimates the shots from the launch a player sees and dashes through them just before they land. In simulation it cuts the hits from 52 to 16 a fight, but the simulator is poor on absolute cost, so live fights decide whether it stays. The game marks mini-boss rooms on the door, so the agent is being taught to pick another door when it is low on health.
7. **Retrain the learned policies** on games from the improved hand-written policy with the fixed reward, then compare them live.
8. **Enemy shots in flight**: the game does not give their position, so the agent cannot see them yet. In live096 the mod logged where shots are fired and where they end, and a position calculated from the launch matched for ordinary Witches and Spreaders. Next: give the agent those two, only while the shot should be on screen (`collab/handoffs/163-visible-shots.md`). Since then the Spreaders' and Wave-Makers' shots, the Hydra's and the Dracons' darts and the bolts of Elysium's ballistas passed too and are in use. Elite Witches and the Megagorgon's freeze shots failed the test. Since 26 December the Wave-Makers' fast ground waves are passed on from a little farther out, still only inside the picture: 243 instead of 133 of 436 recorded hits would have come with 0.3 s of warning (245); in live114 17 of 98 waves hit (0.23 a wave before).
9. **More damage from the sword**: the agent only ever plays the first swing. By the game's numbers the sword's special with one swing in between does about twice the damage a second (74 against 38) and stuns for longer. Three sessions played both ways in turn, room by room, to keep the special only if it proved better (`collab/handoffs/218-nova-weave.md`); after three sessions and 227 rooms it did 1.07 times the damage (90% interval 0.92 to 1.24), so the agent keeps to plain swings. Since 27 December 2026 it can also take the Adamant Rail, a rapid-fire gun, for a trial (295); its first live session is still to come, and the sword stays the default.
10. **Elysium's ordinary enemies**: the costliest attacks there, one at a time. Hoplite spears (217): the agent leaves their real reach and stays out until the strike is over. Chariot rams (219): it now dashes through the ram as it arrives; 6 of 55 hit it in live112, 21 of 55 before. Bow Shades (220): it walks across the arrow's line from the shot until the arrow is past, where it used to stand and swing. The rams' and the arrows' dodges have passed their checks in the game; the spears' is not judged. Flame Wheels (240) ran into it and exploded in 19 of 54 cases, 13 of them in the two rooms where it died in live113; it now dashes through one as it arrives. The shield Shades' slam (242) sends a wave along the ground that hit it 9 times in 15; it now leaves the wave's line, or dashes through the wave. In live114 6 of 15 wheels still hit it, five of them in one room, and 1 of 6 slams did; both need more cases. Splitters (266): when their orb bursts on the hero it stuns him, and all ten shards start through him; since 26 December the agent dashes just before they go. Not yet seen in the game. Theseus (229): his spin hit in 10 of 48 cases, against 8 blows in 5 spins before the change; in his second phase his god's strikes hid the wind-up from the agent, which is corrected (269). His thrown spear also comes back along its line, and 6 of 45 returns hit the hero, who had stepped back onto it: he now stays off that line until the spear is back (270). In his second phase a god's Wrath strikes the ground under the hero again and again for almost five seconds; since 27 December he runs and dashes out from under it (274; tried in a model and on recordings, not yet in the game).
11. **The Temple of Styx and Hades**: the agent has reached the Temple six times (live114, live116 to live120) and crossed it once, in live119, as far as Hades. Rules for the Temple's enemies and for Hades' own attacks are in (237), built from the game's data and tried only against a made-up fight, where Hades does between a fifth and two fifths of the damage a minute that he did before, at the price of a fight almost twice as long. In the first real fight most of his timings held; what his rings and skulls reach did not. That is corrected since (281): the agent now plays each dash forward against a ring, which in the corrected model takes the loss on his first health bar from about 570 to 475 HP a minute; the next fight will tell. The Temple's gas traps, which cost 200 HP in two rooms of live119, are now kept clear of (280). The way through the Temple is in as well (236): the side wings by the icons over their doors, the sack for Cerberus, the last door, and what follows a win. A win counts only if every frame since the House shows normal speed, God Mode off and Heat 0. The Temple's Snakestones ended live117's first attempt: they aim three or five beams that close on the hero, and since 26 December the agent plays each way forward against the turning beams and leaves the fan before it closes (267; in a model with only Snakestones it loses 66 HP a fight instead of 183). In the game the way into the wings and back worked; the rest has been tried only on the rooms' real maps in a simulation.
12. **Melee lunges**: most hits by ordinary melee enemies came after the agent had already dodged: the drawn wind-up ends just before the blow, and it stepped back into the line. It now stays off the line until the blow is over, for Louts and Numbskulls (201, 225, both seen to work in the game) and since 26 December for Asphodel's plain Bloodless (241). Two reviewers found that a third of the latter turn halfway through and start again while the picture shows the same pose; the agent now follows that turn, for all of these enemies. In a model on eight recorded rooms, three plain Bloodless land 0.6 instead of 4.7 blows a fight. Tartarus' Thugs (243), 706 health in eleven sessions, get the same rule: 0.05 instead of 1.2 hits a fight with three of them in a model on open floor. In live114 none of 41 Thug blows hit, and 3 of 70 wind-ups of plain Bloodless.
13. **Brimstone beams** (Tartarus): 848 HP lost to them in ten sessions. The agent misjudged where a turning beam lay and paced on the spot inside it. Since 26 December it follows each beam it saw fired step by step, as a player's eye does, and when it loses health to a beam from outside the picture it works out where that one comes from (244). In a simple model of a fight with two of them the loss falls from 5.6 to 1.7 HP. In live114 33 launches cost 49 HP, 1.5 each against 0.93 before; too few to judge, but no gain so far.
14. **Bomb throwers** (Tartarus and Asphodel): when the hero stands close, a Grenadier throws three bombs round itself, which hit in 26 of 45 recorded cases. The agent took them for one circle and dashed too early. Since 26 December it works out from the way the Grenadier faces where and when each one goes off, and walks out between them (247). Replayed from those 45 moments on the rooms' own maps, 3 bursts hit instead of 27. A Pitcher's two balls hit in 53 of 240 throws, because the agent looked for their line between the Pitcher and itself; they fly the way the Pitcher faces while it winds up, and the agent now leaves that line (248). In a model of the balls, 30 instead of 69 of 220 recorded throws hit. In live114 none of 9 bursts and none of the recorded Pitchers' throws hit; both need more cases. The Wretched Pests of Tartarus throw small mines, which do 5 damage each. The agent treated every one as a wall, and in live117 a field of them held it for over four minutes; since 27 December it walks through and dashes as they go off (273). In a model with one or two Pests it loses 2.4 HP a fight; not yet seen in the game. The armoured Pest of the Temple throws bombs at the hero as well, 4 of 18 throws hit; he now walks out of where they land (275; also only in a model so far).
15. **Idle resources**: every planned Mirror rank is bought, and Darkness, Nectar and Obols pile up. Since 26 December the agent talks to Nyx so that the Mirror offers its second sides, and then takes the one that adds damage for every different god in its build (263); both happened in live118. When it next meets Patroclus in Elysium it gives him a Nectar for a keepsake that makes the hero untouchable for a second after a hit (19% of the health lost in the last four sessions fell in such a second), and takes the better of his two offers (264); not yet seen in the game either. On the way to a door it now also stops at a Well of Charon, for healing, a lost Death Defiance or a damage tonic, and keeps enough Obols for a boon and a meal at the next shop (265, 278); not yet seen in the game.

## Scope

The first goal is to beat the game end to end. That includes the permanent boosts a player builds up between runs, such as Mirror of Night upgrades, because they make escapes far more winnable. Eventually the agent should do everything a player can do: talk to characters and give gifts, complete side quests (the Fated List), unlock every weapon and aspect, fish, fill the Codex, raise the Heat, and see the story through. `docs/plan.md` has the staged roadmap.

## How it works

```
Hades (macOS build, one instance)
  │  mod/AgentBridge.lua: read-only Lua mod, ~20 observations per second of game time
  │     game → Python: JSON lines on the game's stdout
  │     Python → game: a small command file the mod polls (only "speed", "interval" and "ping")
  ▼
agent/bridge   parse the stream, attach to the running game, send commands
agent/input    Quartz keyboard and mouse events, with safety stops (STOP file, human mouse movement)
agent/env      Gymnasium environment: one episode is one combat chamber
agent/policy   hand-written baseline (+ an "unstick" wrapper for walls and pots)
agent/macro    everything outside combat: boons, dialogue, pickups, doors, the House route
agent/learn    behaviour cloning and PPO (PyTorch, Apple Silicon MPS)
agent/runs.py  per-run records: parameters, code snapshot, metrics, screen-recorded clips
```

**Visible information only.** The mod passes the policy only what a human can see:

- positions;
- health bars as fractions;
- the HUD numbers, and only while the HUD is shown;
- door reward icons, and only once the doors are lit;
- the boon cards on screen;
- shop items, their prices and the "use" prompt, as drawn;
- attack warnings that are drawn on the floor, such as Megaera's lightning.

Exact enemy health, unrevealed rewards and similar hidden values are used only to compute rewards and metrics, never as policy input. This is tested. Enemies outside the camera view are passed only with the place where the agent last saw them (234).

**Game speed.** Training runs use a faster game speed: 3.0 gives about 2.3x real time. Evaluations always run at 1.0.

## Running it

Requirements: macOS on Apple Silicon with Rosetta 2, your own copy of Hades (Steam), conda, ffmpeg, and Accessibility and Screen Recording permission for the terminal. The agent takes over the keyboard and mouse while it plays.

```bash
conda env create -f environment.yml          # env "hades"
mod/install.sh                                # install the bridge (reversible: mod/uninstall.sh)
python -m scripts.run_game --session s1 --obs-every 1 &   # launch the single game instance
# load a spare save slot in the game, then:
python -m scripts.run_agent --runs 3 --rooms 80 --max-minutes 20 --name my-run
python -m scripts.make_report                 # runs/report.html: comparison table and clips
python -m scripts.quit_game                   # gives up a run in progress, then quits through the menus
```

Learned policies: `scripts/train_bc.py`, `scripts/train_ppo.py` and `scripts/eval_policy.py`. Checks: `python -m pytest -q tests` (over 1,000 tests) and `python -m pyflakes scripts agent`.

Use a spare save slot. The mod never changes gameplay, and `mod/uninstall.sh` restores the original game script.

## Notes

- `docs/plan.md` has the plan and known gaps. `collab/STATUS.md` has the detailed status and how to resume.
- `docs/game_state_reference.md` documents where each piece of on-screen state lives in the game's Lua scripts. It quotes short excerpts for reference. The game and its scripts are © Supergiant Games.
- Built with several AI coding agents working together: Claude Code leads; Codex, Grok and Antigravity implement and review, and fixes are reviewed by two agents other than their author (small corrections made after a review are not always reviewed again). Briefs and reviews are in `collab/`.
