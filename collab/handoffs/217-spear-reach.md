# 217: the hoplite spears reach farther than he thinks
Status: IN REVIEW
Owner: Claude (lead)
## Goal
Fewer hits from Elysium's hoplite spears (`PhalanxTrap`), the costliest attack in its ordinary rooms: 26 hits, 310 HP in six sessions (live100, 101, 105, 107, 108, 110).
## Evidence (`runtime/analysis/217/`)
- `phalanx.py`: before all 26 hits the pre-attack pose was drawn for 0.45 s or more and he did step away. At about 200 units he took himself to be clear, turned back towards the fight, and was hit.
- `reach.py`: in the statue's frame the hits lie 35 to 254 along and up to 72 to the side. Of the strikes with him 260 to 330 along and within 100 to the side, 0 of 9 hit. 141 used 200 and 54.
- The game files agree: `BarrelLength` 50 and `Range` 150 give the spear's centre 200; its box is 32 longer and 54 to each side (`EnemyProjectiles.sjson:7941`), and he is hit by his own edge.
## Change (`agent/policy/heuristic.py`)
- While the pose is drawn and for 0.15 s after the shot, the spear covers 0 to 260 along and 80 to the side. After that the old, smaller zone holds, so the fight goes on.
- He leaves it by one step more (55), or his next step towards the fight would end inside again.
- He dashes only if a walk cannot get him out before the strike (0.5 s after the pose starts). Before, one decision's walk had to be enough.
- Inputs are the same drawn pose, facing and position as before.
## Verification
- `loop.py`, closed loop from 0.7 s before each strike near him (54 strikes; the policy moves him, everything else keeps its recorded path): 19 strikes hit him with the old code, 2 with the new. Dashes 18 and 17, swings 37 and 34. On his recorded path the model agrees with the log on 51 of 54. The rows of other enemies' shots are left out after the first step, and nothing reacts to him.
- `tests/test_elysium_traps.py`; `test_spear_covers_the_band_past_150` had fixed the old reach (250 is safe) and now has the measured one.
## Live check
10 visits with strikes near him: pass at 0.15 hits a strike or less (base 24 of 54 events), revert at 0.40.
## Reviews
