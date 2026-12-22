# 164: Shot probe logging and report
Status: DONE
Owner: Grok (implementation sub-agent)
Branch: `fix/164-shot-probe`

## Goal
The next live session logs enough data to decide, per weapon, whether positions calculated from a shot's launch match the real shots. Nothing about play changes.

## Context
- Read `collab/handoffs/163-visible-shots.md` sections 1, 2 and 5, `mod/AgentBridge.lua`, `docs/knowledge/camera_view.md`.
- Probe output belongs in `info.probe163` only. Policy, `obs`, CueView and driver code stay unchanged.
- Existing live logs have no `probe163` rows. The report script is tested on synthetic data, and streamed once over one existing live log that has no probe rows.

## Scope
May edit: `mod/AgentBridge.lua` (one delimited probe block and the call sites it needs), `scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file.
Must not: launch or touch the game, install the mod, send input, touch saves, edit `AGENTS.md`, `collab/STATUS.md` or `collab/LOG.md`, change the policy or `obs`.

## Acceptance criteria
- Parts A and B of 163 section 5, logging only.
- Report script prints per-weapon figures, part A, overflow, unmatched rows, and part C candidates.
- Tests listed in the briefs.
- `pytest -q tests` and `pyflakes scripts agent` clean.

## Report

### Changes
- `mod/AgentBridge.lua`: probe block, switch `AgentBridge.Probe163Enabled`. Part A filters group ids by name before capping matches, examines at most 2,000 ids per group, and logs held, examined, incomplete scans and failed lookups. Deaths with no `AttackerTable` are kept with owner nil. Room load counts unsent rows as lost.
- `scripts/shot_probe_report.py`: splits sessions per file and per `hello`, joins within a session, pools scores, sums overflow counters. Ghost criterion is unjoined deaths and ended pellets with no death, 5% each. Multi-pellet unmatched pellets are counted. `HydraDart` is judged on measured error. Weapons with rows and no model are listed. `FreezeShotSpread` is modelled.
- `tests/test_shot_probe.py`: a test for each lead point, including a 300-id group, two sessions with the same seq, a clean joined weapon, and 10% missing deaths.

### Lead points
1. Fixed. Name filter first, then cap 8 matches; 2,000 examined; held/examined/incomplete and failed GetIds/GetName logged.
2. Kept deaths with missing attacker, owner nil. Hero shots are skipped only when `AttackerTable` is the hero. Counting by name alone would drop the join keys 163 needs when a shooter dies in flight. Missing-attacker counts by weapon name are also logged. Skipped launches with no owner or no `ProjectileName` are counted.
3. Fixed. `Probe163OnLoad` adds unsent launches and deaths to the lost counters.
4. Fixed. Sessions split on each file and each `hello`, including a restart hello before any new obs. Overflow and lost counters are summed.
5. Fixed, following the lead's decision. Verdict uses unjoined-death share and ended-pellet share, at most 5% each. Rows cut off by session end or room load are excluded and counted. The kinematic still-alive figure is printed as information only.
6. Fixed. A Spreader launch expects 5 deaths; missing pellets count even when some pellets joined.
7. Fixed. Only elite Witch and miniboss cross auto-fail. `HydraDart` Spread 45 is printed; measured errors decide.
8. Fixed. No-model weapons are listed with counts. `FreezeShotSpread` added. Constants rechecked below.
9. Fixed. Part C states that a wall may have stopped the shot, and prefers launches whose joined death is later than entry + 0.3 s.

### Weapon constants
Game files, cited as `EnemyWeapons.sjson` and `EnemyProjectiles.sjson`.

| Weapon | barrel | pellets / fan | speed / accel / max | range / fuse | homing adjust | spread |
| --- | --- | --- | --- | --- | --- | --- |
| LightRangedWeapon | 55 (`EnemyWeapons.sjson:1361`) | 1 (`:1367`) | 570 (`EnemyProjectiles.sjson:2684`) | 1200 / 5 (`:2682-2683`) | no | 0 |
| LightRangedWeaponElite | inherits Witch | 1 | inherits | inherits | no | 20 (`EnemyWeapons.sjson:1372`) |
| SpreadShotWeapon | 70 (`:1421`) | 5 / 25 (`:1426-1427`) | 450 (`EnemyProjectiles.sjson:2742`) | 1600 / 5 (`:2741`, fuse inherited `:2683`) | no | 0 |
| SpreadShotMinibossCross | 0 (`EnemyWeapons.sjson:1442`, radial parent) | 4 / 90 (`:1462-1464`) | 450 | 1600 / 5 | no | 40 (`:1466`) |
| RangedBurrowerWeapon | 85 (`:1051`) | 1 | 550 / 1000 / 550 (`EnemyProjectiles.sjson:1900-1902`) | 1600 / 2.9 (`:1899`, `:1904`) | 90 (`:1903`) | 0 (`:1053`) |
| RangedBurrowerWeaponElite | inherits (`EnemyWeapons.sjson:1056-1058`) | 1 | inherits | inherits | inherits | 0 |
| FreezeShotWeapon | 70 (`:1547`) | 1 (`:1552`) | 410 / 0 (`EnemyProjectiles.sjson:2885`, `:2883`) | 3000 / 2.2 (`:2886`, `:2870`) | 130 (`:2884`) | 0 |
| FreezeShotSpread | 70 (inherits Gorgon) | 6 / 20 (`EnemyWeapons.sjson:1568-1569`) | 450 / 0 (`EnemyProjectiles.sjson:2946`, inherits accel 0) | 3000 / 2.0 (`:2947`, `:2935`) | 75 (`:2945`) | 0 |
| HydraDart | 150 (`EnemyWeapons.sjson:852`) | 1 (`:854`) | 550 / 1000 / 550 (`EnemyProjectiles.sjson:1544-1546`) | 1600 / 2.9 (`:1543`, `:1548`) | 90 (`:1547`) | 45 (`EnemyWeapons.sjson:855`) |

`FreezeShotSpread` fires `FreezeShotNonHoming` (`EnemyWeapons.sjson:1567`), which is still `Type = "HOMING"` (`EnemyProjectiles.sjson:2936`).

### Worst-case size
A synthetic snapshot with 32 launches, 32 deaths, part A, key sketches, 50 dashes and overflow counters encoded to 19,366 bytes of `probe163` JSON.

### Part A time
In the Lua harness, one snapshot that examined 2,000 ids in each of four groups took 0.0034 s and found the shot placed last.

### Verification
- Split suite, three `nice -n 19` processes: 847+768+649 passed, 65+31+46 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 2264 passed, 142 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean.
- One existing live log, read-only, `nice -n 19`: 2.47 s real, peak RSS 120,602,624 bytes. Two sessions from two `hello` rows, 44,758 obs rows, no `probe163` rows. Output not committed.

### Unverified until the game runs
- Whether the live id lookups return projectile ids.
- Whether wall and range ends raise `OnProjectileDeath`.
- Live join rates, overflow, missing attackers, and part C clip checks.

### Review fixes after 5c029f1
Engine notes below are a reviewer's static reading of the x86_64 executable, not live observations.

Mod (`d0b1855`):
1. Part A scan is spread: at most 100 `GetName` calls a snapshot, one group at a time. A group's id list is fetched once. Ids are examined from the highest down. Shot age and `ProjectileExists` are recorded at the start and end of each group. An empty list counts only if the shot still existed at the end. Worst case per snapshot: 100 `GetName`, 1 `GetIds`, and at sample start 1 `GetIdsByType`, 2 `ProjectileExists`, 1 `IdExists`, plus follow `GetLocation` calls.
2. Quotas: 7 Witch, 7 Spreader, 6 Dracon.
3. Death rows add `KilledVictim`, `InvulnerableImpact`, `LastProjectileDeath`, `victim` and `triggeredById`. The killed-victim position claim is the reviewer's engine reading at `0x10004386c`, not a live check.
4. Reflect rows are logged and bounded like the others.
5. Launch rows add `AB.Speed`, whether `MapState.SimSpeedChanges` is non-empty, `IsElite`, `EliteAttributes`, Frenzy, and `EliteAdditionalSpeedMultiplier` when that field is on the unit. Frenzy's 0.5 multiplier is plain Lua in `EnemyData.lua:147-154`.
6. Hero and enemy fire key sketches are separate. `scanIds` walks every pair, so a hole does not stop the scan. `IdExists` runs only for a numeric volley. `missingAttackerByName` keeps 64 keys. Follow rows lost at load are counted.

Script:
7. Symmetric and engine fan orders are both scored. The choice uses the median death-Angle error of shots that were not deflected (lead's change; it was the maximum, which one odd shot decides), never position error.
8. Default barrel is `Barrel * (1 - 0.35*|sin(angle)|)`, a reviewer engine reading. Full barrel is printed beside it.
9. Flight-time bins and signed along/cross medians are printed. Limits must hold on all scored deaths and on flights of at least 0.6 s, with at least 20 of those.
10. Volley None never matches. One death per launch and FireIndex. An ownerless death that fits more than one launch is ambiguous. FireIndex None counts toward pellets received.
11. Deflected and KilledVictim deaths are counted, not scored, and their pellets are not ghosts.
12. Missing pellets are split by expected end. A session with lost or overflowed rows is inconclusive rather than fail when ghosts exceed 5%. Cutoffs apply to matched and unmatched deaths. Expected end is min(fuse, range time). Launch room prefers the observation room.
13. Multi-pellet deaths without FireIndex are counted and cannot produce a pass.
14. Key sketches merge across snapshots. A hello after earlier obs starts a new session. Rows with seq None stay distinct.
15. Clip pixel `(0.5*sx, 0.5*sy + 42)`: `agent/runs.py` crops 66 px and scales to 960; `camera_view.md` records 960x602 clips whose 960x540 picture starts at y=42. Clamp or not exactly one target skips the launch. Another object's pan offset is not applied. The pellet that entered the inset is drawn. Late-death candidates rank first, at most 3 per room visit. A frame whose nearest snapshot is more than 0.1 s away is rejected.

### Mutants
| Mutant | Result |
| --- | --- |
| fan spacing 25 to 20 | caught |
| fan sign reversed | caught |
| homing off | caught |
| homing reversed | caught |
| turn rate zero | caught |
| y direction flipped | caught |
| owner check dropped | caught |
| volley check dropped | caught |
| median limit 40 to 400 | caught |
| p90 limit 80 to 800 | caught |
| death ghost limit 5% to 50% | caught |
| auto_fail removed | caught |
| min deaths 50 to 5 | caught |

### Worst-case size after review
24,268 bytes of `probe163` JSON on the synthetic overflow snapshot.

### Verification after review
- Split suite, three `nice -n 19` processes: 847+774+649 passed, 65+31+46 skipped.
- `pytest -q tests`: 2270 passed, 142 skipped.
- `pyflakes scripts agent`: clean.
- Existing live log, read-only, `nice -n 19`: 2.88 s real, peak RSS 120,864,768 bytes. Two sessions, 44,758 obs rows, no probe rows. Output not committed.

### Still unverified
Live GetName cost, id lookups, death endings, fan order, barrel scale, and part C clip pixels.

### Open
Lead installs the mod and runs the live session, then scores that session's jsonl and checks the part C frames.

## Lead changes after the final mod review (Antigravity, approve with changes)

- `EmptyValid` needs a complete scan with no failed call. It was also true after a failed or cut scan.
- A part A quota slot is spent when a sample is complete, so a map load in mid-scan no longer uses it up. `lastIdT` resets on load.
- Event fields are logged only as numbers, strings or booleans (a table shows as `<table>`): the encoder has no cycle check, and a cyclic table would lose the whole snapshot, `obs` included.
- The effect groups are scanned before `Standing`, because a group of 2,000 ids takes about 1 s and can outlast the shot. Ids to follow are listed once.
- Left as they are: one spare snapshot at exact multiples of 100 ids, and the missing-attacker names sent on every snapshot (up to about 1.2 KB). To remove the probe, also delete its four guarded call sites outside the block.
- A deflected shot credited to the hero is kept as a death without an owner (`heroOwned`); the hero's own shots are still only counted.

## Launch condition

Run the live session with `scripts/run_game.py --obs-every 1`. A row is sent in three consecutive snapshots, and the default logs every fourth, so rows would be lost without being counted: at every fourth, a correct model failed in all of the reviewer's simulations.

## Known faults of the report (final review, Claude: approve with changes)

The raw rows are enough to rescore, so these wait for 165. Until then, no verdict of the script counts.

1. A launch whose only death is ownerless and ambiguous still counts as a ghost: false fails from 5% ownerless deaths if shooters number their volleys separately.
2. `FreezeShotSpread` always uses the symmetric fan, and the output does not say so.
3. For homing weapons "limits met" is weak: Dracon with half its turn rate passes, because homing hides errors on the way. Part C has no `HydraDart` or Gorgon candidates.
4. The minimum of 50 counts deaths that were not scored.
5. 27 of the reviewer's 31 mutants survive the tests.
6. Part C ignores the drawn height of a shot (`OffsetZ` 50 for the Witch).

Rarer weapons may not reach the minimum in one session: three earlier sessions had 22 to 90 Dracon launches and at most 20 for either Gorgon weapon.
