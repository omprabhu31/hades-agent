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
- `LavaWays.step(..., wet=True)`: a dash counts if each of its landings (seven, from 225 to 420 units) is on a nearer bank or at most `WADE` = 100 units straight on short of it, his own bank is in no direction as near, and the shore ahead is dry for a whole step, so that the escape from the lava leads there too. The dash with the least wading is taken, a dry launch at hand comes first, and `_soft_field` leads to the nearest place for such a dash.
- `heuristic._lava_apart_at`: allowed 3 s after he last hurt anybody on this bank (time, not decisions), with more than 30 HP on the bar and nobody in sight on his own bank. Casting still comes first. After 40 calls that bring him no nearer to such a dash he leaves them for 6 s.
- `wading`: the heading of the meant dash. `_guard_lava` and the navigator turned every wet dash; they let this one through if `LavaView.wade_clear` agrees at the pose they see. It is passed on like `guarded_spawn_wait` and reset every decision.
- `LavaView.escapes`: two pools with a chink of at most 20 units between them count as one. It left out the nearest shore behind such a chink and led him the long way back.

## Evidence (models, not live play)
`runtime/analysis/277/run.sh`, `model.py`, `table.py`: 262's visits plus live118's B_Combat03, the budget of the ordinary search spent, lava that burns and lets him walk. Time until he is on the enemy's bank (at most 120 s) and waves that hit. 277 ran on 12 seeds; 276 on the same 12, with 8 of them run twice:

| Visit | joined, 276 and 277 | mean s | wave hits |
|---|---|---|---|
| live107 B_Combat07 | 17 of 20, 12 of 12 | 106.3, 10.5 | 20.6, 0.7 |
| live108 B_Combat05 | 7 of 20, 11 of 12 | 102.2, 36.1 | 18.4, 5.4 |
| live108 B_Combat07 | 17 of 19, 11 of 11 | 74.4, 19.3 | 17.9, 3.5 |
| live116 B_Combat05 | 18 of 18, 11 of 11 | 20.7, 13.5 | 3.2, 1.7 |
| live118 B_Combat03 | 20 of 20, 12 of 12 | 30.7, 17.0 | 5.4, 1.3 |

Lava cost at most 1 HP a run, and none of the dashes ended in it: the assumed span is wider than the real one.
`runtime/analysis/277/atlas.py` plays up to 150 wet launches for each pair of banks in every room, with dashes of 225 to 420 units and then the escape. Before the last change to the escape 83 of the wet landings led back to his own bank. After it, in the eight rooms played again (all five that had such cases among them), 3 of 6,746 did, all in B_Combat22 with a dash of 225 units; the shortest on record is 259. The longest way out was 97 units. The first `_soft_field` of a bank takes up to 50 ms while a game runs beside it, then it is kept.

## Scope
`agent/policy/lava_ways.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/navigation.py`, `agent/env/combat.py`, `scripts/run_agent.py`, `tests/test_lava_ways.py`, `tests/test_bc05_combat_approach.py`, `tests/test_bc03_combat_approach.py`, `tests/test_lava_room_search.py` (tests of the route search are kept to dry launches or take the wading along), `tests/test_env_combat.py`, `tests/test_step_limit_rescue.py`.

## Open
- A shot of a Gorgon that petrifies him in the lava: a second would cost 14 to 19 HP. `_enters_shot` is asked before the dash, as for every crossing.
- Live check: `276/visit.py` and `276/wet.py`: seconds apart, and HP lost to lava in crossings.

## Reviews
Claude and Grok: both merge after fixes. The lead fixed these; tested, not reviewed again.
- An enemy on his own bank beyond a swing's reach did not hold him back (Claude).
- A short landing whose nearest way out leads home (Grok; Claude's atlas found one from 278 units on). The strip rule, the rule for every direction, and the escape's chink above.
- `wade_clear` asked for less room beside a live pool than `dash_clear` (Grok).
- A wet launch that stays blocked was never given up (Claude).
- 15 HP was thin should he be petrified in the lava: by the logged ticks a second more costs 14 to 19 HP (Claude). Now 30, and no wet landing while the HUD is hidden (Grok).
- The seconds apart went on after a visit to another bank during which no crossing was asked for (Claude).
- `wading` was set for dry dashes as well (Grok).
- The tests did not notice missing wiring, the field or the bank rules (both). They do now: policy, wrapper, runner, environment, field, both bank rules, giving up.
- The seeds in the table were miscounted (Claude).
Not changed: the first field's time (both), and one melee enemy at the landing (Grok): `crowded` asks for two, as for every crossing.
