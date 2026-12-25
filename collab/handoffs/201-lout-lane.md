# 201: Keep off the line of a Lout's lunge until it is over
Status: IN PROGRESS (to be reviewed)
Owner: Claude (lead)
## Goal
Fewer hits by the Louts (`PunchingBagUnit`, plain and elite): 766 HP in live101, 102, 104, 105 and 106, the largest cost in Tartarus (4,524 HP).
## What the logs show (`runtime/analysis/201/`: `lane.py`, `lane2.py`, `size.py`; the same five sessions)
- 583 wind-ups in view of the bridge, 94 of them joined to a hit.
- The lunge goes where he faces when the pose starts: he does not turn in the pose (p90 0 degrees), and the way he then went is 1 degree off in the median, 8 at p90 (422 lunges).
- Hits come 0.60 to 1.02 s after the start of the pose, up to 100 units beside the line in 96 of 102 (box 60, plus the hero), and up to 740 along it.
- In 40 of the 94 hits he had been more than 110 units off the line during the pose and was hit after coming back. The old reflex steps across the line as long as the pose is drawn, and forgets it when the lunge starts.
- The old reflex also steps aside from every Lout that winds up within 600 units, wherever he faces.
## Change
`agent/policy/heuristic.py`: `_lout_lanes`. From the pose (drawn) and the facing (drawn) a lane from 120 behind the Lout to 730 in front, kept for 1.02 s from the start of the pose, with the other ranged threats: he leaves it, and no walk, dash or approach goes into it. A dash is allowed when a walk is too late. Dropped if the pose ends early, the Lout dies or the room changes; kept if he only leaves the picture. The old reflex skips Louts whose facing is known, as it does for Megaera's lunge. Only on-screen information: the pose, its age and the facing were already in `obs`.
`tests/test_lout_lane.py`.
## Model (`runtime/analysis/201/sim.py`)
The real policy against Louts on an open floor, 40 seeds. A plain model of play, not evidence about it.

| Louts, decisions | Hits before | Hits after | Seconds before | Seconds after |
| --- | ---: | ---: | ---: | ---: |
| 2, 0.1 s | 1.02 | 0.30 | 28.0 | 17.7 |
| 2, 0.25 s | 2.17 | 0.78 | 58.3 | 40.0 |
| 4, 0.1 s | 5.12 | 1.48 | 54.2 | 28.3 |
| 4, 0.25 s | 9.25 | 2.15 | 88.5 | 64.1 |

In the last row before, 2.05 of 4 Louts were killed within the 90 s limit; after, all 4.
## Live check
Hits per wind-up within the bridge's view: 94 of 583 (16%) before. After 100 wind-ups pass at 10% or less, revert at 16% or more, or if fights with Louts get longer by a quarter.
