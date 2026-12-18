# 145: stay across the elite Witch volley until its last bolt has passed
Status: DONE (offline; live check pending)
Owner: Claude subagent (Opus 5.5)
## Goal
Elite Witch bolts (`LightRangedElite` / `LightRangedWeaponElite`) stop draining Tartarus runs. The hero answers the drawn charge for the whole three-bolt volley, does not walk the line in towards a charging elite Witch, and keeps swinging.
## Context
Task 144 (`runtime/analysis/144/report.md`): 448 HP over live084-088, 407 of it in live087 and live088, and the live088 death (`A_Combat13`, 162 of the 215 HP taken there were elite Witch bolts). 76 of 97 hits came within 1.5 s of `EnemyWretchCasterAttackCharge`, and on 48 of them the hero was holding still during the 1.5 s Witch press from 124.
## Scope
`agent/policy/heuristic.py`, `tests/test_witch_volley.py`, `tests/offline_witch_volley_replay.py`, this file. The game was not touched.
## Acceptance criteria
Open-loop replay on live084-088: 0 changed decisions outside rooms with Wretch casters, counts inside them, swings old vs new, longest no-swing stretch. Tests for the new behaviour. Full suite and pyflakes clean.
## Report

### Game data (Steam Content folder, read only)
- `Scripts/EnemyData.lua` `LightRangedElite`: `PreAttackDuration = 0.25`, `AIFireTicksMin/Max = 3`, `AIFireTicksCooldown = 0.15`, `PostAttackDuration = 0.50`. The pose is `EnemyWretchCasterAttackCharge` (from `LightRanged`/`BaseCaster`), `AITrackTargetDuringCharge = false`.
- `Game/Weapons/EnemyWeapons.sjson` `LightRangedWeaponElite`: inherits `LightRangedWeapon` (`AutoLock = true`, `BarrelLength = 55`, one projectile) and adds `Spread = 20`.
- `Game/Projectiles/EnemyProjectiles.sjson` `LightRangedWeapon`: `Speed = 570`, `Range = 1200`, 5 damage, vertices at ±24 sideways.
- `Scripts/EnemyAI.lua` (fire loop near line 2397): each tick calls `FireWeaponFromUnit` with the target as `DestinationId`, then waits the cooldown. So every bolt is aimed at where the hero is when it is fired. A hero who stands still or walks along the line is hit by the later bolts even after stepping out of the first bolt's line.

Volley: the charge is drawn at t = 0, the bolts leave at 0.25, 0.40 and 0.55 s, and each reaches the hero (distance - 55) / 570 s later.

### Change
`_note_witch_volley` (called from `_ranged_threats` for each elite Witch) starts a volley when the charge pose is drawn and records any release (`firedAgo` reset) seen during it. `_volley_lines` keeps a Witch active until max(charge + 0.55, last release) + flight + 0.1 s. `_witch_volley_step` post-processes the final combat action (after the Alecto saw walk):

- Swings, specials, casts and dashes are not touched.
- A walk that already crosses every active line by enough is not touched.
- A hold becomes a step across the lines. A walk along a line turns to the nearest heading that crosses all of them and is never turned backwards.
- "Enough" is computed from the speeds. A bolt aimed at where the hero stood misses once the hero has moved 47.5 units sideways (bolt half-width 27.5 plus hero radius 20). Even walking straight in at 540 units per second, a bolt takes (d - 55) / (570 + 540) s to arrive. So the sideways share of the step must be at least 47.5 × 1110 / (540 × (d - 55)): 0.5 at 300 units, 0.19 at 700 units, capped at 0.89 (a diagonal against a vertical line) closer than about 190 units. A distant Witch still allows a diagonal approach.
- Candidate headings pass the same wall, pit, trap, beam-fuse, lava, stall and ranged-guard checks as the Alecto saw walk. The step keeps one side of the line for the rest of the volley. If no heading is clear, the action is kept.
- Only a drawn charge starts a volley. A release with no charge seen is left to the existing bolt-lane guard, which three existing tests rely on.
- `witch_volley_steps` (default on) exists only so the replay can build its baseline. The regular Witch (`LightRanged`) is not affected. Its one bolt follows a 0.5 s charge that the existing line dodge already covers, and 144's regular-Witch numbers (160 HP over 5 runs, none in the deaths) do not show the multi-bolt pattern.

### Open-loop replay
`tests/offline_witch_volley_replay.py`, outputs in `runtime/analysis/145/liveNNN.{out,json}`. At each logged action frame, the bridge observation of that frame (the policy view: obs plus drawn lightning) goes to two policies that are reset on every room visit, with stall inference off: baseline (`witch_volley_steps = False`) and new. Both are given the recorded action. `info.heroDamage` is used only as a label, to count how many elite Witch hits had a changed decision in the 1.2 s before them.

| Run | Rooms | Decisions | Changed | Swings old / new | Elite Witch hits | Hits with a change in the 1.2 s before |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| live084 | no casters | 18,785 | 0 | 1,507 / 1,507 | 0 | 0 |
| live084 | regular Witch | 2,387 | 0 | 225 / 225 | 0 | 0 |
| live084 | elite Witch | 312 | 26 | 31 / 31 | 8 | 4 |
| live085b | no casters | 9,510 | 0 | 700 / 700 | 0 | 0 |
| live085b | regular Witch | 3,470 | 0 | 322 / 322 | 0 | 0 |
| live085b | elite Witch | 346 | 0 | 25 / 25 | 0 | 0 |
| live086 | no casters | 11,783 | 0 | 964 / 964 | 0 | 0 |
| live086 | regular Witch | 300 | 0 | 30 / 30 | 0 | 0 |
| live086 | elite Witch | 231 | 9 | 16 / 16 | 3 | 2 |
| live087 | no casters | 10,998 | 0 | 1,084 / 1,084 | 0 | 0 |
| live087 | regular Witch | 3,527 | 0 | 292 / 292 | 0 | 0 |
| live087 | elite Witch | 656 | 154 | 67 / 67 | 33 | 24 |
| live088 | no casters | 4,653 | 0 | 368 / 368 | 0 | 0 |
| live088 | regular Witch | 914 | 0 | 86 / 86 | 0 | 0 |
| live088 | elite Witch | 2,055 | 311 | 158 / 158 | 53 | 36 |

In total, 0 of 66,327 decisions changed outside elite Witch rooms, and 500 of 3,600 changed inside them: 174 holds became steps and 326 walks were turned. 66 of the 97 elite Witch hits (the same 97 that 144 counted) had a changed decision in the 1.2 s before them. Swings and the longest no-swing stretch per room are identical, because no swing is ever replaced. Per room, from the `.out` files:

| Run | Room | Changed / decisions | Holds to steps | Turns | Longest no-swing (s), old = new |
| --- | --- | --- | ---: | ---: | ---: |
| live084 | A_Combat10 | 26 / 312 | 18 | 8 | 4.94 |
| live086 | A_Combat09 | 9 / 231 | 6 | 3 | 4.58 |
| live087 | A_Combat13 | 78 / 334 | 34 | 44 | 3.31 |
| live087 | A_Combat06 | 76 / 322 | 18 | 58 | 4.75 |
| live088 | A_Combat20 | 87 / 453 | 12 | 75 | 10.69 |
| live088 | A_Combat13 (death room) | 163 / 546 | 57 | 106 | 5.73 |
| live088 | A_Combat15 | 39 / 410 | 19 | 20 | 6.28 |
| live088 | A_Combat19 | 3 / 178 | 2 | 1 | 9.85 |
| live088 | A_Combat17 | 19 / 468 | 8 | 11 | 9.89 |
| live085b | A_Combat19 | 0 / 346 | 0 | 0 | 5.67 |

### Tests
`tests/test_witch_volley.py` (19 tests). They cover: hold to step, and turning a walk at or away from the Witch without ever turning backwards; a crossing walk is kept; swings, casts and dashes are kept; the window lasts past the pose until the last bolt has passed, and a late release extends it; a release with no charge seen is not a volley; the distance-scaled requirement; out of reach; the regular Witch is unaffected; the switch; the side is kept; a room change resets it; and a full `act()` press that walked the line in before the change (baseline asserted too) and now walks across it while still closing in by more than 150 units in 6 decisions.

Commands, all run:
- `/opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent tests/offline_witch_volley_replay.py tests/test_witch_volley.py`: clean.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2083 passed, 23 skipped.

### Open
- The replay is open loop: the recorded positions do not move. It shows where the policy now decides differently, not HP saved. Only a live run can show whether elite Witch HP per room falls (live087 and live088 are the comparison).
- A hold within attack range between swings (`attack_cooldown_steps = 5`) can now be a step across the line. At close range only a step straight across qualifies, which roughly keeps the distance, but the next swing may need a re-approach. Swings per room should be checked live against live087 and live088.
- 31 of the 97 hits had no changed decision before them. These are swings, dashes or dodges, or walks that already crossed by the computed share. The 20° random spread is not modelled.
- Bolts from a Witch that dies or leaves the target list mid-volley are not followed by this step. The existing lane guard still covers released bolts.
