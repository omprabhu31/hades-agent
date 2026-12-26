# 242: the shield Shades' slam
Status: IN REVIEW
Owner: Claude (lead)
## Finding
A shield Shade (`ShadeShieldUnit`, `ShadeShieldUnitElite`, Elysium) slams its shield down (`ShadeHunkerDown`) and sends a wave along the ground. In live101 to live113, 13 slams, 8 of them hit him, 101 HP. He dodges the drawn pose, but the wave leaves only when the pose ends and arrives 0.1 to 0.8 s later: by then he has stepped back onto its line, or swings or casts on it.
## Facts
- The pose `ShadeShield_PreSlam` is drawn for 0.37 s, then the wave leaves 115 units ahead, at 300 units a second and 1,450 a second faster each second, for 1 s; its box is 120 long and 160 wide (EnemyProjectiles.sjson). By that it is 300 units out after 0.3 s and 600 after 0.6 s; the recorded hits came at such times.
- The elite sends three, 17 degrees apart, a little flatter across the screen.
- The shield keeps its facing for 0.3 s and more. In 2 of 14 recorded poses it turned after 0.9 s and slammed 0.3 s after that: a wind-up begun anew, as in 241. That it stands in the pose for up to 1.7 s is the same thing or a slam at nobody.
## The change (`agent/policy/heuristic.py`)
Both units join the lanes of 201, 225 and 241 (`_LUNGES`) with a line that runs 1,200 units out:
- `wave=True`: the time left is that of the pose and the wave's way to him. Behind the wave's tail the line is free again, so he goes back in while it runs on.
- `ways`: the elite's fan is five lines from -17 to 17 degrees, so all between the three waves counts.
- `_SlamZone`: a dash may end behind where the wave's tail will be once the dash is over. So he dashes through the wave when he can no longer walk out of its line.
Nothing changes for units without a wave.
## Checks
- Model (`runtime/analysis/242/sim.py`, open floor, no other enemies, 15% of the wind-ups begun anew; not evidence of play), 60 fights each, against 241:

| Shades | Decision | Hits a fight | Time |
|---|---|---|---|
| 1 | 0.105 s | 0.92 to 0.00 | 2.5 to 2.6 s |
| 1 | 0.15 s | 1.00 to 0.02 | 2.9 to 2.7 s |
| 2 | 0.105 s | 1.55 to 0.15 | 4.3 to 4.6 s |
| 2 | 0.15 s | 1.75 to 0.15 | 5.2 to 5.3 s |
| 2 elites | 0.105 s | 1.73 to 0.27 | 4.3 to 4.9 s |
| 2 elites | 0.15 s | 2.05 to 0.32 | 5.2 to 5.9 s |

- Replay against 241: 91 of 34,162 decisions of live112 and 40 of 34,581 of live113 differ, all in Elysium.
- `tests/test_shield_slam.py`; suite (241 and main merged) 1,010, 1,189, 1,135 (10 skipped, 1 xfailed) and 1,091 passed; pyflakes clean.
## Live check
20 slams with him within 900 (`runtime/analysis/242/slam.py`; base 8 hits in 13): pass at 0.20 or less, revert at 0.50, or if fights with them get longer by a quarter.
## Not in this change
The shield's rush (`ShadeShield_AttackCharge`), walls that stop the wave, and Shades that slam out of the picture.
