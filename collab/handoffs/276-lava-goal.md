# 276: over the lava to a target that hovers
Status: IN REVIEW
Owner: lead (Claude)

## Goal
In Asphodel he crosses to the enemies' bank soon, also when his target hovers over the lava.

## Context
- live118, B_Combat01, depth 18: he paced for about 100 s on his own bank, 400 to 600 units from Gorgons on the other one, and lost 98 HP to their petrifying shots. The next room was a mini-boss, which he entered on 15 of 175 HP and died in. The map has a crossing with one dash (23 launches).
- The crossing by the map (262) was asked 133 times before the stall it waits for (48 decisions without progress), which a few steps along his own bank reset. When it was allowed, 30 of 42 times the target hovered over the lava, on no bank, so there was nowhere to cross to (`runtime/analysis/275/cross.py`).

## Change
- `heuristic._lava_bank_goal`: a target on a bank is the goal, as before. For a hovering one the goal is the nearest enemy on a bank he can get to, else the dry place nearest to the target within 230 units (`LavaWays.beside`).
- For a hovering target the crossing begins after 12 decisions without progress, not 48. For others nothing changes: with 12 for all, the takeoffs a few units wide (206) went wrong more often.
- The ordinary route search finds a route for a hovering target every few decisions and loses it again, and each time it turned him round on the way to the launch. While the crossing is due (`_lava_bank_stalled`) it goes on; once a launch has failed the route search has its turn again.
- `LavaWays._field`: the way to a launch, and the choice of the launch, go by the distance along the bank, not the straight line, which led him to and fro in a corner. 5 ms once for each launch, then kept (32).

## Evidence (models, not live play)
`runtime/analysis/276/sim.py`: the whole policy in the recorded visit, enemies on their recorded tracks, no stones to cast, at most 120 s, 12 seeds:

| | won | mean s | HP lost |
|---|---:|---:|---:|
| before | 3 of 12 | 102.6 | 61.7 |
| 276 | 12 of 12 | 41.7 | 18.5 |

No step or landing in lava. The four visits of 262's model, whose Wave-Makers stand on banks, 12 seeds (`runtime/analysis/276/m262.sh`, `m262.py`), won and mean s, before and now: live107 B_Combat07 12 of 12 in 80.4, 11 of 12 in 85.9; live108 B_Combat05 9 of 12 in 89.3, 7 of 12 in 83.2; live108 B_Combat07 9 of 11 in 62.7, 10 of 11 in 68.0; live116 B_Combat05 11 of 11 in 18.3, 11 of 11 in 16.6. That is no gain and no clear loss; the runs depend on the time each search gets, so the same seed differs from run to run.
The narrow takeoff of 206 over 20 seeds (`runtime/analysis/276/t206.py`): 18 the same number of decisions, two later (160 to 181, 184 to 188).

## Scope
`agent/policy/heuristic.py`, `agent/policy/lava_ways.py`, `tests/test_lava_ways.py`.

## Open
- live check: seconds in Asphodel visits with no enemy within 230 units and none on his bank.
