# 379: The spear Shades' leap
Status: DONE, not reviewed; live check open. Stands on 378 (`5704a2ea`)
Owner: Claude (subagent)
## Goal
Fewer hits by the leap of Elysium's spear Shades (`ShadeSpearTouchdown`): 35 of 222, 294 HP in live128 to live138. Thrusts, swings, casts and dashes no worse.
## Report
Scripts and results: `runtime/analysis/379/`; the cuts of live128 to live138 are those of 378.
### 1. The base (`base.py`, `basetab.py`)
**In rooms `C_`, where the rule works: 28 of 213, 230 HP.** The other 7 of 9 (64 HP) are the super elites' in Hades' room, which 286 left out on purpose. A pose in the rows before 211 of the 213, each time with the Shade in the picture as it began; "unseen" is no cause. Hits of launches in `C_`:

| | Ordinary | Elite |
|---|---|---|
| All | 18 of 100, 148 HP | 10 of 113, 82 HP |
| He 0 to 149 away as the pose began | 2 of 10 | 3 of 14 |
| 150 to 299 | 5 of 18 | 2 of 22 |
| 300 and more | 11 of 72 | 5 of 75 |
| Pose of the usual length (0.77 to 0.86 s to the blast) | 9 of 72 | 9 of 98 |
| Pose held for longer | 9 of 28 | 1 of 13 |
| In the blast, a dash protects him | 1 of 28 | 1 of 33 |
| In the blast, a dash sent 0.29 to 0.85 s before | 10 of 12 | 7 of 8 |
| In the blast, none sent in that time | 7 of 8 | 2 of 5 |

### 2. The cause (`look.py`: 14 of the hits in `C_` look by look; `facts.py`, `fly.py`)
221 lets him fight on, dash 0.07 to 0.24 s before the blast, and walk across the line from 0.5 s before it if no dash is there. A dash in time works. What fails:
- **A held pose freezes him.** Once a pose lasted over 0.57 s, 221 expected the blast 0.36 s ahead at every look, which forbids swings, and kept the facing of the pose's first look. In several hits he stood in the blast for a second with his dash ready. In 36 of 74 held poses (all 14 sessions) he pressed no button at all (`press.py`).
- **Held leaps turn as held thrusts do** (378): 36 of 41 turned, and came down 0.73 to 0.93 s after the look that shows it, off the first facing by up to 272. The end of the pose always shows: the hit follows 0.305 s later.
- **The leap comes down nearer than 221 had it.** From the launch records the blast's centre is 306 to 415 along the facing (quarter to 95th percentile, median 388), not 365 to 521. Hits end at 1.0 to 1.1 times the half axes of 350 and 210.
- **Without a dash he set off too late**: up to 375 to walk, and 0.5 s are about 240.
- **He walked back in** just before the blast, as with the thrusts.
### 3. The change (`agent/policy/heuristic.py`; 22 lines added or removed, comments apart)
- While a leap's pose is held the whole flight is still to come; when it ends, the hit is 0.305 s after its end. The drawn facing and place are kept up to date.
- The blast's place and size as measured.
- Without a dash he walks across the line from the pose on.
- 378's guard against walking back into a lane counts for the blast too.
- Hard rule 5: the drawn pose, facing and place only.
- Tried and left out, as the model showed no gain: the way soonest out of the ellipse instead of across the line, waiting for a dash that will be back in time, walking out when several leaps are due, timing a held leap from its turn.
### 4. Evidence
**What-if** (`sim.py`, `sum.py`, `pair.py`): as in 378, his place played on from the start of the pose; leaps and thrusts that set their facing later aim at his played place. "Old" is 378. No walls, no hits by other attacks. Model of old against game: 39 to 28, so old against new, not HP.

| | Ordinary | Elite | Together | Of held ones | Thrusts that hit meanwhile | Swings | Casts | Dashes |
|---|---|---|---|---|---|---|---|---|
| live128 to live138, old | 22 of 100 | 17 of 111 | 39 of 211 | 13 of 41 | 8 | 122 | 63 | 192 |
| new | 15 | 14 | 29 | 9 | 7 | 168 | 67 | 184 |
| **First use, live119 to live123**, old | 22 of 80 | 1 of 16 | 23 of 96 | 4 of 24 | 8 | 59 | 37 | 84 |
| new | 19 | 1 | 20 | 3 | 4 | 81 | 37 | 74 |

- **Paired**: 13 leaps hit only under the old and 3 only under the new (sign test, p 0.02). On first use 8 and 5 (p 0.58): **the fresh sessions alone do not show fewer hits.** Together 21 and 8 (p 0.02), but that includes the set the rule was found on. live122 had no spear Shades. Nothing was changed after the first use.
- **What holds on both sets is the time won**: 38% and 37% more swings while leaps are due. Held poses in which he presses nothing: 39 of 59 to 8 of 59 (`simpress.py`).
- **Other leaps** that hit while one was played: 13 to 16 and 8 to 6. They are partly the same leaps as in the table.
- **Each part** (live128 to live138, 29 hits with all): without the clock from the pose's end 48, the guard 38, the early walk 34, the new facing 32, the measured place 32. The last two are within the model's noise; they are kept because they are measured facts.
- **If the model is off** (blast 7% wider, a dash protecting from 0.02 to 0.24 s): 59 to 49.
- **On the recorded looks** (`clock.py`; live128, live130, live133, live135, live136): 340 of 19,136 decisions differ, 317 with a leap held; swings 1,421 to 1,534, casts 1,022 to 1,034, dashes 637 to 636. The hit is expected over 0.1 s off in 75 of 621 looks of the last half second, before in 16 of 620: the price of not guessing while the pose is still held.
- **Tests**: `tests/test_longspears.py` 49 passed; 5 are new, and three of 221's were changed because they held its wrong clock, place and late start. 8 of the 49 fail on 378's code, and each of the five parts undone fails at least one. The 19 other files on Elysium's enemies, calls and walks passed one by one. Pyflakes clean on both files. **The full suite was not run.**
### 5. Live check
Only rooms `C_`. Hits: `extract.py`, `base.py LIVE`. Held poses: `state.py LIVE old`, `press.py old LIVE` (it reads the buttons really sent). Bases over live119 to live138: 43 hits of 309 leaps; nothing pressed in 36 of 74 held poses seen in 3 looks or more.
**One decision, after 100 leaps and 20 held poses** (about five sessions):
- **Pass**: nothing pressed in 5 of 20 or fewer, and 19 hits of 100 or fewer.
- **Revert**: nothing pressed in 8 or more, or 20 hits or more.
- **Between** (6 or 7 with 19 hits or fewer): the lead decides.

| Chances of the whole plan (exact binomial, the two taken as independent) | Pass | Revert | Undecided |
|---|---|---|---|
| Nothing changed | 0.026 | 0.850 | 0.124 |
| Both as in the model (poses 0.10, hits times 0.79) | 0.983 | 0.006 | 0.011 |
| Poses as in the model, hits as before | 0.931 | 0.059 | 0.010 |
| Poses as in the model, hits up by 0.3 | 0.644 | 0.349 | 0.007 |

- **A pass shows that he fights during held leaps and that hits have not grown badly. It does not show fewer hits**: with 200 leaps a mark for that would pass a real gain of a fifth in 0.22 to 0.38 of cases, so I set none.
- Read thrusts by 378's plan. 378 and 379 in one session cannot be told apart by the length of fights.
### 6. Open
- 17 of the 29 hits left in the model come with a dash sent 0.3 to 0.85 s before, mostly for something else; he then does not get out in time.
- Emergencies go before this rule and keep both his dash and his way: at least 3 of the 20 hits left on first use had the dash ready and an emergency on.
- Several Shades leaping within half a second share one dash.
- In four hits of live128 and live138 there was no look for over 0.2 s before the blast.
- Demeter's Chill on the leap was not looked at. The super elites' leap in Hades' room is untouched.
