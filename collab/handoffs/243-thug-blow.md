# 243: the Thugs' blow
Status: DONE (live check open)
Owner: Claude (lead)
## Finding
A Thug (`HeavyMelee`, `HeavyMeleeElite`, Tartarus) hit him 73 times in eleven sessions (live101 to live113), 706 HP. Until now he took its wind-up with the general reflex, which ends with the drawn pose; and in 152 of 566 blows it had begun its wind-up anew while the pose stayed drawn (241), so that the reflex had been spent on the wrong line. 23 of the 72 hits joined to a blow were of that kind.
## Measured (`runtime/analysis/243/lunge.py LIVE`, `geo.py`, from the main checkout)
- It fires 0.54 s after the pose starts (`PreAttackDuration` 0.40 and `PreFireDuration` 0.13), or 0.56 to 0.76 s (p10 to p90) after the last turn in the pose.
- Then it goes 65 units in 0.1 s and 98 in 0.2 s (medians) and stands. The blow lasts 0.18 s (`Fuse`); its box rides on the unit, 10 behind to 310 ahead, 40 to each side at the back and 80 at the front.
- 95% of the hits came within 0.17 s of the shot, up to 434 ahead of where it stood, 95% within 96 of the line. By his closest place to the line: 72 of 186 blows hit within 120, 0 of 344 farther off.
- His blows push an armoured Thug along in its pose: 37 of 264 elite poses went over 20 units, up to 322 (Antigravity).
## The change (`agent/policy/heuristic.py`)
Both units join the lanes of 201, 225 and 241 (`_LUNGES`): 80 to each side and his own half width, from 30 behind to 440 ahead, fires after 0.54 s, stays 0.22 s longer.
- The line goes along with a unit that is pushed over 20 units in its pose (`_LUNGE_SHIFT`, for every unit in `_LUNGES`).
- He begins no swing on a Thug's line when too little time is left to walk off after it (`_skull_soon`, as for the Numbskulls).
## Checks
- Model (`243/sim.py`, open floor, no other enemies; not evidence of play), 60 fights each, 27% of the wind-ups begun anew, against 241:

| Thugs | Decision | Hits a fight | Time | Dashes |
|---|---|---|---|---|
| 1 | 0.105 s | 0.02 to 0.00 | 9.3 to 9.3 s | 3.3 to 0.7 |
| 1 | 0.15 s | 0.07 to 0.00 | 11.4 to 11.5 s | 4.0 to 1.4 |
| 3 | 0.105 s | 1.18 to 0.05 | 18.0 to 16.3 s | 11.9 to 2.4 |
| 3 | 0.15 s | 1.40 to 0.00 | 23.2 to 21.2 s | 16.8 to 5.2 |

- Replay against main: 342 of 34,162 decisions of live112 and 245 of 34,581 of live113 differ, 328 and 212 of them in Tartarus; the 14 and 33 in Asphodel are plain Bloodless pushed in their pose.
- Two lanes at once (Grok: between two Thugs facing each other he walks along the overlap and is out 0.04 s before the blow): of 91 decisions in two lanes in live111 to live113 there was none without a step that helps, so nothing was changed (`243/pair.py`).
- `tests/test_thug_lunge.py`; SUITE
## Live check
80 blows (`lunge.py`, `geo.py`; base 73 hits in 566): pass at 0.05 hit or less, revert at 0.12, or if rooms with them get longer by a quarter.
## Not in this change
The elite's three shockwaves (`HeavyMeleeEliteShockwave`, none seen in these sessions) and `HeavyMeleeSuperElite` with its faster pose (not at Heat 0).
## Reviews
Antigravity and Grok on `30a0ad25`, both merge after fixes. The lead's fixes are tested, not re-reviewed.
A late third review (Claude, on `30a0ad25`, in after the merge): merge after fixes. Its first point, a swing while he has to walk out, had been fixed before the merge. Its second is fixed in 246: a blow he sees fire before `soonest` (0.3 s) no longer drops its line; that was so in 14 of about 1,840 launches of all units in `_LUNGES` in live108 to live113 (`243/fast.py`), 5 of them Thugs'. Its third, a test with a Thug's line and a shot across the way out, is added; he already took the free side.
