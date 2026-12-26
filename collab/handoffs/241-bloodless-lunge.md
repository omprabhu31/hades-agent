# 241: the plain Bloodless's lunge
Status: IN REVIEW
Owner: Claude (lead)
## Finding
`BloodlessMelee` (units `BloodlessNaked`, `BloodlessNakedElite`, Asphodel) hit him 42 times in live107 to live113; it cost 231 HP in live111 to live113 and 132 in live113 alone, there more than any attack in Asphodel but the Spreaders' and Ares' trial. 38 of 356 wind-ups were joined to a hit.
In most of the 27 hits looked at one by one he had left its reach in time, by a dash or a walk to 350 to 580 units, and had come back, or begun a swing, when the drawn pose ended: the pose ends about when it fires, 0.52 s after its start, and the blow comes after that. It is the fault of 201, 224, 225 and 229 once more.
## Measured (`runtime/analysis/241/lane.py`, `geo.py`, `naked.py`)
- The drawn facing never changed between two rows of a pose (1,860 pairs) nor after it.
- After the shot it goes 57, 122, 174 and 214 units in 0.05, 0.10, 0.15 and 0.20 s (medians), 216 at 0.15 s in the 90th percentile. The blow lasts 0.15 s (`Fuse`, EnemyProjectiles.sjson); its box rides on the unit, from 20 behind to 200 ahead, 60 to 90 to each side.
- 18 of 56 lunges with him within 90 of the line hit, 1 of 9 at 90 to 120, none of 102 farther off.
## The change (`agent/policy/heuristic.py`)
Both units join the Louts' and Numbskulls' lanes (`_LUNGES`): line of the drawn facing, 90 to each side and his own half width, from 20 behind to 450 ahead, fires after 0.52 s, stays 0.20 s longer. While the lane stands, the general wind-up reflex leaves them to it, as with the Louts. Nothing else is new.
## Checks
- Model on eight recorded Asphodel rooms with the real maps, bank pulses and decision times (`241/room.py`, not evidence of play). Before the change 17% of its lunges hit, in the logs 12%.

| Bloodless | Fights each | Hits a fight | Time | Dashes |
|---|---|---|---|---|
| 1 | 128 | 0.08 to 0.02 (change -0.05, 95% -0.12 to +0.01) | | |
| 3 | 192 | 2.05 to 0.47 (-1.58, -2.03 to -1.16) | 15.3 to 13.0 s (-2.2, -3.5 to -0.9) | 6.9 to 3.0 |
| 5 | 128 | 6.41 to 1.55 (-4.86, -5.65 to -4.04) | 25.4 to 21.2 s (-4.3, -6.8 to -1.6) | |

  Time in lava 0.00 to 0.01 s a fight with three. One of the fights with five was not over after 90 s: the last enemy stood behind a wall's corner, 118 units off, and the model's enemies do not walk round corners.
- Open floor (`241/sim.py`), decisions every 0.105 and 0.15 s, tougher enemies: with three, 0.35 to 0.80 hits before, 0.03 after.
- Replay: 485 of 34,581 decisions of live113 differ and 356 of 34,162 of live112, all in Asphodel.
- `tests/test_bloodless_lunge.py`; suite 906, 1,133 (10 skipped, 1 xfailed), 1,236 and 1,061 passed; pyflakes clean.
## Live check
60 wind-ups with him within 500 at the start (`naked.py`, base 42 hits in 356 wind-ups of any distance): pass at 0.05 of them hit or less, revert at 0.12 or more, or if lava entries a minute rise by half.
