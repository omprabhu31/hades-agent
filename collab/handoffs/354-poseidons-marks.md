# 354: out of the marks of Poseidon as Theseus' god

Status: DONE, for review (not merged)
Owner: a Claude session

## Goal

In C_Boss01 the hero leaves the ground marks of Poseidon as Theseus' god (`TheseusPoseidonUpgradePassive`) before they strike, on foot where that is enough, else by a dash. They cost 118 HP in 13 hits in live133's fight.

## Context

- 342 logs the marks of all gods, 345 keeps the dash out of one clear of both bosses. Neither reached the policy, because no kind was in `VISIBLE_AGE`.
- 342's live check on live133 (measured by the lead): 136 marks requested, published and struck, centres 0.0 units off. The delay did not pass: 0.748 to 0.859 s against a fuse of 0.75.

### The delay follows Demeter's Chill on Theseus

`runtime/analysis/354/delay.py` and `stacks.py`, launches and strikes paired by order from `info.probe163`. In live133, by the number of hits that chill (sword and Call, 8 s, renewed by each hit, at most 10) at the launch:

| Stacks | Marks | Delay min / median / max (s) |
| ---: | ---: | --- |
| 0 | 16 | 0.748 / 0.756 / 0.760 |
| 2 | 40 | 0.760 / 0.772 / 0.778 |
| 3 | 16 | 0.774 / 0.781 / 0.787 |
| 7 | 2 | 0.819 / 0.820 / 0.820 |
| 8 | 6 | 0.821 / 0.833 / 0.833 |
| 10 | 56 | 0.832 / 0.848 / 0.859 |

- live114, no boon of Demeter: 56 marks, 0.733 to 0.750 s.
- live130: 32 marks at 0.744 to 0.762 s. The other 16 began while the Call and `MaximumChillBonusSlow` slowed all enemies: 0.825 to 0.898 s.
- So: up to 0.017 s before the fuse, up to 0.013 s after it unchilled, up to 0.148 s after it with her boons.

### The rings are drawn by 0.30 s

live133's clip, two salvos (one at 0.85 s, one at 0.77 s), aligned on the HUD's health number (the clip runs 4.64 to 4.71 s behind in both). Rings on clear floor are faint at 0.03 to 0.07 s and clear by 0.14 s, at the published centre. The slow salvo is no later than the other. 342b had 0.178 s at the latest, plus 0.12 s of alignment allowance: 0.30.

## Change

- `agent/env/lightning.py`: Poseidon at 0.30 s. All other gods stay closed.
- `agent/policy/god_marks.py`: `GodMarks` remembers a ring he has seen, because the bridge drops the row at the fuse. It is forgotten after the latest time it may strike: 0.02 s past the fuse, 0.15 s with a boon of Demeter on the tray. If it disappears early while its place is in the picture, it is forgotten at once.
- A strike is an interval. A dash's protection counts only if it covers all of it. A mark that may strike him counts a half, and up to one by the share of the interval in which he is in it, so a way that is clear for certain goes first and a sooner exit goes before a later one.
- With another boon that slows enemies or shots by an unmeasured amount (`SLOWING_TRAITS` but for `MaximumChillBonusSlow`) no mark is used, as before.
- `agent/policy/heuristic.py`:
  - The rule also runs beside another dodge that is a walk or a stop, which it used to skip. If he stands in another attack, or beside Asterius before a swing, he only walks, no slower out of that attack than he meant to, and keeps the dash.
  - `_walk_off_the_pair` (new): a walk out of a mark leads into no zone of the pair, not along the spear in flight and not up to either body. 345 checked only the dash.
  - The dash out of Theseus' spin prefers a landing without a mark. The dash through its launch (347) refuses a heading that leads into more marks than standing still.
  - Still skipped: a dash already chosen, Wrath, and a swing, charge, throw or spin that is due now.
- `agent/policy/bull_sweep.py` (353): of the dashes and walks that the axe misses, the one that fewest marks strike goes first. If none is free of a mark he takes the mark (7 to 10 HP), not the axe (18).
- Hard rule 5: rows only through the age and picture gates, his own boon tray and the clock. How far Theseus is chilled is not used.

## Verification

**Closed loop** (`sim.py`): the policy itself over the 30 recorded salvos of live133 (17), live130 (6) and live114 (7), old (integration 409c5ad3) against new. The marks lie as recorded round where the hero is at the first launch and strike at the recorded times. Both bosses stay on their recorded paths. Each run ends 1.75 s after the first launch.

| | live133 | live130 | live114 | all |
| --- | --- | --- | --- | --- |
| Hits by marks | 15 to 1 | 3 to 1 | 8 to 0 | 26 to 2 |
| Recorded hits | 13 | 5 | 1 | 19 |
| Hits by the spin | 3 to 2 | 2 to 0 | 0 to 0 | 5 to 2 |
| Dashes (new: out of a mark) | 9 to 16 (6) | 3 to 6 (3) | 3 to 7 (5) | 15 to 29 (14) |
| Sword swings | 11 to 8 | 5 to 6 | 15 to 9 | 31 to 23 |
| Casts | 22 to 15 | 6 to 5 | 5 to 3 | 33 to 23 |
| Steps in a drawn attack of the pair | 56 to 55 | 25 to 26 | 9 to 22 | 90 to 103 |

- With the input 0.02 s after the decision instead of 0.04: 27 to 1. With 0.08 s: 24 to 5.
- Followed for 4 s: swings 67 to 58, casts 84 to 68, dashes 27 to 43, hits by the spin 9 to 5. So part of the blows is lost for good.
- **Limits:** only the spin and the marks can hit in this model, the spin from Theseus' recorded place and not after a lunge at the hero. The old policy has 5 spin hits there and the record has none, so read that row as no evidence of a gain. In live114 it has 8 mark hits where an older policy took 1. Asterius' blows and the spear are only counted as steps in a zone. More of those in live114, where Asterius still lives, were not looked into.

**The mark near Asterius' pair** (the measure of 353's reviewer, `marks.py`, 220 random stands, one mark near him):

| The mark strikes | Struck by it, integration to 354 | Axe hits |
| --- | --- | --- |
| Between the swings, about 1.4 s, as the reviewer | 170 to 25 | 1 to 1 |
| The same with Athena's size, his numbers | 135 to 10 | 1 to 1 |
| About 1.0 s | 43 to 7 | 1 to 2 |
| About 0.75 s | 125 to 96 | 1 to 1 |
| About 0.55 s | 162 to 141 | 1 to 1 |
| About 0.3 s | 203 to 193 | 1 to 1 |

The first swing comes at 0.81 s. Before it he keeps the dash for the axe and can only walk, so most early marks still strike. Sword presses in the first row: 116 to 66.

**Nothing else changes** (`whole.py`, whole fights on the recorded looks): 0 of 7,491 decisions differ in three fights with other gods: live126 (Zeus), live128 (Artemis), live132 (Aphrodite and Demeter). In live133 59 of 3,494 differ.

**Time a decision** (processor time, a game was running): whole fight of live133, median 0.20 ms for both, p99 1.51 to 3.51 ms, slowest 3.92 to 5.77 ms. In the closed loop, which is mostly decisions with marks, p99 1.32 to 6.52 ms and slowest 1.98 to 8.76 ms. Most of it is the look at the room map for walls and pits.

**Tests:** 8 new cases in `tests/test_theseus_marks.py`, 1 in `tests/test_theseus_spin.py`. All 9 fail on integration, some of them because the new parts are missing there. One older case was adapted to the new class. The 21 test files that name the room or Theseus: 1,416 passed. Lightning, bombs, rocks and view: 169 passed. `pyflakes` is clean on the changed files. The full suite was not run.

## Live check

Only fights with Poseidon count (live114, live130, live133 so far). `runtime/analysis/342/live_pair.py` and `runtime/analysis/354/delay.py` list the strikes.

- **Salvos that hit, of 20** (about two fights): recorded base 16 of 23. Pass at 8 or fewer, revert at 12 or more, between them go on. At the base rate 20 salvos pass by chance in 0.6%.
- **Delay:** every strike 0.73 to 0.90 s after its launch. One later than 0.90 s: widen `LATE_CHILLED` before going on.
- **345's bar:** no hit by the spear, the spin or Asterius within 0.5 s of a dash or walk out of a mark that began clear of that attack. One such hit, with the attack drawn before the move: close Poseidon again.
- **Guard:** hits by the axe and by the spin a fight not above the base of 353 and 347.
- To revert: take Poseidon out of `VISIBLE_AGE`. The rest then has nothing to act on.

## Open

- The later strike with a rarer `MaximumChillBonusSlow` than live130's was not measured. It slows more, so it may pass 0.15 s.
- How far he is chilled could be told from the time between the rings of a salvo (0.094 s unchilled, 0.110 at ten stacks). Not used. It would shorten the interval.
- During a Wrath the marks of the passive are still ignored.
- A ring whose centre lies outside the picture's box is not known to him, also when it reaches into it.
- The dash is spent on a mark in 14 of 30 salvos in the model. What that costs against the spear or Asterius is not modelled.
- `_out_of_marks` tries the walk's own heading first now. That does not change what Wrath and the bombs choose, only the order of the search.
- No other agent has reviewed this yet.
