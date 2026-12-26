# 243: the Thugs' blow
Status: IN REVIEW
Owner: Claude (lead)
## Finding
A Thug (`HeavyMelee`, `HeavyMeleeElite`, Tartarus) hit him 73 times in eleven sessions (live101 to live113), 706 HP. Until now he took its wind-up with the general reflex, which ends with the drawn pose; and in 152 of 566 blows it had begun its wind-up anew while the pose stayed drawn (241), so that the reflex had been spent on the wrong line. 22 of the 71 hits joined to a blow were of that kind.
## Measured (`runtime/analysis/243/lunge.py LIVE`, `geo.py`, from the main checkout)
- It fires 0.54 s after the pose starts (`PreAttackDuration` 0.40 and `PreFireDuration` 0.13), or 0.56 to 0.76 s (p10 to p90) after the last turn in the pose.
- Then it goes 65 units in 0.1 s and 98 in 0.2 s (medians) and stands. The blow lasts 0.18 s (`Fuse`); its box rides on the unit, 10 behind to 310 ahead, 40 to each side at the back and 80 at the front.
- 95% of the hits came within 0.17 s of the shot, up to 434 ahead of where it stood, 95% within 96 of the line. By his closest place to the line: 70 of 186 blows hit within 120, 1 of 344 farther off.
## The change (`agent/policy/heuristic.py`)
Both units join the lanes of 201, 225 and 241 (`_LUNGES`): 80 to each side and his own half width, from 30 behind to 440 ahead, fires after 0.54 s, stays 0.22 s longer.
## Checks
- Model (`243/sim.py`, open floor, no other enemies; not evidence of play), 60 fights each, 27% of the wind-ups begun anew, against 241:

| Thugs | Decision | Hits a fight | Time | Dashes |
|---|---|---|---|---|
| 1 | 0.105 s | 0.02 to 0.00 | 9.3 to 9.0 s | 3.3 to 1.2 |
| 1 | 0.15 s | 0.07 to 0.00 | 11.4 to 10.9 s | 4.0 to 1.8 |
| 3 | 0.105 s | 1.18 to 0.07 | 18.0 to 14.9 s | 11.9 to 3.9 |
| 3 | 0.15 s | 1.40 to 0.03 | 23.2 to 18.9 s | 16.8 to 6.8 |

- Replay against 241: 312 of 34,162 decisions of live112 and 207 of 34,581 of live113 differ, all in Tartarus.
- `tests/test_thug_lunge.py`; suite 930, 1,159 (10 skipped, 1 xfailed), 1,230 and 1,051 passed; pyflakes clean.
## Live check
80 blows (`lunge.py`, `geo.py`; base 71 hits in 566): pass at 0.05 hit or less, revert at 0.12, or if rooms with them get longer by a quarter.
## Not in this change
The elite's three shockwaves (`HeavyMeleeEliteShockwave`).
