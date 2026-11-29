# 044: Planner maps for every room, built from game data
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Every Tartarus room (and every Asphodel room, already done in 043) has a prepared planner map, built from the installed game files alone. This means a room the agent has never logged still gets walls, gaps, door anchors and validated dash crossings.

## Context
- **The stall.** In live032m (2026-11-29) the run stood 240 s in A_Combat08B at depth 12:
  - no prepared map exists for that room (`runtime/geometry` has maps only for the rooms seen in live029/030, built by `scripts/validate_walk_planner.py` from logs);
  - the door lay across a chasm;
  - the legacy dashes need a landing already recorded in the logs.

  The lead dashed across by hand: `up_left` from (4656, 8093) landed at (4361, 7946).
- **What 043 already does.** It builds the 25 Asphodel maps from static data: `python -m scripts.validate_walk_planner --asphodel`, which writes to runtime/geometry. It also adds validated lava crossings: a dash whose landing span (225-420 units, clear by HERO_RADIUS) is dry.
- **What to do here:**
  - extend static building to Tartarus (A_*), Elysium (C_*) and the Styx (D_*) rooms where the map files allow;
  - include door anchors (from the room data and obstacle files) and alignment landmarks, so `grid.alignment` works without logs;
  - add gap (pit) crossings validated the same way as lava crossings: the landing span lies on mapped floor, clear of pits by HERO_RADIUS, with the takeoff on floor;
  - keep the log-derived extras (observed door anchors, dash links) when logs are given, and merge them.
- **Background:** docs/knowledge/room_geometry.md, handoffs 030, 038, 039 and 043; agent/macro/planner.py; scripts/room_geometry.py; scripts/validate_walk_planner.py.
- **Hard rule 5:** map geometry is static, visible terrain. Fine.

## Scope
- **May edit:** scripts/room_geometry.py, scripts/validate_walk_planner.py, agent/macro/planner.py (crossing logic only, without changing behaviour for existing maps unless that is needed and argued), docs/knowledge/room_geometry.md, tests/.
- **Must not touch:** agent/policy/heuristic.py (another task is editing it), mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/, or game files.
  - No home paths in committed files.
  - Write all outputs to a worktree-local directory; never rewrite the main checkout's runtime/geometry.

## Acceptance criteria
- **Build command:** one command builds maps for every combat, mini-boss, boss, story and shop room in A, B, C and D, from game files alone. Report the counts per biome, and any rooms that fail, with the reason.
- **A_Combat08B:** the map plans a route, with a validated dash, from the logged stall position (4806, 8017) (live032.jsonl, last A_Combat08B frames, depth 12) to its lit door (4186, 7617).
- **Parity:** for the 28 log-built Tartarus rooms, the static maps agree with the log-built ones. Run the validator on live029, live030 and live032; nothing regresses: confirmed exits in range, routed opportunities.
- **Connectivity sweep:** every authored entrance reaches every exit door by walking, or with at most two validated crossings. List the exceptions.
- **Checks:** pytest and pyflakes are clean.

## Report
Implemented on `044-all-room-maps`. All work was offline. The installed
game and main checkout were read-only.

- The static command built **121 maps**. Tartarus has **42** (40 `A_*`
  files plus `RoomOpening` and `RoomSimple01`), Asphodel **25**, Elysium
  **26**, and Styx **28**. `D_Traversal01`–`D_Traversal06` have an older
  binary layout and each failed the SGB1 magic check at byte 0.
- In the static-only `A_Combat08B` map, visible door 430009 aligns
  canonically. The route from (4806, 8017) dashes once, from
  (4612.5, 8137.5) towards (4324.0, 7993.3), and ends in sight of the
  door at (4162.5, 7712.5), inside the 120-unit walk radius.
  This is a planner result. Game dispatch and the actual landing were
  outside this offline check.
- All 28 historical Tartarus maps match the static ground, gap and
  elevated footprints and planner raster. The static build includes
  every recorded authored door anchor in those maps.
- The static connectivity sweep reached **200 of 215** pairs with at
  most two crossings. The counts below include the two opening rooms
  in Tartarus. Crossings include validated lava walks. Ordinary pairs
  start at the matching authored HeroEnd, after the collision-disabled
  entrance animation. Boat pairs use the handoff 043 dry-start proxy
  when needed.

| Biome | Pairs | Walk only | One crossing | Two crossings | Exceptions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tartarus | 72 | 69 | 0 | 0 | 3 |
| Asphodel | 51 | 30 | 8 | 9 | 4 |
| Elysium | 55 | 51 | 0 | 0 | 4 |
| Styx | 37 | 32 | 1 | 0 | 4 |

All 15 exceptions returned no route. Repeated IDs denote separate
authored entrances. The worktree's `runtime/geometry/connectivity.json`
records each entrance and playable start.

| Room | Exit IDs |
| --- | --- |
| A_MiniBoss02 | 488100, 488101 |
| A_PostBoss01 | 430000 |
| B_Boss03 | 506433 |
| B_PostBoss01 | 534128 |
| B_Wrapping01 | 515359 (both entrances) |
| C_PostBoss01 | 430000 |
| C_PreBoss01 | 515962 (both entrances) |
| C_Story01 | 528520 |
| D_Boss01 | 552590 |
| D_Hub | 547460 |
| D_Intro | 190002 |
| D_Mini08 | 545531 |

The existing dispatch path limits non-lava dashes to Tartarus. The
static Elysium and Styx gap results apply to offline planning. The
floor inference depends on the authored enclosure and explicit gap
proxies. The unresolved sweep pairs and later-biome dispatch need
follow-up before claiming full live connectivity.

Build and sweep command

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner \
  --all-rooms --sweep --output runtime/geometry
```

Replay and checks

The replay ran on `live029.jsonl`, `live030.jsonl` and a worktree-local
snapshot of `live032.jsonl` (4,912,655,223 bytes). The parent `b2ede97`
ran the same inputs with its log-only exporter. The implementation ran
the same validator with the command below. The replay reconstructs target
opportunities from archived observations. Here, `main_logs` is the main
checkout's read-only `runtime/logs` directory.

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner \
  --all-rooms "$main_logs/live029.jsonl" "$main_logs/live030.jsonl" \
  runtime/live032.jsonl --output runtime/044-parity
```

All **435 of 435** confirmed exits remained in range. Routed opportunities
rose from **1,172 to 1,177 of 1,329**. Combat-room routing rose from
1,121 to 1,126 of 1,247. Other-room routing stayed at 51 of 82.
Across the 35 logged rooms, no room lost routed opportunities or
reachable spawn doors. The replay selected 22 static dash routes.
The combat count for blocked straight lines with an entirely walk-clear
plan fell from 639 to 630. That diagnostic counts dash segments through
the gap as blocked.
The archived logs certified zero measured dash links under the existing
acceptance rule. A synthetic regression confirms that a certified
observed link and its door anchor survive the static merge.

```sh
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent
git diff --check
```

Pytest passed with 720 passed, 13 skipped and one expected failure
(the existing B_Wrapping01 connectivity case). Pyflakes and the diff
check passed. The standalone `--asphodel` build also produced 25 maps
without failures. Running `python -m pytest -q tests/test_static_room_maps.py`
under the same conda environment in a worktree-local archive of
`b2ede97` with the new tests yielded six failures. Those tests pass
on this branch. A stubbed controller at the exact A_Combat08B takeoff
accepted the planner's up-left dash input.

### Round 2

Merged local `main` through `9b96bf5`. The planner tries static gap links
only after the ordinary route search fails. The driver settles after a
walk, rechecks the room and alignment and validates the full 225–420
unit span from the observed pose along the controller heading. It tries
a precise walk to the launch pose if the first dispatch is rejected.
After a safe landing anywhere along the validated span, it replans from
the observed position. The offset-takeoff and off-nominal-landing tests
both fail on `1e1a7c2` and pass on this branch.

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner \
  --all-rooms --sweep --output runtime/044-round2-static
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_static_room_maps.py
```

The build reproduced **121 maps** (42/25/26/28), with the same six
unsupported `D_Traversal*` files. The sweep found **200/215** pairs
connected within two crossings in planner mode and **199/215** under
the live driver's biome rules. The table above still gives the planner
counts. For the live-rule counts, Styx has 32 walks, zero crossings
and five exceptions. `D_Mini10` exit 545532 is the only extra exception.
The sweep also still reports the optional `A_MiniBoss02` and `C_Story01`
failures. Door approach geometry was left for follow-up.

The eight static-map tests passed. For the archived `A_Combat08B` stall
position, the default route now walks to door range and each segment
passes the clearance check. With the static crossing search enabled
directly, a one-dash route still reaches door range and a stubbed
controller issues the up-left dash from its mapped launch pose. Actual
landings and the walk remain to be checked in gameplay.

### Review follow-up

Merged `main` through `9b96bf5` before the fixes. Dispatch now checks the
225–420 unit landing span from the settled, observed takeoff, on the
actual eight-way input heading. If that fails, the driver tries a precise
walk to the planned takeoff and checks again. After a dry landing within
the validated window, it plans the remaining route from the observed
position. Static gaps are considered only after the ordinary route search
fails. No game instance was used.

- `A_Combat08B` now selects a seven-leg walk from (4806, 8017) to
  (4137.5, 7712.5), within range and sight of the lit door. Each segment
  passes the driver's walk clearance check, including the initial
  clearance-band escape. The one-crossing route is still available in
  the fallback search. Stubbed dispatch from (4612.5, 8137.5) sent
  up-left and dash after span validation. Walking and dashing here still
  await live confirmation.
- The build again produced 121 maps (42 Tartarus, 25 Asphodel, 26
  Elysium, 28 Styx). The same six Styx traversal maps failed the SGB1
  magic check.
- The offline sweep found **200/215** reachable pairs with planner
  crossings enabled and **199/215** using the live driver's crossing
  rules. The original 15 planner exceptions still apply. The additional
  live-driver exception is `D_Mini10`, door 545532. Styx reached 33/37
  under planner rules and 32/37 under live-driver rules. Other biome
  counts stayed as above.
- `A_MiniBoss02` doors 488100 and 488101 and `C_Story01` door 528520
  have nearby reachable floor with clear sight. The necessary detours
  leave the planner's 32-cell padding around the endpoints. An offline
  probe with padding increased to 100 cells found walking approaches to
  all three at the normal door radius. The shared search bound was left
  as-is because widening it changes search cost for other callers.
- Replay of live029, live030 and the archived live032 kept all **435/435**
  confirmed exits in range and **1,177/1,329** routed opportunities
  (1,172 on the log-only baseline). No room regressed on routed
  opportunities or spawn door reachability against that baseline.
  Static dash plans fell from 22 to five, and the combat count for
  blocked straight lines with an entirely walk-clear plan returned
  from 630 to 639, matching the log-only baseline.
- Pytest reported **724 passed, 13 skipped, 1 xfailed**. Pyflakes and
  `git diff --check` passed. In an archive of `1e1a7c2`, the new
  offset-takeoff, off-nominal-landing and A_Combat08B walk-first checks
  all failed for the expected behaviour differences.

```sh
/opt/miniconda3/bin/conda run --no-capture-output -n hades python -m scripts.validate_walk_planner \
  --all-rooms --sweep --output runtime/044-review-static
/opt/miniconda3/bin/conda run --no-capture-output -n hades python -m scripts.validate_walk_planner \
  --all-rooms "$main_logs/live029.jsonl" "$main_logs/live030.jsonl" \
  runtime/live032.jsonl --output runtime/044-review-parity
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent
git diff --check
```

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner \
  --all-rooms "$main_logs/live029.jsonl" "$main_logs/live030.jsonl" \
  runtime/live032.jsonl --output runtime/044-review-parity
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent
git diff --check
```

Replay preserved **435/435** confirmed exits in range and **1,177/1,329**
routed opportunities (1,126/1,247 combat, 51/82 other). The log-only
parent routed 1,172/1,329. Across all 35 replayed rooms, neither routed
opportunities nor reachable spawn doors declined from round 1. The
replay selected five dash routes, down from 22. All 32 shared historical
Tartarus maps matched the new static build's ground, gap and elevated
footprints and planner raster, with all historical anchors present.

Full pytest passed with 724 passed, 13 skipped and one expected failure.
Pyflakes and the diff check passed. The game was not launched or driven.
