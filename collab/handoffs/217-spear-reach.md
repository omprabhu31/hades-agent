# 217: the hoplite spears reach farther than he thinks
Status: DONE (merged 2026-12-25; live check open)
Owner: Claude (lead)
## Goal
Fewer hits from Elysium's hoplite spears (`PhalanxTrap`), the costliest attack in its ordinary rooms: 26 hits, 310 HP in six sessions (live100, 101, 105, 107, 108, 110).
## Evidence (`runtime/analysis/217/`)
- `phalanx.py`: before all 26 hits the pre-attack pose was drawn for 0.45 s or more and he did step away. At about 200 units he took himself to be clear, turned back towards the fight, and was hit.
- `reach.py`: in the statue's frame the hits lie 35 to 254 along and up to 72 to the side. Of the strikes with him 260 to 330 along and within 100 to the side, 0 of 9 hit. 141 used 200 and 54.
- The game files agree: `BarrelLength` 50 and `Range` 150 give the spear's centre 200; its box is 32 longer and 54 to each side (`EnemyProjectiles.sjson:7941`), and he is hit by his own edge.
## Change (`agent/policy/heuristic.py`)
- While the pose is drawn and for 0.15 s after the shot, the spear covers 0 to 260 along and 80 to the side. After that the old, smaller zone holds, so the fight goes on.
- `_spear_exit` weighs all eight headings against every live spear, walls, pits, traps, rams, drawn shots and armed ballistas, and walks the one that is soonest clear. He dashes only if no walk is clear before the strike (0.5 s after the pose starts). Only if nothing is clear does he accept a ram or a shot.
- `_keep_off_spears`, late in `act`: an ordinary step or a route step from safe ground may not end back under a drawn strike; it is turned, else held. A dodge from a melee wind-up is turned if it can be and never held. Emergencies go first.
- On the one decision between the end of the pose and the first `firedAgo`, the strike still counts (0.15 s at most).
- Inputs are the same drawn pose, facing and position as before.
## Verification
- `loop.py`, closed loop from 0.7 s before each strike near him (54 strikes; the policy moves him, everything else keeps its recorded path): 19 strikes hit him with the old code, 2 with the new. Dashes 18 and 19, swings 37 and 38. In both remaining hits (live105, C_Combat03) another dodge goes first: a flame wheel's blast, and a melee wind-up with no clear turn. On his recorded path the model agrees with the log on 51 of 54. The rows of other enemies' shots are left out after the first step, and nothing reacts to him.
- `tests/test_elysium_traps.py`; `test_spear_covers_the_band_past_150` had fixed the old reach (250 is safe) and now has the measured one.
- Antigravity's stricter loop (`review-antigravity/fair_loop_cal.py`: a delayed start, dash invulnerability, other shots kept): 19 hits with the old code, 4 now, 1 with the first version; swings 37, 31, 28. Counted with the widest possible body: 24, 7, 4.
- Antigravity's audit over the 20,223 logged Elysium decisions, old code, first version, now: steps into a wall 0, 13, 0; into another statue's reach 17, 24, 12; swings 2,705, 2,690, 2,696.
## Live check
10 visits with strikes near him: pass at 0.15 hits a strike or less (base 24 of 54 events), revert at 0.40.
## Reviews
- Codex (on e7a3122a): merge after fixes. High: only the nearest spear was weighed; the 55 extra units pre-empted the ram, ballista and melee dodges and ignored walls and pits; the time left was not used on the heading really taken. Medium: the tests missed dashes, late tells, facings, several spears and blocked exits. All four led to the rework above.
- Antigravity (on e7a3122a): merge after fixes. High: walks into walls. Medium: only one statue of a cluster weighed; tests let 10 of 13 broken variants pass; the reach may be 6 units short by the game's shapes (left at 260: the farthest hit was at 256, and 267 and 269 missed). Fixed in the same rework, which goes to two fresh reviews.
- Antigravity (on e6d22bce, the rework): merge after fixes. High: the guard ran after the other late guards and turned steps without checking bombs and blasts; it took any wind-up for a dodge; the escape took a walk that was too slow rather than dash through another attack. Medium: too long a walk allowed just after the shot; short exits beside a wall refused. Low: running on into the next spear, bolts at one landing only, traps without an id. All fixed: the guard now runs first and the others have the last word. After it, 3 of 54 strikes hit in `loop.py` and 4 in the stricter loop; swings 38 and 30; steps into another statue's reach 9. Tests added.
- Codex (on e6d22bce): merge after fixes. High: the guard could turn him onto an armed ballista's line, and hold a melee dodge made from more than 350 away. Medium: the last fallback walked into walls; a step across the corner of the reach was missed; a statue going off screen counted as a strike; tests let the wall, pit, ram and ballista checks be removed. All fixed and tested, not re-reviewed. (Removing the pit check alone still passes: the terrain check covers pits too.)
- Final numbers, 54 replayed strikes: `loop.py` 19 hits before, 3 now (dashes 18 and 19, swings 37 and 38); the stricter loop 19 and 5 (swings 37 and 30), counted with the widest body 24 and 8. Audit over 20,223 decisions: swings 2,705 and 2,696, steps into another statue's reach 17 and 9; 6 exits end beside a wall, which are short walks measured by the audit at a full 105.
