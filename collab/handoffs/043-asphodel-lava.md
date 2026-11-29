# 043: Asphodel: stay off lava in and out of combat
Status: DONE (implementation and offline checks complete, live verification pending)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
In Asphodel the hero stops taking lava damage, both while fighting and while walking to pickups and doors.

## Context
- **Live032, 2026-11-29: first time in Asphodel.** The agent beat Meg (run `heuristic-live032i`).
  - Run `heuristic-live032j-asphodel` cleared B_Combat01 (depth 17), then died in B_Combat05 (depth 18): 97 damage taken in 17.8 s.
  - Of the de-duplicated heroDamage rows, `LavaTileWeapon` 70 and `LavaTileTriangle02Weapon` 24 make up 94 of 101.
  - The hero stood on lava for 143 logged frames (`info.hero.onLava`). Log: runtime/logs/live032.jsonl, room B_Combat05.
- **What exists:**
  - The mod exports lava tiles as hazards (`mod/AgentBridge.lua` around line 117: LavaTile, LavaTileTriangle01/02) and a visible on-lava cue `hero.lava` (LavaVignette, line 161).
  - The heuristic has a lava reflex that backtracks the path into the lava (`agent/policy/heuristic.py` around line 930).
  - `planner.live_zones` includes lava (radius 150).
  - Prepared planner maps exist only for Tartarus rooms (`runtime/geometry/A_*.json`), built by `python -m scripts.validate_walk_planner` from Tartarus logs; there are none for `B_*` rooms. Without a map, CombatApproach (039) and `_walk_geometry` fall back to legacy movement.
  - Asphodel has river and lava tiles that the 038 notes say are not in the bridge rows ("Asphodel's river tiles are not in the bridge rows", driver.py near DOOR_DASHES).
- **Find out from the logs and game data, and report:**
  - why the hero stayed on lava: the reflex not firing, firing the wrong way, being overridden by combat movement, or lava tiles missing from the hazards;
  - which lava shapes are exported, and how their footprint matches the hits.
- **Hard rule 5:** lava is drawn on screen, so its tiles and the on-lava cue are fine as input.
- **The heuristic is the BC teacher.** Obs layout v4 must not change unless that is unavoidable and argued.

## Scope
- **May edit:** agent/policy/heuristic.py, agent/env/navigation.py, agent/macro/planner.py, agent/macro/driver.py, scripts/validate_walk_planner.py, scripts/room_geometry.py, tests/.
- **Must not touch:** mod/ (if the mod needs a change, stop and report what and why), scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.

## Acceptance criteria
- **Diagnosis:** a written diagnosis of the B_Combat05 death, from the log.
- **Combat:** combat movement never chooses a step into a visible lava tile when a non-lava step exists; on lava, the hero leaves by the shortest visible way off. Prove it with multi-decision tests (position and facing updated each step) that fail on the parent.
- **Asphodel maps:** if the room geometry export can build planner maps for `B_*` rooms from the game's map files, without logs, do it and document the rebuild command. Otherwise say what is needed.
- **Offline replay:** of live032's Asphodel frames, the projected lava-exposed decisions, against the parent.
- **Checks:** `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` are clean.

## Report
Implemented on branch `043-asphodel-lava`, based on `a55da96`.

### Diagnosis

In `runtime/logs/live032.jsonl`, B_Combat05 has 143 frames with
`info.hero.onLava`. The de-duplicated damage rows attribute 70 damage to the
full lava tile, 24 to triangle 02 and 7 to a Bloodless melee attack. The last
lava hit dealt 9 damage and left zero HP. The bridge allowlists
`LavaTile`, `LavaTileTriangle01` and `LavaTileTriangle02`, but none appears in
`obs.traps`, `obs.enemies` or `obs.breakables` across the three rooms.
`LavaSplash` does appear. The river tiles are trap units without
`ToggleTrap` and are excluded from the visible unit rows. Their debug shot
records and the actual on-lava flag were used only for this diagnosis.

The parent had no aligned B-room map. It could chase across the shoreline
and its emergency reflex issued an entry-side dash only on a rising
`hero.lava` vignette. At frame 582862 the vignette is up on a tile, and by
582871 the hero is off the tile near the prior bank. He re-enters by frame
582876 while the vignette is still up. The vignette drops at 582887 and
stays false through the lethal hit at 582939. The final 14 of 22 logged lava
hits in B_Combat05 therefore had no visible lava cue. The trace is
consistent with a backtrack followed by re-entry with neither an avoidance
boundary nor a new reflex trigger. It does not provide the exact actions sent.

The installed `Game/Units/Enemies.sjson` defines a diamond (full tile)
and two half-tile triangles. The matching definitions in
`Game/Projectiles/EnemyProjectiles.sjson` use owner-matched point-in-polygon
collision. The extractor applies authored scale, flips and rotation to the
visible terrain footprint. In the replay, the sampled hero lies in a polygon
of the weapon's shape at 5/5 B_Intro, 22/22 B_Combat01 and 20/22 B_Combat05
de-duplicated lava hits. Hit records can arrive after the hero moves. All
three rooms align from visible landmarks, with B_Combat05 mirrored.
B_Combat05 has 33 full tiles, 16 triangle 01 tiles and 6 triangle 02 tiles.

### Implementation and checks

- Map export builds 25 `B_*` planner grids from the installed files alone.
  Rebuild with `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner --asphodel`.
  It writes to the current checkout's `runtime/geometry` by default.
- The heuristic and input-time navigator check movement against visible lava.
  On a mapped tile the heuristic estimates the shortest clear exit among
  the eight movement headings from each new pose. It can walk across
  contiguous tiles and uses a dash when the estimated landing interval is
  dry. The legacy cue-based escape remains available where geometry cannot
  resolve the exit. The BC observation layout stays at v4.
- Pickup and door routing can use the lava-aware grids. Macro walking
  rechecks held and proposed inputs near the bank. For the first Asphodel
  boat approach I used a 240-unit planning radius within the existing
  260-unit interaction range. At live032 frame 580513 this yields a
  four-leg dry B_Intro route. At B_Combat01 frame 582238 the pickup has a
  one-leg route. At frames 582265 and 582300 the selected B_Combat01 boat
  has no dry route found by this planner. A route exists from frame 582400.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` returned
  677 passed, 3 skipped. The three new tests fail on the archived parent:
  it walks east into a tile, omits the northward escape when the vignette
  is absent, and walks into a mapped river with delayed frames.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check` are clean.

### Offline projection

Each combat decision starts from a recorded hero pose. The projection
uses a 54-unit dry walk, 27-unit slowed walk or 300-unit dash. It scores
a dry-to-wet sweep or a wet start that still ends wet or enters a second
patch. Actions are sampled at least 0.099 recorded wall seconds apart.
Non-combat rows approximate the requested direction from consecutive
observed displacements, then apply the macro's lava guard. They do not
simulate generated route plans. The data supports a directional comparison
and does not establish live damage or survival.

| Room | Combat decisions | Combat exposed, parent → patched | Macro heading proxies | Macro exposed, parent → patched |
|---|---:|---:|---:|---:|
| B_Intro | 0 | — | 76 | 28 → 26 |
| B_Combat01 | 368 | 25 → 14 | 106 | 35 → 26 |
| B_Combat05 | 178 | 70 → 53 | 17 | 2 → 3 |

Reproduce by extracting the three rooms from `live032.jsonl` into
`runtime/asphodel.jsonl`, using `git archive a55da96` to unpack the parent
source into `runtime/parent043`, then running
`PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/offline_lava_replay.py runtime/asphodel.jsonl --parent runtime/parent043`.

Live combat, boat interaction from a dry bank, and routing between isolated
islands still need verification. The B_Combat01 samples lacking a dry
walking route may need a separately validated bank-to-bank dash. The
macro guard can stop on the first bank in that case.

### Second implementation pass after review

Merged local `main` at `a746a30` before editing. Macro routing tries dry
walking, dash crossings, then routes with a walking crossing. Among
crossing routes it minimises the number of walking crossings, then total
crossings and channel width. A nominal 300-unit dash checks the entire
225–390 unit landing interval and the intervening physical corridor. Macro
inputs recheck this from the observed launch pose after the approach walk
settles. CombatApproach can also route to a bank and dash towards an enemy
on another island. The game was never launched or controlled for this work.

Boat selection gives dry routes first priority across all lit boats. The
exporter reads the boat's 190-unit interaction radius and XY offset from
`Game/Obstacles/Asphodel.sjson`. Routing reflects the offset with the
authored placement and observed room orientation. The same dry in-range
position can be used after a refused press. A delayed-frame simulation at
60 Hz, 34 ms transport and 540 units/s recorded these results:

| live032 frame | Both boats lit | Only boat 520280 lit |
|---:|---|---|
| 582265 | 520284, dry walk | 520280, one dash |
| 582300 | 520284, dry walk | 520280, one dash |
| 582400 | 520280, dry walk | 520280, dry walk |

All six cases pressed from a dry pose within the exported interaction
radius and repeated the press from the same pose in the refused-press
simulation. The dry alternative fit the 10 s budget in both relevant
cases. The forced crossing cases ran with a 20 s budget. This simulates
key delivery and a 300-unit dash, with no game interaction response.

The wet escape probes terrain only as far as the dry edge plus 5 units.
It retains the chosen heading while it remains equally safe, ranks
candidates against the visible traps and active ranged zones, and tries
another candidate when a later observation shows a trap or fuse in the
way. The input-time navigator uses fresh traps and fuses. The heuristic
holds the ranged cue history. An unresolved escape can still use the
requested walk or entry-side backtrack. From frame 582899, four
27-unit north walks through Unstick and Navigator moved from
`(3774.3, 7316.3)` to `(3774.3, 7208.3)`, ending dry.

The 25-map connectivity sweep found 47 of 49 authored entrance-bank to
boat pairs: 30 dry routes, 15 with validated dash crossings, and two
with a walking fallback. Seven of the dash routes used two crossings.
The literal one-crossing guarantee is not supported by the mapped
geometry. B_Wrapping01's two pairs remain unresolved and its map test
is an expected failure. Its boat is part of a scripted moving-platform
encounter. The boat-lit view removes the two groups that
`RoomPresentation.lua` destroys during the exit sequence, but there is
no recorded settled post-combat hero pose to verify connectivity there.
The sweep covers authored boats and entrance banks. It does not
establish reachability from every combat landing or for non-boat exits.

#### Second-pass projection

Same single-decision metric as above. The macro proxy compares the
recorded heading with the current guard. It does not represent either
revision's generated route or intentional crossings. A dry-to-dry
dash over lava counts as exposed in this metric.

| Room | Combat decisions | Combat exposed, `a55da96 → 45ea7f0 → revised` | Macro heading proxies | Macro exposed, recorded → revised guard |
|---|---:|---:|---:|---:|
| B_Intro | 0 | — | 76 | 28 → 26 |
| B_Combat01 | 368 | 25 → 14 → 14 | 106 | 35 → 25 |
| B_Combat05 | 178 | 70 → 53 → 54 | 17 | 2 → 2 |

Run `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python
tests/offline_lava_replay.py runtime/asphodel.jsonl --parent
runtime/round2-baseline` with an archive of `45ea7f0` unpacked under
`runtime/round2-baseline`. Give that archive the same worktree-local maps
to compare both policies on aligned terrain. Use the earlier
`runtime/parent043` archive for `a55da96`.

#### Checks and open work

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
  returned 715 passed, three skipped and one expected failure.
- The 14 second-pass behavioural cases failed on the archived
  `45ea7f0` when run with
  `python -m pytest -q tests/test_asphodel_crossings.py -k 'not connectivity'`.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check` were clean.
- `python -m scripts.validate_walk_planner --asphodel` rebuilt all 25 maps.
  A repeat to a second worktree-local directory compared byte for byte.
- Assumption for live verification: dashing over lava without landing
  in it is harmless. The simulator also cannot verify the boat's
  interaction offset, dash animation and duration, or the moving-platform
  exit in B_Wrapping01.

### Third implementation pass after review

Merged local main at `557d2ca` before editing. Boat selection requires a
planned route. If none is available, or if a mapped approach fails during
execution, the legacy door approaches run within the remaining budget.
A wet start is walked to dry ground before route selection. A dash that
changes the hero's pose gets a fresh route and its own corner correction.
A known boat can retry from at least one hero radius away from the previous
press, or selection can choose another reachable lit boat. Boat plans and
fallbacks do not cache the target as failed. Observation layout v4 and the
bridge are unchanged.

The lava dash window is 225–420 units. The live032 Asphodel extract yielded
23 distinct base RushWeapon events with a recent preceding pose. The
maximum observed displacement during the 0.25 seconds after the first
logged event ranged from 259 to 387 units (median 301). This measurement
includes frame timing and possible walking after the dash. The window
covers that sample and retains the 225-unit short-landing stress case.
There is no measured hard bound for all dash lengths. Planning and
dispatch check 20 units of clearance throughout the landing span.
Planning prefers a deeper bank and can use a dry neighbouring grid centre
as a launch when the walking raster conservatively blocks it. The macro
checks the actual launch again after settling.

Walking crosses at most 250 units of lava along the intended heading,
including a recheck from the actual dry approach. At the unmodified
540 units/s rate, 250 units takes 0.46 seconds of movement. The full lava
tile projectile checks every 0.19 seconds, ramps consecutive hits within
0.8 seconds and applies a temporary half-speed debuff. Stops between
input pulses and the debuff can increase the time exposed. When a walk
is vetoed while wet it heads for the nearest dry exit, preferring an exit
that also clears visible hazards. Combat tries alternate dashes before
downgrading a lava-vetoed dash to a walk.

#### Review checks

- The local 25-map sweep found 30 dry, 15 dash and two walking routes
  among 49 authored entrance/boat pairs. Both missing pairs are the
  B_Wrapping01 boat (515359). Its mapped post-platform dry pad is
  walled off from both authored starts. The strict xfail covers only
  this room's missing route assertion. The legacy fallback is available
  there, and the actual post-platform geometry remains unverified.
- The six nominal delayed-frame boat cases reached the same selected
  boats as in the previous pass. Frame 581346 escaped and pressed
  515349. With only 520280 lit at 582300, the 225- and 390-unit simulated
  dashes both landed dry and reached the boat. The refused-press
  simulation reached a different dry pose in range in all nine cases.
  The fixtures model 60 Hz captures, 34 ms delay and 540 units/s.
- Frame 582899 still reached dry ground in four 27-unit north walks.
  The fusing BloodMine fixture selected a north dash, including through
  the input-time navigator. Existing mine fixtures passed.
- The nine recorded boat cases and six synthetic regressions failed
  on archived `ccff247` with the same maps. Run
  `python -m pytest -q tests/test_asphodel_crossings.py -k 'live032 or full_landing or wide_lava or outside_corridor or legacy_approach or fusing_blood_mine'`
  from the archive with the updated test file and the worktree-local
  geometry and log extract.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
  reported 724 passed, three skipped and one xfailed.
  `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check` passed.
- Projection command:
  `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/offline_lava_replay.py runtime/asphodel.jsonl --parent runtime/round3-baseline`,
  with an archive of `ccff247` and identical local maps.

| Room | Combat decisions | Exposed, ccff247 → patched | Macro proxies | Exposed, recorded → patched guard |
|---|---:|---:|---:|---:|
| B_Intro | 0 | — | 76 | 28 → 26 |
| B_Combat01 | 368 | 14 → 15 | 106 | 35 → 25 |
| B_Combat05 | 178 | 54 → 55 | 17 | 2 → 2 |

The projection counts a dry-to-dry dash over lava as exposed and omits
generated macro routes. All verification was offline.
