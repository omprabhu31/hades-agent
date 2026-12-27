# 275: out from under the armoured Pest's bombs
Status: DONE (with 274, on one branch)
Owner: Claude (lead)

## Goal
The armoured Pest of the Temple of Styx (`ThiefImpulseMineLayer`) throws bombs that come down where the hero stood. The agent is gone when they do.

## Context
- live117: 6 launches, 4 hits, 100 HP; live116: 12 launches, no hit (`runtime/analysis/275/bombs.py`). The policy did not know this enemy, and stood still through most of the flights.
- `GrenadierWeapon` (`EnemyProjectiles.sjson`): a lob, 25 damage, radius 410 by 0.85 across and 0.4 deep, with a warning decal on the ground where it lands. From the four hits: in the air for 0.06 s times the root of the distance (1.95, 1.36, 1.57 and 1.57 s at 1,066, 496, 679 and 679 units; within 0.03 s), at the place where he stood at the throw. A Pest throws twice, 0.2 s apart.
- One of the two throws from far away was in the picture but outside CueView's box for attacks; the policy does not learn of those.
- The mini-boss (`ThiefImpulseMineLayerMiniboss`) throws six at once in a fan; it is not covered, and none has been recorded.

## What it does
- `agent/policy/pest_bombs.py`: a bomb for each throw seen (`firedAgo` through CueView), with place and time. Nothing hidden is used.
- `_out_of_marks` in `heuristic.py` is the dodge of 274, now for any strikes of known place and time: keep the meant action if it costs no strike; else the heading, with a second leg, that costs least; a dash only if it saves enough (two strikes of Wrath, one bomb).
- A first try with the ring of a falling rock (`_RockZone`) as a ranged threat halved the hits only (27 of 36 to 14 of 47): the walk out dithered along the long side of the ellipse.

## Scope
`agent/policy/pest_bombs.py`, `agent/policy/heuristic.py`, `tests/test_pest_bombs.py`.

## Report
Model (`runtime/analysis/275/sim.py`): the whole policy, closed loop, on two real rooms, Pests that throw and walk away, 10 fights a row, all won.

| Room | Pests | HP a fight before | after | bombs that hit before | after | seconds before | after |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D_Mini10 | one | 67.5 | 10.0 | 27 of 36 | 4 of 45 | 6.4 | 8.6 |
| D_Mini10 | two | 242.5 | 80.0 | 97 of 114 | 32 of 178 | 13.3 | 20.4 |
| D_Combat03 | one | 82.5 | 5.0 | 33 of 39 | 2 of 48 | 7.5 | 9.1 |
| D_Combat03 | two | 247.5 | 57.5 | 99 of 136 | 23 of 174 | 16.1 | 19.5 |

Not modelled: other enemies in the room.

## Reviews
With 274, see there (Grok and Claude: merge after fixes). On the bombs alone: the place is right (the game's own marker lay within 38 units of where he stood at all 18 recorded throws, by both reviewers' counts), but the time rests on four hits, all from more than 490 units. Two bombs that should have hit by it did not (live117 from 1,066 units, live116 from 329). Next: compare the times in the next sessions, above all from close by.

## 291: aim and flight corrected (2026-12-27)
A late review by Antigravity (of the version before the merge; its other findings had been dealt with by then) found the flight 0.06 to 0.08 s too short for throws from under 450 units, and bombs that came down beside the calculated place when he was running.
- **Aim** (`runtime/analysis/291/lag.py`, live116 to live119, 24 throws at a hero who had moved over 60 units in the last half second): the throw points to where he was about 0.2 s before. Median miss of his place at the throw 46, 0, 11 and 32 units (all throws of each session), of his place 0.2 s before 1, 0, 11 and 20.
- **Flight**: the lob of `EnemyProjectiles.sjson` (60 degrees, from 101 up, gravity 1000) fits all nine recorded hits within 0.03 s; the old formula was up to 0.07 s early.
- **Model** (`291/sim.py`: 275's with the aim and flight above, 24 fights each), HP lost a fight, before > after: D_Combat03 one Pest 28 > 5, two 107 > 52; D_Mini10 one 37 > 17, two 107 > 42.
- The marker is drawn where the bomb comes down, so this is still what a player sees.
