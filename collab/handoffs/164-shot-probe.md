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

### Open
Lead installs the mod and runs the live session, then scores that session's jsonl and checks the part C frames.
