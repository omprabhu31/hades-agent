# 128: dodge the Bone Hydra
Status: READY FOR REVIEW (not run live)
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
### Measured (both fights of live082; scripts in `runtime/analysis/128/`, git-ignored)
One row per hit: `table.py`. Summary:

| Attack | Hits (fight 1, 2) | HP lost | Hero at the hit | Cue to hit | What would have cleared it |
|---|---|---|---|---|---|
| Dart | 18, 22 | 265 | 26 of 40 standing, 24 within 250 of the head | 0 to 0.1 s in melee, about 1 to 2 s from afar | Standing closer, or a dash across the dart |
| Slam (Touchdown) | 8, 5 | 204 | 12 of 13 within 160 of a head | 0.54 to 0.70 s | A dash north or south on the fire cue |
| Roar | 0, 12 | 118 | 358 to 1128 away | 1.2 to 2.5 s | A walk of about 230 units sideways |
| Lava spit and puddle | 29, 5 | 90 | often walking | - | Not handled: no decal or puddle in the observations |
| Lunge, snap | 2, 0 | 21 | - | - | Not handled: two hits |

- Darts start 150 units out from the head (`BarrelLength = 150`). With the hero standing 33 to 55 units from it, 0 of 15 hit; standing at 97, 150 and 213 to 215, 4 of 5, 5 of 5 and 7 of 10 did.
- A homing model (speed 550, 90 degrees/s, contact 45 units) on the recorded hero track explains 33 of the 40 dart hits, most to the frame, and predicts 11 that did not happen. The unexplained ones are nearly all point-blank.
- The main head's slam fires from idle. A fire cue with no dart or lunge pose before it and no fire in the second before was a slam in all 17 cases. One dart volley whose pose was not logged would also be read as a slam. The head then hops 3 to 300 units, so the blast centre follows the drawn head until it lands.
- The Wavemaker alternates Roar and bite (18 Roars, 16 bites), so its otherwise identical fire cues can be told apart. Side heads never show a wind-up pose in the log.
- In 3 slams the hero stood inside the blast and lost nothing; I did not find out why.

### Changed
`agent/policy/heuristic.py`, active only in `B_Boss` rooms and only from `obs`:
- `_hydra_threats`: the slam blast and the Roar's lanes join the existing ranged threats.
- `_hydra_hug`: within 350 units of the main head, stand against it (55 units) while it fires darts, and keep swinging at a target in reach.
- `_hydra_dart_dash` and `_fly_hydra_darts`: follow darts fired from range from their fire cue, and dash across the nearest 0.3 s before it arrives.
- `tests/test_hydra.py`: six tests. `mod/AgentBridge.lua` is unchanged.

### Modelled saving
`closed.py` replays the recorded heads and cues while the hero moves by the policy's own actions. Both fights together, 3 seeds, mean and standard deviation, darts, slams and Roars only:

| Code | HP lost | Darts | Slams | Roars | Swings at a head that can be hurt |
|---|---|---|---|---|---|
| integration (127) | 627 +- 18 | 66 | 4 | 9 | 335 |
| 128 | 180 +- 11 | 20 | 1 | 2 | 270 |
| 128 without the dart dash | 447 +- 16 | 55 | 1 | 4 | 292 |
| 128 without the blast and lanes | 325 +- 5 | 23 | 4 | 9 | 309 |
| 128 without standing close | 296 +- 48 | 32 | 1 | 5 | 264 |

With the hero put back at his recorded position before each slam: 678 +- 25 to 210 +- 10 HP, slams 4 to 1, swings 313 to 250.

Cost: 19 to 20% fewer swings, 21% less time within 240 units of a side head, and 47 dashes instead of 11.

Limits:
- It is a model, not a won fight. Heads do not react, side heads never die, and spit, puddles, lunges and bites are left out (111 HP in the log).
- The dart model is the one the policy uses, so the dart saving is optimistic. The model also hits more often than the game did (66 of 78 darts against 40 of 79), so read the ratio and not the HP.
- The 0.25 s of dash immunity and the Roar's hit box are assumptions from the game data, not measured here.

### Checks
- `pytest` on `test_hydra.py`, `test_witch_press.py`, `test_policy_heuristic.py`, `test_asphodel_telegraphs.py`: 309 passed. The full suite was not run because the game was running.
- `pyflakes scripts agent tests/test_hydra.py`: clean.
- Replay digests equal to integration: A_Combat (4000 decisions, 11 rooms), A_Boss (2998, 2 rooms), B_Combat (4000, 2 rooms).

### Open
- Live check, full test suite and a second reviewer.
- A Slammer's slam (16 HP once) looks like its bite, which came 17 times. Exporting the drawn `EnemyHydraSlamCharge` pose would separate them.
- Spit and puddles (90 HP) need the drawn warning decal or puddle in the observations.
- If live swings fall too far, the blast and lanes cost about 39 of the 65 lost swings.
