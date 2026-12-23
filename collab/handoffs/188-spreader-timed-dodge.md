# 188: Dodge the Spreader's pellets by when they arrive
Status: MERGED, live check open
Owner: Claude (lead)
Branch: `fix/188-spreader-lanes`

## Goal
He is hit less by the Spreader's fans (`SpreadShotWeapon`, Asphodel). The task began as "the lane model misses pellets".

## Context
- Rows of drawn pellets and their lanes: 163 (gates), 168. The freeze of live102: 186, merged.
- Rows are rounded to 25 units and 10 degrees and say nothing of the shooter. Nothing about that changes here.

## Scope
`agent/policy/pellet_timing.py` (new), `agent/policy/heuristic.py`, `tests/test_pellet_timing.py` (new), this file.

## Acceptance criteria
Fewer simulated hits on sessions the change was not designed on; no change outside Asphodel; full suite and pyflakes clean; two reviews; a live check.

## Report

### The lanes are not what fails
live097 to live102: 90 Spreader hits, 35 of them in live102's freeze. Of the other 55, on main's code over the recorded states:

| In the last half second he | Hits |
| --- | ---: |
| was in a lane and mostly held still | 37 |
| was in a lane and mostly moved | 10 |
| was in no lane | 8 |

A lane covers all a pellet crosses in half a second, whenever that is. A walk may not enter a lane he is clear of, and must improve the worst lane he is in. With two or three fans in the air every heading fails one of the two, so he stood still until he was hit. The lane's speed (570 for a pellet that flies at 450) and rounding play no visible part.

### The change
In Asphodel (`B_` rooms), when he stands in a pellet lane and in no other hazard, each pellet is a moving point with its rounding as an error. For each open heading and five walking times, and for a stop, `expected_hits` sums the chance of contact over 0.9 s, with less weight on what comes after 0.4 s, since he decides again. He takes the walk with the fewest if it saves 0.15 hits over a stop. If a stop is as good, he stops. If a hit is likely whatever he does, the lane rule decides as before.

- **Input:** the drawn rows, and the fans from a Spreader's drawn charge as before (until its pellets have rows). Only Spreaders fire this sprite in Asphodel (636 logged launches, no Witch bolt there), hence 450 units/s.
- Terrain, lava, traps and every other hazard keep their checks. The dash rules are unchanged.
- Tried and dropped, no gain: a timed dash (58 hits with, 61 without), shorter steps towards walls (58, 58).

### Closed loop
Windows of 4 s from the recorded state, 2 s warm-up; the real policy moves the hero, the recorded Spreaders fire at the recorded times, turned towards him; walls end pellets, and so do the other things that ended them in the log. Other damage is not simulated. Main (`79462fb`) against the branch; 95% over room visits.

| | Visits | Main | Branch | Change | Better, worse |
| --- | ---: | ---: | ---: | ---: | ---: |
| live097 to live102 (designed on) | 10 | 143 | 88 | -55 [-89, -24] | 8, 2 |
| live084 to live095 (held out) | 14 | 226 | 136 | -90 [-158, -36] | 11, 1 |

- With a 0.05 s delay before each action, live097 to live102: 142 to 64, -78 [-132, -30].
- **Held out** means not used to design the change. Every variant was run there, none was chosen by it.
- **Corrected after the second review:** the held-out table first counted the miniboss room `B_MiniBoss02`, whose shots share the projectile name and were rebuilt as Spreader fans (524 of main's 750 hits, none recorded). It is left out now.
- live084 to live095 have no volley or pellet-death records, so launches are rebuilt as in `scripts/shot_rows_replay.py` and pellets end at walls only.
- An earlier variant had the same totals on a second seed, so visits, not seeds, are the evidence.
- Swings 396 to 376 and 413 to 382 (-5% and -8%): rooms may take a little longer.
- Dashes 110 to 85 and 191 to 176.
- Decisions in lava 43 to 23 and 56 to 41; in another hazard 172 to 167 and 76 to 76.
- He is stopped by a wall more often: 57 to 113 and 263 to 413 simulation ticks.

**How far to trust it.** With the hero on his recorded path, live097 to live102, the simulator finds 81 of the 88 recorded hits but 123 in all (1.4 times too many); on the held-out rooms 257 for 152 (1.7 times, reviewer). So only the comparison counts. The second reviewer changed its assumptions (speed, hit size, aim error, delay, windows, all at once): the saving stayed clear of zero in all 22 runs but ranged from 11% to 56%, worst with a 6 degree aim error, on the code before both reviews' fixes. **About a fifth to a half, in simulation.** No live saving is claimed.

### Replay of live097, live100, live101 and live102
Main with 187 (`04ba927`) against the branch: 762 of 33,558 Asphodel decisions change, none of the 86,896 elsewhere. 279 walks turn, 227 holds become walks, 195 walks become holds, 38 dashes become walks or holds, 6 walks become dashes. Swings 2,929 and 2,928. A decision with pellets about takes 1.0 ms (median; main 0.9), 99% under 11 ms.

### Tests
`tests/test_pellet_timing.py`: 38 pass. Full suite: 3,362 passed, 10 skipped, 1 xfailed; pyflakes clean. Of 17 mutants, among them the survivors of the review that matter, only the latency constant survives.

### Review
Antigravity (on 29a5d94): approve with changes. Rule 5 clean; the closed-loop and replay numbers confirmed from the saved data. Fixed:
1. A stop was not kept: the old rules after it could still dash, or cross magma, out of a safe place.
2. A fan over 0.35 s old was forgotten as soon as any other row existed, also beyond the picture's edge where it can have no row. Now only inside the picture.
3. The outer pellets of a fan counted twice, because its muzzle was not the one `ShotView` uses.
4. The tie-break could pick a walk that saves too little over one that saves enough.
5. On a trap the lane rule decides.
6. 17 of its 34 mutants survived; tests added. The report now gives dashes and wall contacts.

Claude (on 29a5d94): approve with changes; the evidence is enough for a live trial. The diagnosis is confirmed (37, 10 and 8; in 32 of the 37 he also stood still in the live inputs). Changed since:
1. The held-out figures (above).
2. The live limits (below); its resampling showed that the first ones would pass an unchanged policy one time in four.
3. A fan that never had a row (Frenzy, or refused by a gate) was forgotten after 0.35 s while its lanes no longer counted. He now follows such a fan to the end of its range.
4. A stop that was not kept: as in the first review.

The fixes cost some of the gain on the design sessions (72 hits at 29a5d94, 88 now) and little on the held-out rooms (132, 136). They were checked by the tests, the closed loop and the replay, not reviewed again.

### Live check
Spreader hits a volley. Base, live097 to live102: 90 of 623 (0.14), or 55 of 585 (0.09) without the freeze (35 hits, 38 volleys).
- **Judge at 600 volleys or more over at least 10 room visits,** with an interval over visits: pass at 0.06 or less, "not settled" up to 0.12.
- Safety stop: revert above 0.12 at 300 volleys or more, or if rooms with Spreaders take over 1.30 times as long as those without (corrected in 192; it was a median room over 15% longer than 60 s, which live104 broke in rooms without Spreaders too).
- Also report hits taken while he holds still in a lane, which is what this targets: base 37 of 585 (0.063).
- Hits come in clusters (19 from one elite in live101). By the reviewer's resampling even a halved rate passes only about three times in four at 600.

Scripts and data: `runtime/analysis/188` (git-ignored).
