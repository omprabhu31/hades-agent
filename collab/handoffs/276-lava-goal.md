# 276: over the lava to a target that hovers
Status: DONE
Owner: lead (Claude)

## Goal
In Asphodel he crosses to the enemies' bank soon, also when his target hovers over the lava.

## Context
- live118, B_Combat01, depth 18: he paced for about 100 s on his own bank, 400 to 600 units from Gorgons on the other one, and lost 98 HP to their petrifying shots. The next room was a mini-boss, which he entered on 15 of 175 HP and died in. The map has a crossing with one dash (23 launches).
- The crossing by the map (262) was asked 133 times before the stall it waits for (48 decisions without progress), which a few steps along his own bank reset. When it was allowed, 30 of 42 times the target hovered over the lava, on no bank, so there was nowhere to cross to (`runtime/analysis/275/cross.py`).

## Change
- `heuristic._lava_bank_goal`: a target on a bank is the goal, as before. For one over the lava it is the dry place nearest to it within 230 units on a bank he can get to, else the enemy nearest to it on such a bank. If he can strike it from his own bank, or somebody else stands there, he does not cross.
- `heuristic._crossing_due`: for a target over the lava the crossing begins after 12 decisions without progress, not 48. The goal is kept until he is over or has hurt somebody. For targets on a bank the wait is as before.
- The ordinary route search finds a route for a hovering target every few decisions and loses it again, and each time it turned him round on the way to the launch. While the crossing is due it goes on; once a launch has failed the route search has its turn again.
- `LavaWays._field`: the choice of the launch, the walk to it and the check that he gains ground go by the distance along the bank, not the straight line, which led him to and fro in a corner. This holds for every target. A field takes about 5 ms (up to 9 on the largest map); one is made for each launch and one for his own place every 100 units, outside the time limit of the search.

## Evidence (models, not live play)
`runtime/analysis/276/sim.py`: the whole policy in the recorded visit, enemies on their recorded tracks, no stones to cast, at most 120 s, 12 seeds:

| | won | mean s | HP lost |
|---|---:|---:|---:|
| before | 4 of 12 | 100.5 | 59.5 |
| 276 | 12 of 12 | 41.9 | 17.8 |

No step or landing in lava. The four visits of 262's model, whose Wave-Makers stand on banks (`runtime/analysis/276/m262.sh`, `m262.py`), won and mean s, before and now: live107 B_Combat07 12 of 12 in 80.4, 12 of 12 in 72.1; live108 B_Combat05 9 of 12 in 89.3, 10 of 12 in 77.7; live108 B_Combat07 9 of 11 in 62.7, 10 of 11 in 71.7; live116 B_Combat05 11 of 11 in 18.3, 11 of 11 in 16.2. No clear difference: 41 of 46 before, 43 now. The runs depend on the time each search gets, so the same seed differs from run to run.
The narrow takeoff of 206, 20 seeds (`runtime/analysis/276/t206.py`): as before but for two seeds, 160 to 198 decisions and 184 to 188 (once over the test's 200, with five processes running).

## Reviews
Grok and Claude: merge after fixes. All fixed by the lead, tested, not re-reviewed:
- the short wait stayed in force when the target changed to one on a bank (both, high/medium);
- the goal could lie on his own bank, or change with every decision (both, high);
- he dashed past an enemy he could strike (Claude, high);
- a launch was given up while he gained ground along the bank (Claude, medium);
- launches at the very shore were outside their own field (both, medium);
- a field was made anew for every cell he entered (both, medium): now every 100 units;
- the tests did not notice 11 of 13 changes to the code (Claude, medium). Nine changes tried on the new tests: all noticed.
Not changed: the two fields can add about 10 ms to a decision of about 100 ms, a few times in a room.

## Scope
`agent/policy/heuristic.py`, `agent/policy/lava_ways.py`, `tests/test_lava_ways.py`.

## Open
- live check: seconds in Asphodel visits with no enemy within 230 units and none on his bank.
