# 358: shots that fly on through outlines on the map

Status: DONE, reviewed by a Claude session and a fresh Codex session (merge after fixes to the live check, taken); live check open

Owner: Codex

## Decision

On 30 December 2026 the user allowed gate 4 to skip a short list of named outlines checked against recorded shots. The shot still ends at every blocking wall, at its recorded death, and at the other existing end conditions. The earlier branch `fix/358-gate-4-outlines` was superseded by `fix/358-checked-outlines`.

Gate 4 now skips only `_Impassable_OvalUnitsOnly` in `ShotView._wall_check`. It uses the obstacle kind, independent of the map's general `stops_projectiles` mark. Walking, `RoomGrid.shot_stopped`, the Snakestone beam check and the other shot gates retain their existing rules.

## Discovery, live126–133

The threshold set before counting was 20 clearly passing, individually matched shots per kind, agreement with game data and an explanation for any near ending. The survey included wall polygons marked projectile-transparent in the map plus the three named exclusions. It temporarily opened those candidates in an offline copy of gate 4 to recover trajectories and repeated the replay with the original gate for comparison. The unit was one pellet per kind and visit, joined by weapon, owner, volley and fire index. A pellet with both a clear and a near crossing of one kind counts once under near. Clear passage requires a recorded death more than 60 units beyond the exit along the trajectory. For straight shots this uses the chord from the modelled muzzle to the recorded death. For homing shots it uses the estimated path only where it reaches the logged end within 80 units, so those crossings are less direct evidence. Deaths marked deflected or with ambiguous joins were excluded.

| Outline kind | Clearly past | Near the outline at death | Ending evidence and decision |
| --- | ---: | ---: | --- |
| `_Impassable_OvalUnitsOnly` | 132 | 33 | 13 callbacks named another mapped obstacle, 20 ended at range or fuse timing. Admitted. |
| `AsphodelGhost01` | 52 | 9 | Five callbacks named another mapped obstacle, four ended at range or fuse timing. Tested as a second exception and left out after the held-out comparison below. |
| `AsphodelTerrainTomb04` | 702 | 64 | 43 other mapped impacts, one near a wall, four hero hits, 13 at range or fuse timing, three unresolved. Excluded. |
| `AsphodelTorch01` | 161 | 16 | 11 other mapped impacts, one near a wall, two hero hits, two unresolved. Excluded. |
| `ChallengeSwitchBase` | 135 | 37 | 25 other mapped impacts, two near walls, nine at range or fuse timing, one unresolved. Excluded by the Trove state regardless of counts. |
| `ElysiumDestructiblePillarC` | 0 | 0 | No qualifying joins. Regenerates as a projectile blocker. Excluded. |
| `PhalanxTrap` | 0 | 0 | No qualifying joins. Its map flag comes from our assumption in handoff 272. Excluded. |
| `_Impassable_Tile64IsoUnitsOnly` | 1 | 8 | One at range or fuse timing, seven callbacks named unmapped objects. Too few clear passages. |
| `_Impassable_Triangle01_UnitsOnly` | 0 | 1 | Near a wall. Too few clear passages. |
| `_Impassable_Triangle02_UnitsOnly` | 6 | 0 | Too few clear passages. |
| `TartarusGhost01` | 7 | 0 | Too few clear passages. |
| `TartarusPillarBase07` | 0 | 1 | Hero hit. Too few clear passages. |

The oval's 132 clear passages came from 130 volleys across nine map placements. The short ending in live126 `D_Boss01` is directly explained by the callback naming `SurfaceRock04` (ID 511584). The projectile ended 10.8 units from its predicted position. In live133 `B_Combat06` the close Spreader endpoints coincide with other map obstacles or the pellets' normal range.

The installed game's `Game/Obstacles/Graybox.sjson` explicitly sets `StopsProjectiles = false` on the oval. The Lua search found no runtime change targeting that kind. The units-only tile and both triangles are also marked false in Graybox. `Game/Obstacles/Asphodel.sjson` marks the terrain tomb and torch false, and gives the ghost `ProjectilesAlwaysPenetrate = true`. `ObstacleData.lua` gives that ghost the destructible ghost behaviour. `Game/Obstacles/Tartarus.sjson` gives its ghost the same penetration flag and marks the pillar base false. The recording or validation limits in the table still apply.

`Game/Obstacles/Gameplay.sjson` starts `ChallengeSwitchBase` with `StopsProjectiles = false`. `RoomManager.lua` applies the chosen challenge's property changes to the base, and `ObstacleData.lua` makes a Trove projectile-blocking. The earlier live133 review also reported four Spreader pellets ending there. In `ObstacleData.lua`, `ElysiumDestructiblePillarC` starts false and regenerates true through `RegenerateElysiumPillar` in `RoomEvents.lua`. `Game/Units/Enemies.sjson` gives `PhalanxTrap` and its parent `Trap` no explicit projectile pass-through mark.

## Held-out replay, live134–138

The denominator is the full 410,295 snapshots from these five bridge logs. The candidate was the production wall check. The control treated each polygon previously used by gate 4 as blocking. The other gates ran identically in both arms.

| Session | Added rows | Shots with added rows |
| --- | ---: | ---: |
| live134 | 187 | 11 |
| live135 | 104 | 5 |
| live136 | 117 | 11 |
| live137 | 0 | 0 |
| live138 | 0 | 0 |
| **Total** | **408** | **27** |

All 27 shots joined to recorded deaths and had a witnessed passage beyond an oval. Two Spreader callbacks lack an owner. In each case the weapon, volley, pellet index, feasible flight time and bearing within one degree identified one candidate. The recorded impacts had different object IDs. No added row was timestamped strictly after its shot's recorded death. Five added rows share the exact bridge timestamp of a death. The events arrived after those snapshots and gate 4 removed the shots on receipt. There were zero lost rows in the paired replay.

| Weapon | Scored deaths (away from hero) | Median / p90 / maximum error |
| --- | ---: | ---: |
| `ArcherTrapWeapon` | 25 (22) | 10.8 / 39.2 / 40.0 units |
| `SpreadShotWeapon` | 2 (2) | 8.0 / 8.0 / 8.0 units |

Both error distributions are within the 40-unit median and 80-unit p90 limits of 163. Each continued-shot sample is below the 50-death target, and the Spreader is also below the 20 deaths away from the hero. This is an offline check of the extension to already checked weapon models. In live135 one ballista ended 22 and 51 units past two oval exits, with no object named in the callback. It falls inside the survey's conservative near band, but was geometrically past both outlines and gained no row. The other near ballista hit the hero.

The geometric discovery for `AsphodelGhost01` met the crossing threshold. Adding it on top of the oval yielded 148 additional held-out rows and zero additional joined hits with restored warning. The extra rows were for Spreader pellets. The combined run scored 13 gained Spreader pellets against the 50-death target of handoff 163. The ghost stays out of the production list given that limited sample and no demonstrated warning benefit.

## Value in live126–138

Counted a hit only when the changed replay restored a row before contact that the control dropped at a wall. A damage event was joined to one hero death callback of that weapon within 0.12 s. The all-zero sessions were live126–130, live133 and live136–138. These are observed hits with a newly available warning, so the logs give no estimate of actual hits avoided.

| Session | Control shot never had a row | Control shot lost its row before contact | Actual HP lost |
| --- | ---: | ---: | ---: |
| live131 | 1 | 0 | 8 |
| live132 | 3 | 0 | 60 |
| live134 | 1 | 0 | 20 |
| live135 | 0 | 1 | 20 |
| **Total** | **5** | **1** | **108** |

All six were ballistas in `C_Combat14` and gained a row at least 0.3 s before contact. The log charged 8 actual HP for the live131 hit. The effect is concentrated in one room, with six restored warnings in 13 sessions.

## Live check (changed after the first review)

- Revert on any row that is confirmed after its shot's logged death.
- Position: 50 deaths of ballista bolts that went on past an oval, 20 of them away from the hero: median error at most 40 units and 90th percentile at most 80.
- Ten such bolts looked up in the clips: at least nine drawn within 100 units of the estimate (as 163 asks).
- Every other weapon with rows past an oval is counted apart (Spreader pellets had two such shots in the held-out sessions). A pass of the ballista bolts passes no other weapon. Its marks are the same: the position marks at 50 such deaths, and until then it is open, reverted on a row confirmed after the logged death. A weapon that fails is taken out of the exception alone.
- A shot whose death is not matched, or whose end is not resolved, counts as pending, neither for nor against. Where a row and the death have the same time, the order of the snapshots decides.
- Observed only, no verdict: HP lost to a ballista bolt whose path crosses an oval, for each visit to `C_Combat14` with a launch (base: six hits, 108 HP, in ten visits, which took 13 sessions). Twenty visits would take about 26 sessions, and unchanged code would reach the first draft's revert mark about half the time.

## How far the evidence goes

115 of the 132 clear passages and 25 of the 27 held-out shots come from the same two ballistas in `C_Combat14`; the others are in `B_Combat01` and `B_Combat22`. The held-out sessions are new, the places are not. The maps hold 392 ovals in 29 rooms: for most of them "never" rests on the game's data alone.

## Verification and artefacts

`tests/test_shot_view.py` covers passing the oval, stopping at the next wall or logged death, and stopping at each named exclusion even if the map marks it projectile-transparent. Removing the oval exception failed its two cases. Adding the excluded kinds failed all four exclusion cases. `pytest -q tests/test_shot_view.py` passed 191 tests, and `pyflakes agent/env/shot_view.py tests/test_shot_view.py` and `git diff --check` passed. The live-session brief limited verification to focused commands.

Scripts and outputs are local under `runtime/analysis/358/`. `cut.py` saved the replay fields from each live126–138 bridge log in one resumable pass. `replay.py` produced the per-visit survey and paired replays, `audit_near.py` resolved impact IDs, `audit_table.py` aggregated the discovery counts, `summary.py` tallied rows and error, and `details.py` reproduced the hit ledger. Each replay used the analysis lock and low process priority. No maps were rebuilt.
