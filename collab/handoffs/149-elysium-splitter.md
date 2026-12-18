# 149 Elysium Splitter avoidance

Status: implemented and replayed offline
Branch: fix/149-elysium-splitter, based on fetched origin/main at 6374483

## Evidence

Task 144 item 3 attributes 304 HP over 68 hits to Splitters in live085b, live086 and live087. Streaming the damage ledger reproduced the total. Live089 adds 100 HP over 16 regular Splitter hits. The streamed live092 prefix reached Tartarus and contained no Splitters. Damage rows use HP actually lost and are counted once per room visit, preserving simultaneous copies. The ledger labels the source weapon for the orb and its shards. The late hit cluster in Task 144 is consistent with a burst and shard travel. These logs lack the observed pop sites.

| Source in Steam Hades Content | Relevant settings |
| --- | --- |
| Scripts/EnemyData.lua:1981,2059 | SplitShotUnit and SplitShotUnitElite draw EnemyWretchCasterAttackCharge_SplitShot during a 0.5 s charge. They fire SplitShotWeapon and SplitShotWeaponElite respectively. |
| Game/Weapons/EnemyWeapons.sjson:1506,1528 | Both weapons launch the same orb from a 55-unit barrel. Regular shoots one. Elite shoots three with 30 degrees between adjacent shots. |
| Game/Projectiles/EnemyProjectiles.sjson:2809 | Straight drawn orb at 570 units/s, range 1,200, damage 10. It checks unit and obstacle impacts and bursts on projectile death, including at the 2.1 s fuse. The graphic flashes for the last 0.5 s and the visible break spawns ten evenly spaced shards. The launch has no fixed ground target or separate landing decal in this definition. |
| Game/Projectiles/EnemyProjectiles.sjson:2756 | Drawn straight shards with a 0.2 s start delay, speed 570, range 1,200 and damage 5. The burst scales shard velocity in Y by 0.65. |

## Implementation

- The existing heuristic's dedicated splitter state concerns the Tartarus Doomstone. The Elysium SplitShotUnit family previously had no orb or burst handling. Task 141 handles other Elysium hazards.
- The bridge reports launch bearing and actual burst position as brief obs.splitShotEvents cues. It checks the combat view and the conservative hero-relative screen inset used by 141/146, both at the event and when exporting it. A launch also requires a drawn caster. A pop can be seen after the caster dies or without a previously seen launch. Launch and pop cues carry no attacker ID. The queue is room-scoped and lives under the existing save-ignored AgentBridge table.
- The policy estimates flight from the visible launch and clips it at a known aligned wall or the fuse. A visible early impact corrects the nearest plausible flight by position and timing. An unmatched burst still triggers avoidance. The last part of the drawn charge covers point-blank releases. The walk checks the moving orb, burst centre and near part of the expanding elliptical shard front. The shard check is bounded because the gaps widen and individual bearings are unavailable. A safe rooted swing remains available. Walking takes priority when it improves clearance from an unsafe hold or step.
- Existing reflexes, dashes and emergency movement retain priority. Replacement steps honour the active spawn headings and use the trap skirt’s full guard distance. They also check ranged vetoes, lava, walls, pits and fuses. The 145 Witch pass stays in place and the 146 Brimstone pass still has the final say.

## Open-loop replay

Streamed one bridge line at a time and compared matched input frames against both versions of the same policy. Both saw the recorded positions and received the recorded action feedback. The old logs predate the bridge change, so nearby launches were reconstructed from visible firedAgo and caster facing at the first nearby action sample, which can lag the actual launch by up to 0.25 s. The log replay estimates pops from flight and known walls. Lua and policy tests exercise observed pops, including early impact. Damage rows only supplied the HP and hit counts.

| Run | Splitter visits | Decisions in those visits | Changed | Swings old to new | Longest time without a swing old to new | Labelled HP / hits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live085b | 1 | 415 | 14 | 46 to 50 | 4.07 to 4.16 s | 91 / 18 |
| live086 | 3 | 1,233 | 51 | 68 to 74 | 14.62 to 14.62 s | 163 / 41 |
| live087 | 1 | 616 | 31 | 55 to 57 | 8.81 to 8.81 s | 50 / 9 |
| live089 | 1 | 244 | 9 | 16 to 16 | 5.62 to 5.62 s | 100 / 16 |
| live092 prefix | 0 | 0 | 0 | n/a | n/a | 0 / 0 |
| Total | 6 | 2,508 | 105 | 185 to 197 | 14.62 to 14.62 s | 404 / 84 |

Outside those visits, all 79,499 decisions matched, including 4,617 from the live092 prefix. A swing is a chosen ATTACK decision. The longest stretch uses log wall time while enemies are present and ends at the next swing, the end of the observed segment, or when enemies disappear. It includes time spent closing on targets.

No game session, install or input was performed. The visibility inset, callback timing, estimated elite fan centring and avoidance effectiveness still need live observation. The replay measures decisions and attack opportunities on fixed trajectories. Real HP savings depend on the resulting trajectories.

## Verification

- Focused chosen-action and bridge tests: 12 passed. The review regressions cover an ownerless pop without a seen launch, malformed event rows, a spawn circle and an armed plate.
- Full suite with HADES_TEST_RUNTIME pointed at the shared project runtime and nice -n 19: 2,137 passed, 23 skipped.
- Pyflakes on scripts and agent, plus the new Python test and replay: clean. Git diff whitespace check: clean.
