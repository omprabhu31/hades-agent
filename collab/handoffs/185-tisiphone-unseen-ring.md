# 185: Tisiphone's rings that the policy never registers
Status: IN REVIEW
Owner: Claude (lead)

## Goal
The agent keeps out of Tisiphone's ring core (`HarpySlowBeam360`) also when her charge was read only in part, or not at all, because she was outside the on-screen gate.

## Context (lead's analysis of live096 to live102, 2026-12-23)
- 104 rings in 14 fights (replayed through the current policy; ring times and HP from the ledger, offline only):

| Ring | Rings | HP lost | HP a ring |
| --- | ---: | ---: | ---: |
| registered (`_tisiphone_ring` set) | 88 | 177 | 2.0 |
| charge read, last age outside 0.35 to 0.52 s | 8 | 200 | 25.0 |
| charge never read | 8 | 146 | 18.2 |

- So the ring rule works; 16 missed rings cost 346 of 523 HP, about 25 HP a fight. In live102: 2 rings, 44 of 89 HP.
- Cause: the cue view (162, 166) hides her `Fury3BeamCharge` pose once she is more than about 450 units above or below the hero. The agent's own dodge often carries him past that during the charge. The pose then looks finished at age 0.10 to 0.31 s, which `_tisiphone_threats` takes for a short whip charge. One miss was a last age of 0.55 s, above the upper limit.
- With no ring registered he waits out the whip hold (0.8 s), then walks in from about 540 units to 40 to 130 while rings two and three are still to come, and swings there.
- She does not turn or move while charging and firing. Ticks come at 0, 0.9 and 1.8 s; the charge lasts 0.5 s (whip: 0.65 s).
- `firedAgo` restarts at every tick and is readable once she is inside the view again.

## Proposed change (check it, do not assume it)
1. Tell "the pose ended" from "she left the view". After the latter, keep timing the charge from its drawn start: the user allows timing attacks from the moment they became visible (AGENTS.md, 2026-12-22). Until the whip is ruled out, guard both.
2. A last age of 0.52 to about 0.60 s with the pose gone before 0.62 s from its start is a ring as well as a possible whip.
3. Charge never read: when she is in view, stands still, shows no wind-up and `firedAgo` restarts, hold outside the core until about 1 s passes without a restart.

## Scope
`agent/policy/heuristic.py` (Tisiphone's part), `tests/`, this file. The gate itself (`CueView`) stays as it is; no hidden values.

## Acceptance criteria
- Replay of the seven sessions: at least 14 of the 16 missed rings guarded, the 88 others unchanged or better, whip contacts not up, swings during and after whips down by at most 5%.
- Megaera's and Alecto's fights: no decision changed. Full suite and pyflakes clean.
- Live: HP a ring over the next 30 rings at most 3; revert above 5.

## Report

### Change (`agent/policy/heuristic.py`, Tisiphone's part only)
1. **She left the view during the charge.** The charge counts as still running, timed from its drawn start. At 0.5 s the ring is registered and the whip hold (from 0.65 s) starts with it. The same holds for a long gap between decisions.
2. **She came into view during the charge** (`late`). Its start is unknown, its end is seen: ring and whip both start at the end.
3. **Last age 0.52 to 0.60 s.** Ring as well as whip. The proposed test "gone before 0.62 s" does not work: at 0.1 s a decision the pose is first missed at about 0.65 s in both cases.
4. **Telling them apart.** Once she is in view: more than 150 units from where she charged drops the ring; still there 0.25 s after the whip's release drops the whip. Her position out of view is not used for this.
5. **Charge never read.** A launch seen in view, with no pose, from a boss who stands still, at least 0.8 s after any other launch, 2 s after another pose and 1.6 s after a whip charge, is taken for ring tick two. If no tick follows it was the last; if two follow it was the first.

`CueView` is untouched. Everything read comes from its output or from the hero's own clock.

### Replay of live096 to live102 (open loop, 14 fights, 104 rings)
| | main | branch |
| --- | ---: | ---: |
| missed rings registered, of 16 | 0 | 15 |
| of those, by the first tick / only at the second | - | 10 / 5 |
| the 88 others still registered by the first tick | 88 | 88 |
| swings from 0.7 s before to 3.5 s after a whip's combo1 | 108 | 105 (-2.8%) |
| swings in registered rings | 51 | 51 |
| swings in the missed rings | 76 | 31 |
| swings in the rest of the fight | 477 | 469 |
| decisions in the core during a missed ring: moving away / nearer | 22 / 66 | 101 / 29 |

- 841 of 17,492 decisions change, 396 of them in the missed rings. Megaera (6,562) and Alecto (8,612): none.
- The one still missed is live099 2677.8 (16 HP). The five found only at the second tick (104 HP) are still open during the first.
- False rings: 10 after `HarpyCollisionWeapon` and 2 after a single lightning launch; each costs a few seconds of caution. 58 whips now carry a ring for about two decisions, until her lunge shows.
- **Not measured:** whip contacts. An open-loop replay cannot show them, so that criterion rests on the live check.

### Tests
`tests/test_tisiphone_unseen_ring.py`: 13 pass; 8 of them fail on main's policy. Full suite: 3,216 passed and 25 skipped without the local room maps; the files with skips rerun with the maps: 2,112 passed, 13 skipped (all need older session data), 1 xfailed. pyflakes clean.

Not played live.
