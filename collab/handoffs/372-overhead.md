# 372: the sword Shades' overhead blow
Status: REVIEWED twice (Claude, Codex), fixes in; live check open
Owner: Claude (subagent)
## Goal
The overhead blow of Elysium's sword Shades (`ShadeSwordUnit`, `ShadeSwordUnitElite`) hits him far less. It cost 218 HP in 19 hits in live135 (`runtime/analysis/readout-135/report.md`).
## Facts
- **It is no leap but a wave along the ground** (`WeaponData.lua:3072`, `:3124`; `EnemyWeapons.sjson:2342`, `:2365`; `EnemyProjectiles.sjson:4392`): 0.50 s of pose, then a box 60 long and 80 wide leaves 115 ahead of the Shade at 250 units a second, 650 a second faster each second, for 900 units; 13 HP. Chosen with him 200 to 700 away (elite 300 to 600).
- **The line is fixed when the pose starts.** The data say `AITrackTargetDuringCharge`, but in the 123 launches of live131 to live135 the drawn facing from 0.4 s before the launch on is that of the launch, to the degree. So he can know the line half a second before.
- **The elite sends a second wave the other way** from the same point, 115 ahead of it, back through itself: 61 of 61 turned by 180 degrees, ending a median of 806 from the Shade (the first 1,002).
- **The recorded hits fit**: 45 of the 46 lie within 75 of the line, at the time the wave is there. The 46th (live134, 1698.78) came 0.2 s after another hit by the same blow. Pose and launch were in `obs` in all 123.
- Hits of launches: live131 1 of 6, live132 7 of 19, live133 6 of 19, live134 12 of 29, live135 19 of 50; together 45 of 123 (0.37).
- **Why it hit**: no rule knew this pose. 232 and 260 are about the other attack (`ShadeSword_PreAttack`); only the dodge of a Chariot's ram looked at the overhead one. He stood, swung or walked along the line, and from 400 away on the wave comes 0.5 to 1 s after the pose is gone.
- **361 did not make it worse**: 0.41 hits a launch in live134 before it, 0.38 in live135 with it. The HP rose with the launches (29 to 50).
## The change (`agent/policy/heuristic.py`)
- The blow joins the shield Shades' slam (242) in `_LUNGES`: the same `_SlamZone`, off the line until the wave has passed, a dash only when he can no longer walk off. The numbers of a wave are now a `_Wave` of the lunge, no longer constants of the slam; the slam's values are the same.
- `barrel`: both waves count from the point 115 ahead of the Shade.
- `patient`: the line does not matter while he could still end a swing and walk off it in time. Without it the rule cost about twice the swings and casts on live131 to live133.
- Hard rule 5: only the drawn pose, facing and place, and a launch he saw. A Shade out of the picture gives no line.
- The super elite's four waves (Hades' room) stay without a rule (286).
## Verification
- **What-if** (`runtime/analysis/372/sim.py`): from the pose on, his place is played on from the policy's own actions, all else as recorded. No walls, rough roots, no hits by other attacks; the old policy is hit more often in it (0.52) than in the game (0.37), so read it as old against new, not as HP. "Other" are waves of other launches in the same time.

| | Launches | Hit, old to new | Other, old to new | Swings | Casts | Dashes | Looks inside another drawn danger |
|---|---|---|---|---|---|---|---|
| live131 to live133 (found on) | 44 | 23 to 6 | 3 to 1 | 92 to 72 | 54 to 46 | 13 to 13 | 17 to 16 |
| live134, live135 (checked on) | 79 | 41 to 4 | 11 to 2 | 152 to 123 | 127 to 90 | 39 to 35 | 63 to 62 |

  So in this model it costs about 0.8 swings and casts a launch and no dashes (in the reviewer's replay of the recorded looks the dashes rise from 34 to 83, because there he never gets off the line he is told to leave). Of five of the remaining hits looked at, four were by Shades out of the picture at the pose or the launch, which he may not know; in the fifth he cast on the line, which roots him in the model.
- **Replay on the same looks** (`replay.py`, `cmp.py`): 664 of 17,278 decisions differ in the five sessions' visits with a sword Shade; none of 9,503 in live134's boss rooms. 625 have such a line at that moment; the other 39 come after one (a strafe that goes on the other way round). In 28 the Shade had left the picture after a launch he saw. Median decision 0.3 ms, 99th percentile 3 to 18 ms by session, as before.
- **Tests**: six new in `tests/test_sword_shades.py`. Of the 29 cases with "overhead" in the name 28 fail on the old code; the other is a guard (a pose out of the picture changes nothing). Eleven files on Elysium's enemies: 465 passed. Pyflakes clean on the changed files. The full suite was not run.
## Review (Claude session) and the lead's fixes
- Fixed: beside the line, with only his way on closed, safe casts were dropped too. In the reviewer's model (live133, live134; 48 launches) casts go from 54 to 81 and the hits stay at 4 of 48.
- Tried and left out: letting a hold beside the line give way to the walk across an arrow's line. In the reviewer's 15 cases the arrow hit 6 times with it and 5 without.
- Tests now pin the wave's speed, gain, launch point, start and end.
- Open, low: two Shades whose lines are 30 degrees apart can still catch him between them.
## Review (Codex) and the lead's fixes
- A cast beside one Shade's closed line could stand on the line of a second whose wave the swing's budget had left out: `_cast_crossed` now counts a cast's whole root (0.62 s) and the walk; on the ordinary path such a cast is dropped if no dash is ready to end it.
- The elite's second wave leaves 0.04 s after the first (`last`): the line is free only behind the later one.
- A pose that ended without a launch counted as a launch. Now the launch must show (`shown`; it did in all 79 of live134 and live135) and starts the wave's clock.
- The script that matches hits placed the backward wave 230 units off (`launches2.py` is right). Its counts for live134 and live135 stay 12 and 19; as 45 of all 46 hits were matched before, the base of 45 in 123 can move by one at most.
- What-if on live134 and live135 (79 launches), before to after these fixes: hits 4 to 4, swings 123 to 118, casts 127 to 125, dashes 35 to 35. Each of the four new tests fails without its fix.
- Open: one wave of live133 reached its end only 1.77 s after the launch; the rule lets go at 1.36 s.
## Live check
`runtime/analysis/372/extract.py LIVE`, then `launches2.py LIVE` (launches and hits; give rooms and the share of elites too). Base 45 hits of 123.
- After 50 launches: pass at 8 or fewer, revert at 17 or more; between them on to 100, then pass at 16 or fewer, else the lead decides.
- Guard: revert if fights with sword Shades get longer by a quarter without fewer HP lost.
## Open
- A wave slowed by Chill comes later than reckoned (5 of 123 launches were marked slow; two hits of live133 came about 90 units behind the reckoned place), so the line can be free a little too early.
- Walls stop the wave (a few ended early); the rule does not know them and can step aside for nothing.
- Inferred, not measured: what the lost swings cost in length of fights.
