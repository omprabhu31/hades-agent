# 277: a landing a little short of the bank
Status: IN REVIEW
Owner: lead (Claude)

## Goal
In Asphodel he joins the enemy on the next bank within seconds, instead of pacing opposite it under its shots.

## Context
- live118: in B_Combat03 he paced for about 150 s some 1,100 units from an elite Wave-Maker on the next bank and lost 133 HP to its waves (7 HP each), in B_Combat01 about 100 s and 98 HP opposite Gorgons (276).
- Lava, from the logs of live116 and live118 (`runtime/analysis/276/ticks.py`): 1, 1, 2, 2, 3, 3 HP and so on, one tick every 0.2 s from the first contact; he walks 270 units/s in it, half his speed; the count starts anew some time after he has left it. While he dashes it does not burn.
- Every crossing asks that the whole span of possible landings (225 to 420 units; recorded dashes go 278 to 353) is dry and a hero's radius from lava. Some launches are only a few units wide for that reason, and he walks in steps of 18 or 50.
- The count for the crossing (262) starts again when he gains ground on his own bank, so a hero who dodges to and fro never gets there.

## Change
- `LavaWays.step(..., wet=True)`: a dash counts if each of its landings is on a nearer bank or at most `WADE` = 100 units straight on short of it, and his own bank is not the nearer one. The dash with the least wading is taken, a dry launch at hand comes first, and `_soft_field` leads to the nearest place for such a dash.
- `heuristic._lava_apart_at`: allowed 3 s after he last hurt anybody on this bank (time, not decisions), with more than 15 HP on the bar. Casting still comes first, as does whoever is on his bank or in reach.
- `wading`: the heading of the meant dash. `_guard_lava` and the navigator turned every wet dash; they let this one through if `LavaView.wade_clear` agrees at the pose they see. It is passed on like `guarded_spawn_wait` and reset every decision.
- Once in lava, the escape to the nearest edge is the old one.

## Evidence (models, not live play)
`runtime/analysis/277/run.sh`, `model.py`, `table.py`: 262's visits plus live118's B_Combat03, the budget of the ordinary search spent, lava that burns and lets him walk. Time until he is on the enemy's bank (at most 120 s) and waves that hit, 276 (20 seeds) and 277 (12 seeds):

| Visit | joined | mean s | wave hits |
|---|---|---|---|
| live107 B_Combat07 | 17 of 20, 12 of 12 | 106.3, 10.3 | 20.6, 0.8 |
| live108 B_Combat05 | 7 of 20, 12 of 12 | 102.2, 31.1 | 18.4, 4.0 |
| live108 B_Combat07 | 17 of 19, 11 of 11 | 74.4, 10.8 | 17.9, 1.0 |
| live116 B_Combat05 | 18 of 18, 11 of 11 | 20.7, 7.1 | 3.2, 0.8 |
| live118 B_Combat03 | 20 of 20, 12 of 12 | 30.7, 12.7 | 5.4, 1.1 |

Lava cost at most 1 HP a run, and none of the dashes ended in it: the assumed span is wider than the real one. 276's model of live118's B_Combat01, 12 seeds: 17.4 s and 6.7 HP a fight, 276 alone 41.9 s and 17.8 HP.
A wait of 6 s instead of 3 s: 13.1, 32.4, 14.5, 8.3 and 13.7 s.

## Scope
`agent/policy/lava_ways.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/navigation.py`, `agent/env/combat.py`, `scripts/run_agent.py`, `tests/test_lava_ways.py`, `tests/test_bc05_combat_approach.py` (206's test is kept to dry launches).

## Open
- A shot of a Gorgon that petrifies him in the lava: 1 s would cost some 10 HP. `_enters_shot` is asked before the dash, as for every crossing.
- Live check: `276/visit.py` and `276/wet.py`: seconds apart, and HP lost to lava in crossings.
