# 378: The spear Shades' thrusts
Status: DONE, not reviewed; live check open
Owner: Claude (subagent)
## Goal
Fewer hits by the thrusts of Elysium's spear Shades (ordinary and elite), without a slower fight.
## Context
- `runtime/analysis/readout-136/report.md`, costliest uncovered number 2: 167 HP in live136 (15 hits), 949 HP since live128. The pose was seen in the second before 14 of 15 hits; a dash had already been sent 0.26 to 0.93 s before 13 of 15; 5 hits were the third thrust.
- 221 (`221-longspears.md`) built a dash through their thrust and leap. Read first what of it is in play and why these hits still come.
- 372 (the sword Shades' overhead wave) is the nearest example of a rule built and checked in this way.
## Wanted
1. The base: launches and hits for each weapon of theirs in live128 to live138, split by first, second and third thrust, ordinary and elite, distance, and whether a dash was ready.
2. The cause, look by look, for ten hits.
3. The smallest rule that helps, or the finding that none does.
4. Evidence: the old and new policy on recorded looks, a fair what-if on sessions the rule was not found on, damage dealt unchanged.
5. A live check with base, pass and revert marks that can be decided in a few sessions.
## Scope
`agent/policy/`, tests, this handoff, `runtime/analysis/378/`.
## Report
Owner: Claude (subagent). Scripts, cuts and results: `runtime/analysis/378/`.
### 1. The base (live128 to live138; `extract.py`, `base.py`, `cls.py`)
live137 is not in it: not cut. **The readout's 15 hits and 167 HP in live136 are 12 thrusts (140 HP) and 3 leaps (27 HP).** Hits of launches:

| | Ordinary, single thrust | Elite, first | Elite, second | Elite, third | (Leap) |
|---|---|---|---|---|---|
| All | 18 of 254, 247 HP | 8 of 184, 94 HP | 13 of 163, 160 HP | 18 of 155, 223 HP | 35 of 222, 294 HP |
| live136 | 4 of 15 | 1 of 27 | 2 of 26 | 5 of 24 | 3 of 27 |
| He 0 to 149 away at the launch | 3 of 21 | 3 of 28 | 2 of 13 | 1 of 9 | 13 of 53 |
| 150 to 299 | 8 of 103 | 5 of 72 | 5 of 54 | 7 of 44 | 19 of 74 |
| 300 to 449 | 3 of 83 | 0 of 64 | 6 of 52 | 7 of 39 | 3 of 71 |
| 450 to 599 | 4 of 40 | 0 of 16 | 0 of 28 | 3 of 41 | 0 of 20 |

Together 57 of 756 thrusts (7.5%), 724 HP. 221 had 31 of 234 before its rule and asked for 0.07. By his dash, for launches with him in the lane at that moment (hits of launches, in the order of the columns): a dash protected him 0 of 17, 0 of 26, 1 of 34, 0 of 17; a dash sent 0.29 to 0.85 s before the hit, so not back yet, 9 of 23, 3 of 9, 4 of 9, 5 of 20; none in that time 6 of 7, 3 of 7, 4 of 12, 10 of 27.
### 2. The cause (`why.py`, `look.py`, `show.py`: the 12 hits of live136 and 11 more look by look)
221's rule is in play. Four things in it were wrong:
- **A struck elite's chain was forgotten.** The rule waits 0.75 s after a hit for the next thrust. If the Shade was struck, it comes later, was taken for a first one and expected 0.3 s after it had hit. Third thrusts taken for a first: 10 hits in 23 (124 HP); known as thirds: 6 in 111. In the logs a first is always followed by the second and that by the third (160 of 160, 146 of 146; pose up to 2.5 s after the launch before; `follow.py`).
- **A held pose has a clock he can see.** 221 took its end for chance. The Shade turns to him once and goes off a whole pose after that: first thrust 0.48 to 0.56 s after the look that shows the turn (5th to 95th percentile of 144; the longest 0.90); second 0.28 to 0.34; third 0.15 to 0.27. 175 of 190 held poses turned (`held.py`). A pose held for long counted as "hits in 0.1 s" at every look and drew dashes.
- **The first thrust does not follow him.** Its facing is final from the pose's start, or from that turn (0 of 1,872 looks from 0.08 s on off by over 2 degrees in poses not held; `turn.py`, six sessions). The rule took a circle of 600 for its reach, so he dashed when he stood beside the lane and did not walk out of it when no dash was left. All thrusts together, without a dash in play: 46 hits of 90 with him within 100 of the line, 1 of 158 from 100 to 199, 0 of 124 farther off (`box.py`).
- **He walked back in.** Once beside the lane the ordinary approach took him into it again just before the launch.
### 3. The change (`agent/policy/heuristic.py`, only rooms `C_`)
- `_spear_next`: after an elite's first or second thrust that he saw go off, the next pose is the next thrust, for 3 s. Dropped by a leap, or once the Shade is out of view.
- A new facing (over 2 degrees) while the pose is drawn starts the thrust's clock again.
- The first thrust has the lane of the others (95 either side). With no dash he walks out by the near side; he does not dash if his step takes him out in time.
- Beside the lane he takes no ordinary step back into it in the last 0.3 s (with a dash ready 0.07 s plus a decision). Dodges, emergencies and the walk across an arrow's line go on.
- Hard rule 5: only the drawn pose, facing and place, and thrusts he saw. Nothing is remembered of the chain of a Shade that left the picture.
### 4. Evidence
- **What-if** (`sim.py`, `sum.py`): from the pose on, his place is played on from the policy's own actions; later thrusts aim at his played place when they set their facing, as they do in the game (`aim.py`: median error 1.7 to 2.4 degrees); all else as recorded. No walls, no hits by other attacks. The old policy is hit more in it than in the game (131 against 57), so read old against new, not HP.

| | Single | First | Second | Third | Together | Swings | Casts | Dashes | Looks inside another drawn danger |
|---|---|---|---|---|---|---|---|---|---|
| live128 to live138, old | 40 of 254 | 36 of 184 | 15 of 163 | 40 of 155 | 131 of 756 | 306 | 102 | 461 | 115 |
| new | 25 | 16 | 14 | 24 | 79 | 342 | 130 | 374 | 91 |
| live124 to live127 (not looked at before), old | 10 of 72 | 7 of 60 | 8 of 50 | 8 of 47 | 33 of 229 | 215 | 34 | 129 | 9 |
| new | 7 | 5 | 3 | 5 | 20 | 236 | 48 | 107 | 17 |

  So 40% fewer hits on both, with about a tenth more swings and fewer dashes. The second thrust hardly gains on the first set.
- **Each part counts** (seven sessions, before the guard against walking back; old 122, all parts 86): without the chain 100, without the turn 99, without the lane 95.
- **If the model is off** (lane 15 wider either side, a dash protecting from 0.05 to 0.29 s instead of 0.02 to 0.24; seven sessions, before the last fix): 131 to 92 of 741.
- **Outside that model**, on the recorded looks (`state.py`, `cmp.py`; live128, live133, live135, live136): in the last 0.25 s before a launch the wrong thrust was expected in 84 of 960 looks, now in 11 of 962; the hit was expected over 0.1 s off in 133, now in 54. 1,100 of 15,045 decisions differ, 1,046 of them with a spear's attack held; dashes 571 to 517, swings 1,102 to 1,134. Median decision 0.3 ms as before. (Run before the last fix, the exception for an arrow's line.)
- **Tests**: 13 new in `tests/test_longspears.py` (41 passed); 7 of them fail on the old code, the others are guards. Another 19 files on Elysium's enemies, calls and walks passed, each run by itself (all after the last fix). Pyflakes clean on both changed files. **The full suite was not run.**
### 5. Live check
`extract.py LIVE`, `base.py LIVE`: thrusts by weapon, launches and hits. Base 57 of 756.
- After 150 launches (about two sessions): pass at 5 hits or fewer, revert at 13 or more; between them on to 300, then pass at 14 or fewer, revert at 24 or more, else the lead decides.
- If nothing had changed, a pass would come by chance with 0.03 at either count, and a revert with 0.34 and 0.41. If the hits fall as in the model (to 4.5%), a pass comes with 0.32 and 0.61, a wrong revert with 0.02 and 0.01.
- Watch third thrusts by themselves: base 18 of 155.
- Guard: revert if visits with spear Shades get longer by a quarter (base: median 36 s from first to last sight, 50 visits, `fight.py`) without fewer HP lost.
### 6. Open
- A dash spent on something else just before the pose stays the commonest cause that is left; he then only walks.
- Two or more spears at once share one dash and one way out (the near side of the last one looked at).
- Skipped decisions (0.33 s between two looks in two hits of live128) can miss the dash's moment.
- The leap costs as much as any of the four thrusts (35 of 222, 294 HP) and is untouched; 221's mark for it was 0.10.
- In the model he stands in other drawn dangers more often on live124 to live127 (17 looks against 9), less on the others (91 against 115).
- What the change does to the length of fights is not measured.
