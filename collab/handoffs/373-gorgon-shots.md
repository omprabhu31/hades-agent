# 373: rows for the Gorgons' petrifying shots, and a dodge for them
Status: REVIEWED twice (Claude, Codex), fixes in; live check PASSED: 46 hits in 96 launches (48%, base 69%)
Owner: Claude (implementation subagent)
## Goal
Ordinary Gorgons (`FreezeShotUnit` and its elite) turn him to stone less often, without fewer swings or casts.
## Facts
- `FreezeShotWeapon`: 227 HP in live128 to live136, 2 HP a hit. The stone lasts a median 0.56 s (58 times in live123 to live136), and others hit him meanwhile. He had no sign of the shots.
- 410 units/s, turns 130 degrees/s, 2.2 s, muzzle 70 out (`EnemyProjectiles.sjson`, `EnemyWeapons.sjson`). A sprite of its own, a dark gem with a magenta glow. The turning circle is about 181 units, and he walks faster than it flies.
## The check (gate 5: 50 deaths, 20 not on him, median at most 40, 90th percentile at most 80)
`score2.py`, `table.py`, `after.py` in `runtime/analysis/373/`. The model is the one already in `scripts/shot_probe_report.py`; nothing in the flight was fitted. Error in units:

| Sessions | Boon of Demeter | Deaths | Not on him | Median | 90th pct | Up to 2.0 s: deaths, not on him, 90th pct |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| live128 to live136 | no | 102 | 30 | 4 | **251** | 81, **10**, 8 |
| live128 to live136 | yes | 53 | **11** | 4 | 18 | 44, **7**, 15 |
| live109 to live136 | no | 298 | 87 | 5 | 26 | 237, 33, 8 |
| live109 to live136 | yes | 85 | 26 | 5 | 11 | 70, **16**, 8 |

- **live128 to live136 alone do not pass**: the bold figures miss a limit. So live109 to live127 were added, as 200 did for the elite Dracons. All sessions together pass, with and without a boon. With both a boon of hers and the 2 s limit only 16 deaths are not on him, so that pass rests on flights of all ages.
- **The far misses**: nine shots of one burst in live128 ended 600 to 1,041 units off. He used his Call and they flew through him. Of the 37 shots (no boon) whose path had come within 60 units of him earlier, the 90th percentile was 874; of the other 261 it was 9. So a shot whose path comes within 45 units of him is now dropped for good (`touch`). Hits are logged at 21 to 46 units (5th to 95th percentile). This rule was found on the sessions of the check, and it only takes rows away. No row from 2.0 s on, the darts' limit.
- **With both rules**, shots that still had a row when they ended: 186 without a boon (median 5, 90th percentile 7, worst 64) and 57 with (5, 8, 47). No row after a recorded death. Most of these ended on him: 14 and 14 did not.
- **Clips** (`clip.py`; the middle of each flight, up to 24 shots a visit, counted by eye by the author): the gem is within about 15 pixels of the point in 23 of 24 (live118, room 18), about 21 of 24 (live132, room 105) and about 16 of 24 (live136, room 19, with a boon; most others are behind flashes). At the same place 2 s later almost none. The clock match is clear in live118 (0.81 against 0.27), weaker in live136 (0.66, 0.44) and weak in live132 (0.59, 0.51). live128's was too weak (0.49, 0.40) and was not looked at.
- One shot was logged with a slowing boon, 122 units off; those still hide all rows.
- **Held-out check (the lead's, `heldout_run.py`, `heldout_verdict.py`)**: the table above is no clean pass, because the sessions first named failed, others were added after that, and `touch` was found on the same data. So the model, `touch` and the 2 s limit were frozen at `a33ddc5d`, and the same limits applied to live096 to live108, which had not been used for this weapon's rules:

| live096 to live108, no boon of Demeter | Deaths | Not on him | Median | 90th pct | Largest |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 165 | 62 | 5 | 18 | 677 |
| with `touch` and the 2 s limit | 140 | 38 | 5 | 8 | 68 |

  Both pass, with no row after a death. **None of these shots came with a boon of Demeter**, and within 2 s the later sessions have 16 of the 20 needed that were not on him. So with such a boon the shots stay hidden until more are logged.
## Change
- `agent/env/shot_view.py`: `GORGONS`, kind `petrify`, in the allow-list, not in `CHECKED_WITH_CHILL`; `touch`. No gate changed. The Megagorgon's volleys stay out.
- `agent/policy/heuristic.py`: `_see_hydra_darts` takes the kind with its own speed and turn. The darts' dash across and sidestep (196, 200) with all their guards apply, but only where he would otherwise step or stand: a swing or cast already chosen goes first. `check_dodge` moved up unchanged, so that both places can use it.
- `tests/test_gorgon_rows.py`, `tests/test_shot_view.py`.
## Verification
**Replay** (`replay.py`, `cmp.py`): 10,583 recorded looks of the visits with these shots in live111 to live136, 929 with a row. 296 decisions change: 199 to another step or stand, 91 to a dash, 3 from a dash, 3 others. Swings 940 and 940, casts 328 and 327, specials 272 and 272, dashes 276 and 364. 67 of the changes come at looks with no row, after an earlier dodge changed his state. Without such a row the new code is not reached.

**What-if** (`sim.py`, `total.py c`; 15 sessions). His place is played on from the policy's own actions from 0.5 s before each burst. The shots leave when and where they did.

| | Hits | Stone, s | Swings | Casts | Dashes | In lava, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| recorded | 285 | | | | | |
| old | 268 | 86.2 | 171 | 141 | 94 | 10.5 |
| new | 169 | 50.3 | 182 | 151 | 196 | 11.2 |
| new, dash alone | 200 | 61.3 | 194 | 152 | 193 | |

450 launches; some count in two windows. Fewer hits in 13 of 15 sessions, the same in live113 (4), one more in live135 (1 to 2). Lava rises in live109 (0 to 1.1 s) and falls in live118 (2.4 to 2.1 s). A dodge that also replaced swings and casts took hits from 242 to 125 over 13 sessions (without live109 and live111), but casts fell from 125 to 108, so it was dropped.

**What it leaves out:** the other enemies stay on their recorded paths, never react and never hit him. Health, cast stones and enemy health are as recorded. A shot leaves with its recorded facing. The stone is always 0.56 s. No lava damage. Twice as many dashes leave the dash spent more often when something else attacks: the model cannot price that.

**Tests**: 258 passed (rows and darts), 555 (Hydra, Megagorgon, waves, probe), 315 (other Asphodel and combat files); pyflakes clean. `tests/test_gorgon_rows.py` does not load on the old code (no `GORGONS`). The full suite was not run: a game was running.
## Review (Claude session) and the lead's fixes
- A Dracon's dart in the picture let a Gorgon's shot replace swings and casts: fixed, tested.
- The dash is kept while a touchdown or a wave is on its way (he still steps aside); the step aside now heeds a recent lava contact. Tests added for these, for the way to a cure pool and for the check of both ways out; each of five mutations fails one.
- **What-if on the final code** (label `f`, no rows under a boon of Demeter): **268 to 187 hits**, stone 86.2 to 55.2 s, swings 171 to 177, casts 141 to 148, dashes 94 to 182, lava 10.5 to 11.1 s. This replaces the table's 169. Read it as an upper estimate: the model lets him walk or dash at once after his own swing or cast, which in play holds him.
- "A swing or cast goes first" has a rare exception: an opening cast or a spawner's defence that is decided only later can give way to the dodge (one cast of 328 in the replay).
- The replay above was not repeated on the final code.
## Review (Codex) and the lead's fixes
- **Drawn check** (part C of 163, missing until then): `runtime/analysis/373/entry.py` runs the production `ShotView` over the recorded looks and cuts the clip round the estimate 0.1 s and 0.3 s after each shot from outside the inset came into it. Four clips with a clear clock (0.80 to 0.81 against 0.27 to 0.46) hold 54 such shots with a row; the lead judged 23 by eye (the first ten of live118, room 18, and all 13 of live114, room 66): drawn within 100 units in **22 of 23 at 0.1 s** (the other is behind a spout of lava and in its place at 0.3 s) and in **22 of 22 at 0.3 s** (one had ended). Two seconds later the shot is gone from those places. 163 asks for 9 of 10: passed.
- A Gorgon's row could take the place of a Hydra's dart that is followed from her pose: fixed, tested. Rows are matched to rows of the same kind only.
- The base of the live check held launches under a boon of Demeter: corrected below.
- The control of the what-if had no dodge from Dracons' darts either; its figures above are therefore no fair difference. `simg.py` repeats it with both arms alike but for the Gorgons' rows: **265 to 187 hits** of 450 launches, stone 84.8 to 55.2 s, swings 172 to 177, casts 143 to 148, dashes 100 to 182, lava 10.4 to 11.0 s.

## Live check
Count only visits without a boon of Demeter, base and trial alike (`score2.py`, `visits.py`), and give the count of each visit.
Base rate: 212 hits of 307 launches (69%) in live109 to live136; 73 of 104 (70%) in live128 to live136. After 40 launches: pass at 20 hits or fewer, revert at 28 or more; 21 to 27 decides nothing, go on to 80. Revert also if he enters lava more often a minute in these rooms, or if fights there get longer by a quarter. Base of these two, by `visits.py` on the same sessions (visits with such a launch, no boon of Demeter): 15 visits, 1520 s of combat (median 81 s), 26 hits by lava, 1.03 a minute.
## Open
- 48 of the 270 recorded hits had a row for less than 0.3 s before, or none.
- A dodge from a Dracon's dart does not look at where a Gorgon's shot is.
