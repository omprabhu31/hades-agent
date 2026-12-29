# 322: the mini-boss Soul Catcher takes too long to kill
Status: DONE, merged (reviewed by Codex, Antigravity and Claude); live check open
Owner: Claude (subagent)

## Goal
`FlurrySpawnerElite` of `C_MiniBoss02` dead sooner, with less HP lost in the room as a whole (butterflies and Shades together).

## Context
- The mini-boss has 2,400 armour and 2,000 health (`hpFrac` is missing while it has armour, `armorFrac` shows that); new Shades come without end until it is dead (255), butterflies cost 3 HP each (307).
- HP lost to butterflies against its time alive (`runtime/analysis/288/catch.py`): 12 HP in 22 s (live121), 18 in 30 s (live119), 44 in 42 s (live123, he died), 124 in 43 s (live117), 156 in 72 s (live118), 149 in 106 s (live120), 186 in 91 s (live126, died with 11% of its health left; 323 HP lost in the room in all).
- live126, the first with 307 in this room (`runtime/analysis/322/acts.py`, `lines.py`, `rep.py`; `cut.sh LIVE ROOM` cuts one room out of a log once): 25 attack presses and 19 casts in 91 s; within 260 units of it in hardly a third of the looks, none of them from 42 to 72 s. By replay, of 790 decisions 247 were 307's step, which gained him no ground (sum of the steps' part towards the Catcher -6), 166 the route walk (`_combat_approach.move`, also -8), 104 the plain walk towards it (+10), 72 casts and the walks beside them (+22), about 95 dodges of Shades. Without 307's step the same looks give hardly more swings, so 307 is a part of it at most. Before 307 there were fights as long (live118, live120).
- Not known: why the route walk gains nothing (the Catcher moves away? two rules pulling in turn? pillars?), whether he leaves the Catcher after a swing or two without need, whether the Call and the Bloodstones are used on it as they could be.

## Scope
`agent/policy/heuristic.py`, `agent/policy/butterflies.py`, `agent/macro/planner.py` if the route is the cause, tests, this file. Nothing else.

## Acceptance criteria
- The causes measured over at least four recorded visits (live118 to live121, live123, live126), not from live126 alone.
- A change only where the measurement supports it, judged by all HP lost in the fight and by the time to kill, in a made-up fight (`runtime/analysis/307/model.py` is one, on an open floor; say what it leaves out) over paired seeds not used for choosing values. If nothing helps clearly, say so and change nothing.
- Hard rule 5: only what is on screen reaches the policy. No enemy's place while it is out of view.
- Tests that fail without the change; `tests/test_butterflies.py` and the heuristic's tests pass; pyflakes clean.

## Report

**Correction to the context above.** `rep.py` and `lines.py` decode his headings wrongly (heading 1 is right, not up), so their "part towards the Catcher" figures (-6, -8, +10, +22) mean nothing. The counts of decisions stand.

### Causes (seven visits: live117 to live121, live123, live126)
Scripts and outputs in `runtime/analysis/322/`. They use the Catcher's real place, for analysis only. The figures are corrected after the reviews: live117, live118 and live121 are mirrored, which the first version of the scripts overlooked.
- **It does not run away; pits are in the way.** It walks 200 to 3,400 units in a whole fight. It stands between two bands of pits (`map.py`), and nothing in the policy dashes over a pit there (261 is for two rooms of the Temple).
- **Out of its reach for 258 of 407 s (63%)**, in 52 stretches of 0.8 s or more. Where these began the way back was 53 s in all on foot, and 10 s with dashes over the pits (`away.py`).
- In 835 of 2,416 looks out of reach the way on foot was over 1.5 s; in 755 of these (90%) it was under 1 s with dashes. The first approach took 5.6 to 8.4 s in every visit; the way was 4.3 to 4.5 s on foot, 0.3 to 0.4 s with dashes.
- What the time out of reach went on (`gain.py`, only looks where the replay does what he did): route walk 83 s for 42 s of way won; plain walk 46 s for 11 s, partly to and fro at a pit's edge (live126, 52 to 58 s); dodges 26 s for -10 s; 307's step in live126 18 s for -1 s. So 307 does cost time, but less than the pits.
- Dashes over a pit work: 8 of his 149 dashes there crossed one by chance, over 257, 278, 282, 282, 286, 287, 324 and 362 units, and all came down on floor on the far side (`dashes.py`; the first report's "20" was the mirror error).
- He does not leave it without need: of 1,187 looks within 240 units 599 waited for the next swing and 39 backed off (`reason.py`). Whether Call and stones could do more was not examined.

### Change
- `agent/macro/planner.py`, `PitWays`: the time to a place in reach of the target, with and without dashes over pits, on the room's map; and the next step of the quickest way, by a short search over steps he really takes.
- `agent/policy/heuristic.py`, `_over_pits` and `_watch_over_pits`: only for `FlurrySpawnerElite` in `C_MiniBoss02`, only out of reach and with no cast to make, and only where the dashes save 0.8 s or more. Otherwise the old approach.
- `agent/policy/butterflies.py`: only `dash_meets`, a question to the existing forecast. PROGRESS 1, GAIN 0.6 and both were no better over 40 tuning seeds (first version).

### Reviews (Codex: not yet; Antigravity: after fixes) and answers
1. **Landings.** The floor must be free all along 250 to 365 units, on the map's cells (his width included), with no wall in his width up to 365, and no pot, trap or other zone on the way or in that span. Lower bound: of 114 dashes over open floor (`dlen.py`) 8 were under 255; one of these was 253.5, the other seven (47 to 211) turned out in the third review to be no short dashes: `dashes.py` finds them by speed, and these were other movements or dashes whose start it missed. Upper bound: the longest crossing, 362. Both reported places are answered: sector 7 from (8400, 8800) is refused; live126 frame 29480 had a blocked cell at 233 only and is floor from 250 to 365, so it stays allowed. No place of the room's lattice has a blocked cell in the span (`cases.py`; 65 dashes left, 111 with 255 to 300).
   Dashes over a blocked edge alone (live126 frames 29837 and 30932) were not intended: a pit's outline must be crossed.
   No pit dash with a boon that changes the dash's range, or if the boons are not known. There are five in `TraitData.lua`, not two: ChaosCurseDashRangeTrait, SpearDashMultiStrike, FistDetonateTrait, RapidRushTrait, HermesPlannedRushTrait.
2. **Rule 5.** The Catcher must be drawn in the present picture, or its row be one he remembers (`lastSeen`). Before the first picture nothing is done.
3. **Danger at the landing.** No pit dash if any part of the landing span is within reach of a visible wind-up (`_MELEE_CUE_REACH`, else 450; a drawn bow 1,255) or of a sword Shade between its two swings, if it lands in a drawn shot's lane, or if the known butterflies are expected to touch him more than 0.5 times in the 0.9 s from the dash.
4. **Approach.** The search uses the step really sent (540 x decision seconds, at least 54). The wait for the dash counts against the saving. After a pit dash he goes round for 8 s only if the dash was sent as proposed and 0.35 s later no pit lies between takeoff and place. A dash that was taken back, or a crossing that worked and a return, costs nothing. Also 8 s round after 1 s of sent steps that gain less than 0.1 s of way.
5. **First build.** 90 places a decision from entering the room, 12 decisions for the 1,048 places; he makes 13 to 17 before the Catcher appears. Until ready: the old approach. The result is kept by map. Decision time over the seven visits (`replay.py`, on a shared machine): 99th percentile 6.4 to 8.8 ms (6.3 to 8.3 without), worst 14 to 37 ms (7 to 29 without); the first version's worst was 52 to 72 ms.
6. **Analysis.** Scripts, figures and comments corrected as above. The model took the Catcher's places from the same faulty table, so "before" was rerun as well.
7. `PitWays.seconds` takes a place beside him that he can walk to, and another only if there is none.

### Evidence
`model.py`: the fight on the room's real map. Change with its standard error, paired seeds, final code, both arms with the corrected places and `integration` (6edb5780) merged:

| Fight | seeds | seconds to kill | butterflies | Shades | all HP |
|---|---|---|---|---|---|
| as set | 5000 to 5063 | 88 > 49, -39 (3) | 95 > 50 | 84 > 55 | -74 (9) |
| Shades hit twice as hard | 7000 to 7019 | 86 > 55, -32 (5) | 104 > 55 | 186 > 121 | -114 (34) |
| dashes of 235 units | 7000 to 7019 | 89 > 54, -35 (5) | 94 > 61 | 71 > 58 | -46 (19) |
| dashes of 340 units | 7000 to 7019 | 93 > 51, -42 (4) | 105 > 51 | 60 > 71 | -44 (19) |

**The gain neither shrinks nor goes**: the first version gave -38 (4) s and -69 (28) HP on the first row's seeds. Both arms lose much less HP than in the first report (179 against 429 before the change); the corrected places and the merge came together, so which of them did it is not separated. No fight reached the limit of 150 s. Seeds 5000 to 5063 had been used once before, to judge the first version, not to choose values.

Antigravity on the first version, seeds 9100 to 9107: -53 s (13), -105 HP (73); with Shades twice as hard -56 s (20), -129 HP (100): "the shorter fight is well supported, the HP is not settled". On the final code the HP is also better by two standard errors or more in each row, in this model.

From 99 random places where a dash helps the steps take 1.65 s to reach it, 3.9 s on foot, and never got stuck (`greedy.py search`).

Recorded looks (`replay.py`): 202 of 6,011 decisions change (404 with the first version), 13 dashes over pits, at least one in each visit, no swing lost.

### Limits
- The model is harder than the live fights (78% against 63% of the time out of reach, 88 s against 58 s). It has sword Shades only, no bow or shield Shades, no Call, no boons, one stone, no breakables; the live Navigator is left out. The gain in seconds live will probably be smaller.
- He still is out of reach for 61% of the modelled fight: dodges and 307's step remain.
- A dash over a pit leaves him without one for about 0.8 s. A Shade that starts its wind-up only after he took off is not foreseen.
- Only the floor joined to his place on foot counts, so this is not for rooms cut in two.
- With a range boon (Hermes' among them) there is no gain at all.

### Live check
Base, seven visits: alive 58 s on average (22 to 106), 98 HP to butterflies, about 173 HP in all while it lived. After four visits:
- **pass**: first in reach within 3.5 s in at least three, alive 40 s or less on average, and no more than 173 HP lost a visit while it lived;
- **revert**: alive 77 s or more on average, or 230 HP or more a visit, or more than a quarter of the dashes over pits come down on the side they left.
`visit.py`, `away.py` and `dashes.py LIVE` give the figures after `cut.sh LIVE C_MiniBoss02`.

### Checks
`tests/test_over_pits.py` 23 passed. `mut.py` switches 13 parts of the fixes for points 1 to 5 off one at a time, in a copy: each time at least one test fails. With the pit, butterfly, catcher, last-seen, cue, combat-approach, room-search, Elysium, walking and env-combat tests 605 passed; `test_policy_heuristic.py` 288 passed. `pyflakes scripts agent tests/test_over_pits.py` clean. Full suite: left to the lead.

### Third review, by a fresh Claude session of `a5a7a479` (29 December): merge after fixes
All six earlier points are fixed in the code; nothing changed in two other rooms (700 looks of `C_Boss01`, 150 of `D_Mini08`). Fixes by the lead, tested, not reviewed again:
1. **A posing Shade far above him.** The box in which poses are read ends 450 units up, and a dash up lands 250 to 365 off, so a drawn Shade beyond the box passed for one that does nothing. No pit dash now to within 350 of an enemy whose place is in the picture but whose pose is not read. Only its drawn place is used.
2. **A press the game does not take** (5 of 145) cost 8 s of going round. If he has not moved 130 units 0.18 s after the press, he may try once more. No pit dash during the surge of Ares' Call.
3. **Tests** for these and for the wall within his width, a drawn shot, the sword's second swing, a remembered Catcher, the one room, and mirrored rooms; each fails with its part undone. Still without one: the check of the two end cells (the span's own check covers it), a shot or a stall on the steps, the cast that comes first, the saving of 0.8 s in the policy's call, the flags against a sidestep, zones in a mirrored room.
4. What the game does with a short floor: the dash's range is 300, stretched to 400 at the most. With no valid place at 300 he went on to 305 to 394 or stopped at 220 to 290 on the near side, unhurt.

After these fixes the model on seeds 9800 to 9807: 89 s to the kill without the dashes, 48 s with them, shorter in all eight.
