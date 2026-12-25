# 201: Keep off the line of a Lout's lunge until it is over
Status: DONE (merged 2026-12-25; not yet live)
Owner: Claude (lead)
## Goal
Fewer hits by the Louts (`PunchingBagUnit`, plain and elite): 766 HP in live101, 102, 104, 105 and 106, the largest cost in Tartarus (4,524 HP).
## What the logs show (`runtime/analysis/201/`: `lane.py`, `lane2.py`, `size.py`; the same five sessions)
- 583 wind-ups in the bridge's rows and 99 hits (774 HP), 94 of them joined to a wind-up. Damage rows name no attacker's id, so 16 of these joins could be another Lout's (Codex).
- The lunge goes where he faces when the pose starts: he does not turn in the pose (p90 0 degrees), and the way he then went is 1 degree off in the median, 8 at p90 (422 lunges).
- Hits come 0.60 to 1.02 s after the start of the pose, up to 100 units beside the line in 95 of 102 (box 60, plus the hero), and up to 740 along it.
- In 40 of the 94 hits he had been more than 110 units off the line during the pose and was hit after coming back. The old reflex steps across the line as long as the pose is drawn, and forgets it when the lunge starts.
- The old reflex also steps aside from every Lout that winds up within 600 units, wherever he faces.
## Change
`agent/policy/heuristic.py`: `_lout_lanes`. From the first sight of the pose (drawn) and the facing (drawn) a lane from 120 behind the Lout to 730 in front, kept for 1.02 s from the start of the pose, with the other ranged threats: he leaves it, and no walk, dash or approach goes into it. A dash is allowed when a walk is too late. The lane keeps its place and time through the pose. It is dropped if the pose ends in view within 0.3 s, the Lout dies or the room changes; kept if the Lout leaves the picture. If the pose was running already when he came into view, nobody knows when he fires, so the lane also covers a lunge that starts when the pose ends. A lane that no step of his can enter does not count, so that it changes nothing else. The old reflex skips Louts whose facing is known, as it does for Megaera's lunge. Only on-screen information: the pose, its age and the facing were already in `obs`, after `CueView`.
`tests/test_lout_lane.py`.
## Model (`runtime/analysis/201/sim.py`)
The real policy against Louts on an open floor, 40 seeds. A plain model of play, not evidence about it.

| Louts, decisions | Hits before | Hits after | Seconds before | Seconds after |
| --- | ---: | ---: | ---: | ---: |
| 2, 0.1 s | 1.02 | 0.20 | 28.0 | 17.8 |
| 2, 0.25 s | 2.17 | 0.35 | 58.3 | 41.1 |
| 4, 0.1 s | 5.12 | 0.93 | 54.2 | 28.7 |
| 4, 0.25 s | 9.25 | 1.05 | 88.5 | 65.1 |

In the last row before, 2.05 of 4 Louts were killed within the 90 s limit; after, all 4.
## Live check
Hits per wind-up (`lane.py`, `lane2.py`, the same count): 94 of 583 (16%) before. After 100 wind-ups pass at 10% or less, revert at 16% or more, or if fights with Louts get longer by a quarter.

## Reviews
**Codex (`5933b5e`): merge after fixes.** Taken: a Lout that leaves the picture keeps his lane, also in play (his pose is withheld then, which had dropped it); a pose first seen late; the lane is anchored once; a lane out of reach no longer changes attacks or stall recovery; tests for these and for the late dash. With walls 110 to each side and four Louts its model gave 18.8 to 10.8 hits (first version). Not taken: the elite's shockwave (`PunchingBagUnitWeaponElite`) belongs to the attribute "Wavemaking", which the game has commented out, and none of 205 elite wind-ups has a second one within 2.3 s. Open: his way out of a lane can lie along a Brimstone beam, as with the old reflex; the beam code refuses every step that starts in a lane, so it can't choose there.

**Antigravity (`5933b5e`): merge after fixes.** It found the camera fault too, and confirmed the game data, the geometry at eight angles and that the shockwave can't occur. Taken: under Frenzy an elite fires after 0.44 s, which had dropped the lane as the lunge began (none of the logged elites had it), so a pose that ends after 0.3 s or more now counts as fired; a row without a facing no longer ends a lane; tests at eight angles for all four edges, and for the room change; the count above. Not taken: rows without an id or a pose age (none in five sessions) and the super elite (only in optional challenges).
The changes since the reviews are tested, not reviewed again.
