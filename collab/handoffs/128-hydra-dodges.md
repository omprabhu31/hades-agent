# 128: dodge the Bone Hydra
Status: IN PROGRESS
Owner: Claude subagent
## Goal
The hero loses clearly less health to the Hydra's attacks while still hitting it, so that the fight can be won with about 200 HP and the Death Defiances.
## Context
- Two fights so far, both lost: log `live082` (git-ignored, `runtime/logs/live082.jsonl` in the main checkout), run `live082b`, room B_Boss01, depth 24, about 80 and 96 s. Both were on the code before 127.
- Damage, fight 1 and fight 2: HydraDart 126 and 146 (18 to 21 hits of 7), HydraTouchdown (the slam) 112 plus 16 from a Slammer side head, and 80; HydraRoar from a Wavemaker side head 0 and 132; HydraLavaSpit 84 and 6; HydraLunge 16 and 0.
- Game data (`WeaponData.lua`, `EnemyProjectiles.sjson`):
  - HydraDart: pre-attack pose `EnemyHydraRangedPreAttack`, then 5 volleys 0.6 s apart from pose `EnemyHydraRangedFire`; homing, speed 550, range 1600, life 2.9 s.
  - HydraSlam: no wind-up pose (idle), then `EnemyHydraSlamCharge` for 0.5 s, then a blast of radius 510 by 0.55 (280 units up and down) round the head. Used when the hero is within 600.
  - HydraLunge: pose `EnemyHydraLungePreAttack` 1.5 s, reach about 400, only beyond 350 units.
  - HydraRoar (Wavemaker): pose `EnemyHydraRoarPreAttack` 1.1 s, then a ring or fan of slow shots (speed 300, accelerating) for up to 8.5 s; check the count and spacing in `EnemyWeapons.sjson`.
  - HydraLavaSpit (Lavamaker): pose `EnemyHydraRangedPreAttack` 1.0 s, 3 or 4 lobs, radius 200 by 0.75, with a drawn warning decal and a magma pool afterwards.
- Handoff 127 (merged) makes side heads the target while they live.
- Pose names reach the policy as `enemy["windup"]` from `mod/AgentBridge.lua`; `firedAgo` is the generic fire cue. Shots in flight are not in the observations.
## Scope
`agent/policy/heuristic.py`, new tests in `tests/test_hydra.py`, this file's Report. `mod/AgentBridge.lua` only if a drawn pose is missing from the wind-up list (for example `EnemyHydraSlamCharge`): read-only, visible poses only. Nothing else.
## Acceptance criteria
- First measure, from the log, for each hit: attack, distance, time since the cue, what the hero was doing, and whether a dash or a step would have cleared it. Put the table in the Report.
- Then the smallest set of changes that the measurement supports. State the modelled saving in HP, with the method, and what it does not show.
- Hero output: attack time on a head must not fall much in replay. Endless dodging is the failure seen with elite Witches (handoff 124) and skulls (handoff 125).
- Decisions outside B_Boss rooms are unchanged (compare a replay digest on at least one Tartarus and one Asphodel log stretch).
- pytest for the touched test files and pyflakes clean.
## Report
