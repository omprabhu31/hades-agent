# 402: he should no longer stand in a bomb's ring beside a puddle
Status: DONE (built by the lead; both reviews "merge after fixes", fixed); live check open
Owner: Claude (lead)
## Goal
In the Temple of Styx he leaves the ring of an armoured Pest's bomb in time, also with rat poison round him.
## Context
live146, D_Combat06 at depth 44: six bombs hit him, 150 of the 313 HP the room cost. He knew of every ring 1.2 to 1.9 s ahead and in four of the six stood still on it (`runtime/analysis/402/bombs.py live146 D_Combat06`; `stand.py` replays the room and gives the same orders). Three causes:
1. **Poison weighed two bombs.** A heading that `check_walk` refuses weighs two bombs (50 HP), whatever it refuses it for. One puddle beside him made it refuse all eight, so one bomb (25 HP) was the cheaper choice, even when he was poisoned already. A poison spell cost 20 HP on average (29 spells, live142 to live146: 1 to 126 HP, median about 7).
2. **An open landing time made all ways the same.** A bomb he knows by its ring alone comes down at some moment between `soonest` and `latest`. Once `soonest` had passed, every way out counted as hit from its first instant, like staying. So he stayed for the up to 1.7 s that were left.
3. **His own cast closed headings.** Three casts in half a second held him; four headings of open floor were noted as blocked for 3 s (`_note_stall`).
## Change
- `agent/policy/pest_bombs.py` `strikes`: a bomb of open time counts by the share of that time in which it would hit him. One whose time he knows counts 0 or 1 as before.
- `agent/policy/heuristic.py` `_out_of_marks`: `spills`, `spilt`. If all zones he is evading are poison, a way into it weighs 0.8 bombs, 0.2 if he is poisoned; a dash counts only for where it lands; standing now and leaving later pays for the poison too; a dash must save 0.5 bombs instead of 1. If anything else is among the zones, a refused way weighs two bombs as before; the shares of `strikes` count there too. `_evaded` holds the zones that go with `_ranged_walk_check`. Theseus' marks and Wrath pass no `spills`; the extra half a strike for a tight way out is the same for whole numbers.
- `_note_stall`: no heading is noted as blocked while his own cast holds him or did at the last look (up to `_CAST_ROOTS_LONGEST`). This is for all rooms. 186 let such headings expire after 3 s; this stops them being noted.
Inputs: the drawn rings, puddles and the poison on him, all used before.
## Checks
`runtime/analysis/402/sim.py` (306's closed loop of the whole policy against two armoured Pests, with a puddle every 1 to 2.5 s about 190 by 110 units from him that lies 8 s; 12 fights a row):

| Room, start | Bomb HP a fight before | after | bombs that hit before | after | Poison spells before | after | Seconds before | after |
|---|---:|---:|---|---|---:|---:|---:|---:|
| D_Combat03, in view | 214.6 | 16.7 | 103 of 378 | 8 of 430 | 12 | 22 | 32.4 | 36.4 |
| D_Combat03, out of view | 162.5 | 35.4 | 78 of 291 | 17 of 313 | 11 | 19 | 27.7 | 30.6 |
| D_Combat03, in view, new seeds | 154.2 | 47.9 | 74 of 348 | 23 of 349 | 14 | 21 | 33.9 | 31.2 |
| D_Mini10, in view, new seeds | 320.8 | 185.4 | 154 of 298 | 89 of 412 | 13 | 30 | 27.6 | 35.9 |

At 20 HP a spell the extra poison costs 12 to 28 HP a fight. The puddles of the model come at random and more often than in most rooms, the Pests are the only enemies, and nothing strikes him for standing elsewhere: the size of the gain in a session is not known. Without puddles (`306/sim2.py`, D_Combat03, out of view, 16 fights): 10.9 HP before, 3.1 after.

Tests: 390 and 859 in the 17 test files that touch the changed code passed. The full suite is still to run.
## Review by Codex (merge after fixes) and what was done
1. High: a puddle hid a trap, wall or pit farther along the same heading. The evasion now says itself whether a heading passes its check but for the poison (`_spilt_walk`); anything else still weighs two bombs.
2. High: a dash was judged by its nominal landing alone, and not at all if the short walk was clear. It now pays if any landing in its range (0.75 to 1.3 of its length) is in poison. What he does after landing is judged at the next decision.
3. Medium: the discount could go with another check (a stone he fetches). It now holds only for the very check it was made with.
4. Medium: shares changed thresholds. A bomb whose time he knows counts whole again, with the early margin too. A dash must save, and a walk out of something else may cost, 0.51 bombs (more than a tight way out) instead of 1. The share stays one of the time within the look-ahead, on purpose: a bomb that may come later still counts as if it came now. Standing pays the early margin as walking does.
The cap on repeated casts (1.5 s) has a test. Tested by the lead, not reviewed again.

The same fights after these fixes (`sim.py 12 [f=100] marks puddles [far] ROOM two`; seeds 0 to 11, new ones 100 to 111):

| Room, start | Bomb HP a fight | bombs that hit | Poison spells |
|---|---:|---|---:|
| D_Combat03, in view | 33.3 | 16 of 387 | 21 |
| D_Combat03, out of view | 14.6 | 7 of 375 | 25 |
| D_Combat03, in view, new seeds | 31.2 | 15 of 407 | 20 |
| D_Mini10, in view, new seeds | 170.8 | 82 of 346 | 24 |

Without puddles (`sim.py 16 marks far D_Combat03 two`): 9.4 HP a fight, 6 of 277. 1,734 tests in the 27 files that touch the changed code passed.
## Review by Claude (merge after fixes) and what was done
1. Medium: without poison a dash still had to save a whole bomb, though ways out now cost shares, so he walked where a ready dash was safer. Fixed by the 0.51 above, in every call for these bombs.
2. Low: 0.8 fits the last sessions (28 spells, 21 HP each); over live118 to live146 (103 spells) it is 26 HP, and 36 HP for spells that begin at 40 to 130 HP. The 0.2 for one who is poisoned already is a judgement, not a measurement. Left as they are, with a live check.
3. Low: the wording here. Corrected.

It replayed whole visits of live127 and live141 to live146: Theseus' Wrath (318 calls) and the god marks (230) gave the same result as before; of 69 headings noted as blocked while a cast held him, every one had open floor on the map. That was the first version; the replay was not repeated after the fixes.
## Live check
`runtime/analysis/402/rings.py LIVE..` counts distinct rings, those that lay on him while drawn, and hits. Base, live142 to live146: 6 hits (150 HP, all in one visit) in 119 rings on him. After 100 rings on him: pass at 2 hits or fewer, revert at 10 or more, else go on to 200. Hits came in one cluster, so the cause of each counts for more than the number: `bombs.py LIVE ROOM` for each room with a hit by `GrenadierWeapon`. In no hit does he stand on the ring for 0.5 s with a dash ready. Poison spells begun by a step out of a ring: look at each that costs over 40 HP, begins at 80 to 130 HP, or is renewed while he is poisoned. For the third part: `stalls.jsonl` no longer than before.
