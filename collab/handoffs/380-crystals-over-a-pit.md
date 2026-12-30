# 380: a Snakestone out over a pit
Status: IN PROGRESS
Owner: Claude (implementer), Claude lead
## Goal
A Snakestone that hangs over a pit, beyond the reach of his sword, no longer stays alive for most of a minute while its beams burn him.
## Context
- live139 lost 683 HP to forked beams (live138: 69, live136: 92), 454 of them in two visits of D_Combat02, one of them the session's only death. Launches cost about as much each as before (4.95 HP; 2.8 to 12.8 in the five sessions before), but there were 138 instead of 15 to 33: the crystals lived longer.
- `runtime/analysis/380/pit.py LIVE`: crystals over a pit of the map (mirrored rooms counted) for 234 of 756 crystal-seconds in live139; six stood so for over 12 s in nine sessions (live127, live131 twice, live139 three times), all in D_Combat02 and D_Combat06. His own blows push them out; they hang up to 298 units past the edge. His sword has hit them from at most about 280 units (height counted as y / 0.65).
- `runtime/analysis/380/stones.py live139 2574 2649` (first visit, two crystals at 0.66 and 0.54 of their health, 70 s without a swing):
  1. 2592 to 2616: his three Bloodstones lay on floor at the other end of the room (two of them on cells the planner does not have, one on a cell it has). He walked up and down the pit's edge under the beams until the game gave them back. A cast takes 0.16 to 0.18 of a crystal.
  2. 2617 to 2626 and 2633 to 2635: about ten casts from behind the pillar base near (9360, 12475) went into it; the stones lay at his feet at once, though the crystal's row said `los`.
  3. 2628 to 2632 and 2636 to 2647: two stones in hand, nothing thrown for 4 and 11 s.
- `stones.py live139 5133 5179` (second visit, one crystal at 0.15): its three stones fell into the pit (230 to 260 units past the edge), and he paced the edge for 25 s until the game gave them back; 54 HP.
- The room is mirrored on some visits: `grid.alignment` and `planner.transform`.
## Wanted
While the only enemies in the fight are Snakestones his sword cannot reach from any floor he can walk to:
1. he fetches stones that lie on floor he can get to, dodging as usual;
2. he does not throw from a place from which the throw ends in a pillar, but steps to one with a clear line;
3. he throws what he has in hand when the line is clear;
4. with no stone to be had he keeps out of the beams (out of their reach of 1,330, or behind what stops them) until they come back, rather than at the edge.
Fights with anything his sword can reach stay as they are.
## Hard rules that matter
Only what is on screen (hard rule 5): the policy reads `obs`, never `info`. A crystal out of the picture is where he last saw it. A stone's place only while it is drawn or remembered from when it was.
## Report
