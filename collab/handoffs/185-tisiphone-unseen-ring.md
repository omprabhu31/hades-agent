# 185: Tisiphone's rings that the policy never registers
Status: OPEN
Owner: unassigned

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
