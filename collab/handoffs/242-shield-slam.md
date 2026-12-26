# 242: the shield Shades' slam
Status: DONE (live check open)
Owner: Claude (lead)
## Finding
A shield Shade (`ShadeShieldUnit`, `ShadeShieldUnitElite`, Elysium) slams its shield down (`ShadeHunkerDown`) and sends a wave along the ground. In live101 to live113, 15 wind-ups, 9 hits, 110 HP (live105, live112, live113). He dodges the drawn pose, but the wave leaves only when the pose ends and arrives 0.1 to 0.8 s later: by then he has stepped back onto its line, or swings or casts on it.
## Facts
- The pose `ShadeShield_PreSlam` is drawn for 0.35 to 0.37 s, then the wave leaves 115 units ahead, at 300 units a second and 1,450 a second faster each second, for 1 s; its box is 120 long and 160 wide (EnemyProjectiles.sjson). By that it is 300 units out after 0.3 s and 600 after 0.6 s; the recorded hits came at such times.
- The elite sends three, 17 degrees apart, laid out on the foreshortened floor (`ProjectileAngleOffsetScaleY = 0.5`), the middle one too: with the shield facing 68.5 degrees they go to 32, 52 and 81. In live112 two of them ended at about 35 and 53 (Grok).
- The shield keeps its facing in the short poses. In 2 of 15 it turned after 0.9 s and slammed 0.3 s after that: a wind-up begun anew, as in 241. In the three long poses (1.2 to 1.7 s) the Shade walked 127 to 383 units, its facing almost the same.
## The change (`agent/policy/heuristic.py`)
Both units join the lanes of 201, 225 and 241 (`_LUNGES`) with a line that runs 1,200 units out:
- `wave=True`: the time left is that of the pose and the wave's way to him. Behind the wave's tail the line is free again, so he goes back in while it runs on.
- `ways`: the elite's fan is five lines from -17 to 17 degrees on the foreshortened floor, so all between the three waves counts.
- The line goes along with a Shade that walks in its pose.
- He does not begin a swing on the line when the wave is too near to walk off after it.
- A ballista's dodge may take a step that begins on the slam's line and gets off it before the wave is there, or well nearer to its edge with 0.16 s to spare for a dash; before, it refused every step there.
- Hard rule 5: if the Shade leaves the picture before he saw its pose end, there is no wave, also when the pose's time was already over; after a slam that he saw, the wave is followed by its own motion.
- `_SlamZone`: a dash may end behind where the wave's tail will be once the dash is over. So he dashes through the wave when he can no longer walk out of its line.
Nothing changes for units without a wave.
## Checks
- Model (`runtime/analysis/242/sim.py`, open floor, no other enemies, 15% of the wind-ups begun anew; not evidence of play), 60 fights each, against 241:

| Shades | Decision | Hits a fight | Time |
|---|---|---|---|
| 1 | 0.105 s | 0.92 to 0.00 | 2.5 to 2.6 s |
| 1 | 0.15 s | 1.00 to 0.02 | 2.9 to 2.8 s |
| 2 | 0.105 s | 1.55 to 0.15 | 4.3 to 4.7 s |
| 2 | 0.15 s | 1.75 to 0.14 | 5.2 to 5.4 s |
| 2 elites | 0.105 s | 1.63 to 0.24 | 4.3 to 4.7 s |
| 2 elites | 0.15 s | 2.02 to 0.37 | 5.2 to 5.3 s |

  The model has no walls (which stop the wave), no other enemies and no second attack after the slam, so the game will be harsher.
- The nine recorded hits, replayed on the old path (`242/hits.py`): before, he stood, swung or walked back onto the line in the last 0.5 s of each; now he walks or dashes off it in eight. In live112 at 3286.0 he idles in the last 0.14 s, his dash just spent, a sword Shade 98 units off.
- Replay against main with 240 and 243: 90 of 34,162 decisions of live112 and 32 of 34,581 of live113 differ, all in Elysium.
- `tests/test_shield_slam.py`; suite on the merge with 240 and 243: 1,031; 1,243; 1,123; 1,244 passed (10 skipped, 1 xfailed); pyflakes clean.
## Live check
20 slams with him within 900 (`runtime/analysis/242/slam.py`; base 9 hits in 15 wind-ups, each with him within 900): pass at 0.20 or less, revert at 0.50, or if fights with them get longer by a quarter.
## Not in this change
The shield's rush (`ShadeShield_AttackCharge`), walls that stop the wave, and Shades that slam out of the picture.
## Reviews
- `ff622a30`: Grok and Codex, merge after fixes. `cc5bfa04`: Grok and Antigravity (Codex was out of usage), merge after fixes.
- Fixed since by the lead, tested, not re-reviewed: a wave needs a slam that he saw (before, a Shade gone at the first decision after the pose's time still left one); `leaving` counts the way of the wave and of his own step, and no step along the line or right across it; a new slam does not take the old wave's place back; the line is 50 longer for his own size.
- Not followed: Grok read the replay of live113 at 1853.8 as a walk deeper into the line. The heading (3) is the one that gains most at each of these decisions (0.22 to 0.65 of the half width with one step); the recorded path does not follow it.
- Codex's late re-check (26 December) of the version before the merge: its two faults (a wave after a release he did not see; `leaving` from a safe place) were already fixed in main, tried again there. Its third was right: the test of a landing behind two waves never reached a dash. It must now, and he dashes clear of both. Test only, not re-reviewed.
- Open: the one elite slam on record began while the Shade was too near the top edge for its pose to count as seen, so the elite's fan has not met real data.
