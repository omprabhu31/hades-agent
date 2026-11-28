# 038: Walk planner on the room geometry
Status: OFFLINE IMPLEMENTATION COMPLETE, LIVE VALIDATION PENDING
Owner: Codex (GPT-6.2 Sol, medium), in its own worktree and branch `038-walk-planner`

## Goal
Out-of-combat walks (to the reward, the door, pickups, fountains) go round walls, corners, stones and tables instead of walking into them, and cross gaps with a dash when that is the way through. The user (2026-11-28) called the pathfinding round walls, corners, stones and tables "atrocious" and noted that gap dashes are used in combat but not after it. Offline implementation and offline validation only; the lead runs it live later.

## Context
- Read `AGENTS.md` (hard rules), `collab/handoffs/030-room-geometry.md` and `docs/knowledge/room_geometry.md` (what the parser gives and its limits), `collab/STATUS.md` rows 029 and 030.
- Parser: `scripts/room_geometry.py` (signed off by Antigravity and Grok). It reads `Content/macOS/Maps/<Room>.thing_bin` and `Content/Game/Obstacles/*.sjson` from the local game install (read only) into blocking polygons in bridge world coordinates, plus `elevated_polygons`, after door alignment. In combat rooms 1.17% of logged hero samples overlap a blocker (70% of those at room exits, 2% dashes, 27% unexplained). Pots, lava and traps are not in the export; they come live from the bridge obs (trap and pot rows). The A_Combat08A gap has no proven polygon marker.
- Rule 5: walls, pillars, pits and gaps are drawn on screen, so static geometry may be planner input. Hidden values (unused spawn points, triggers, reward tables) may not. Geometry is extracted at run time from the user's own install into `runtime/geometry/` (git-ignored); never commit it.
- Current walking (`agent/macro/driver.py`): `walk_to` (pulsed straight walk with trap guard `_off_traps` using `guard_step(speed)`, stall sidesteps), `walk_planned` (trail-first, then ring points round the target), `_walk_trail`, `walk_with_detours`, `take_door`, `dash_towards`, `_known_landing`; `agent/macro/walkgraph.py` (walk graph from logged positions, `runtime/door_routes.json`). Do not regress the measured walk_to constants (`pulse_seconds`, `guard_step`, `walk_reach`, `MIN_PRESS_S`): they come from live031 and were signed off.
- Logs for validation: `runtime/logs/live0*.jsonl` (0.3-1.7 GB each; stream, memory well under 4 GB). Rooms where the agent got stuck: A_Combat08A (door across a gap), A_Combat07, A_Combat24.

## What to do
1. A planner module (e.g. `agent/macro/planner.py`): an occupancy grid or visibility graph from the room's blocking polygons inflated by the hero's radius, plus live pot and trap rows from the obs; A* (or similar) from hero to target; a path simplified into waypoints that `walk_to` can follow. Unknown room or no geometry: fall back to the current behaviour unchanged.
2. Dash edges: where the logs show dashes that crossed areas no walk could (gaps), learn dash edges per room from logged dash start/end positions (the walk graph already records trails); the planner may use one when no walking path exists or it is much shorter, and the macro then calls the existing dash path. Do not invent gap geometry the logs do not support.
3. Wire it into `walk_planned` / `take_door` / pickup walks with the least change; trail-first can stay where a recorded trail exists if it is better, your call with evidence.
4. Offline validation: for every logged out-of-combat walk in live029/live030 (combat rooms first), plan from the logged start to the logged target and report: share with a path found, share whose straight line crossed a blocker while the plan does not, and whether logged successful trails lie inside the planner's free space. Also report the three stuck rooms individually, with a PNG under `runtime/geometry/` showing blockers, the old logged track and the new plan.
5. Elevated polygons, attachments, and the door-exit overlaps (70% of the 1.17%) must not make doors unreachable: test that every logged door in those rooms is reachable from the room's logged spawn.

## Scope
- May edit or create: `agent/macro/planner.py` (new), `agent/macro/driver.py`, `agent/macro/walkgraph.py`, `scripts/room_geometry.py` (only additions needed to load geometry at run time; keep its CLI and tests passing), a new offline validation script under `scripts/`, tests under `tests/`, `docs/knowledge/` notes.
- Must not touch: `agent/policy/*`, `agent/env/*`, `mod/*` (another agent owns them now), `agent/runs.py`, `scripts/run_agent.py` beyond a minimal hook if unavoidable (say so in the report), `AGENTS.md`, `collab/STATUS.md`, `collab/handoffs/017*`. Append to `collab/LOG.md` only at the end, one entry.
- No game launch, no input to the game, no mod install, no network. Never touch saves. Game install read only; never commit game files, logs or derived geometry. No absolute home paths in committed files; build the install path the way `scripts/room_geometry.py` does.
- No new dependencies unless pinned in `environment.yml` and justified.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests` clean.
- Tests on synthetic geometry (built in the test, never game files): a path round an L-shaped wall, round a table between hero and door, through a corridor narrower than the unsafe inflation fails over to the fallback, a dash edge used across a synthetic gap, live trap and pot rows avoided, planner absent leaves walk_to calls identical to today.
- Planning time per call well under 50 ms on the largest combat room (report the measured time).
- Commit on branch `038-walk-planner` in your worktree. Do not merge to main.

## Report

Implementation commit `462ba63` on `038-walk-planner`. The
[planner](../../agent/macro/planner.py) uses inflated room polygons and live trap
and pot observations. [Macro walking](../../agent/macro/driver.py) uses it for
door, pickup and fountain approaches, with the previous paths available as
fallbacks. The [walk graph](../../agent/macro/walkgraph.py) shares its grid
traversal with the new planner. The live-measured `walk_to` constants and
implementation are unchanged. See the [offline replay](../../scripts/validate_walk_planner.py),
[tests](../../tests/test_walk_planner.py) and [map preparation notes](../../docs/knowledge/room_geometry.md).

### Replay

```sh
source_checkout="$HOME/projects/hades-agent"
/usr/bin/time -l /opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner   "$source_checkout/runtime/logs/live029.jsonl" "$source_checkout/runtime/logs/live030.jsonl"
```

The logs contain room events, targets and positions. They do not record macro
walk calls. The replay counts eligible visible target appearances and uses the
position at first eligibility as the candidate start. For archived successful
door trails it matches the exit event to the closest door within interaction
range. Other successful trails reach the target radius before it disappears.
Those recorded tracks may include detours, dashes and stationary frames.

- Combat rooms routed 530/574 candidate approaches (92.3%). The straight segment
  crossed inflated static occupancy in 400 cases. The plan stayed fully clear
  of that occupancy in 258/400 (64.5% of obstructed segments, 44.9% of all
  candidates). In the other rooms, 6/7 candidates routed and all six routes
  improved on a blocked straight segment.
- The entire recorded track was in static free space for 81/228 (35.5%) of
  successful combat-room approaches. At frame level, 116,258/156,752 samples
  were clear (74.2%). The figures include the 20-unit planning clearance and
  show that the static map and observed movement disagree near some boundaries.
- Across combat rooms, 32/194 door approaches had a path from the first
  recorded XY. The first frames often belong to scripted entrance movement
  inside collision polygons. From the first free HUD observation within two
  seconds of the start, 167/179 tested door approaches had a path. The three
  stuck rooms had no paths from raw entrance XY and had paths to all 16
  logged doors from their grounded samples. The report JSON lists raw misses.
- The replay exported 18 directed dash links. The A_Combat08A lip crossing was
  observed in two visits with opposite room orientations. The learned link
  gives a dash on both offline lip starts. Initial approaches in that room
  still sometimes need the existing walk fallback to get to the lip.

| Room | Candidate routes | Blocked straight segments with a fully clear plan | Entire successful trails clear | Doors from grounded spawn |
| --- | ---: | ---: | ---: | ---: |
| A_Combat08A | 15/23 | 7/19 | 3/10 | 7/7 |
| A_Combat07 | 18/18 | 8/12 | 2/8 | 5/5 |
| A_Combat24 | 11/11 | 7/8 | 1/4 | 4/4 |

The largest regular combat raster was A_Combat24. Cached calls took
0.57 ms median, 2.79 ms p95 and 2.87 ms maximum. Loading the prepared map
cold took 7.18 ms. The two-log replay took 30.95 s with 827,670,528 bytes
maximum resident memory. Results are in the worktree's ignored
`runtime/geometry/walk-validation.json` and `validation.stdout`.
The three `A_Combat*-walk.png` comparisons were visually inspected and
decoded with `ffmpeg -v error -i "$file" -f null -`.

### Checks and live follow-up

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed
  all 526 tests in 6.04 s with the archived `agent3.jsonl` linked from the main
  checkout for the existing read-only integration test.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests`
  passed after removing an unused import caught on the first run.
  `git diff --check` passed.
- Live, check door interaction distance, controller motion near corners,
  pot/trap and attachment geometry, and whether the A_Combat08A dash starts
  and lands reliably on both orientations. The raw entrance misses and the
  12 other grounded combat door misses are open. No game launch, input, mod
  installation or save access took place during this handoff.

### Review round 1

- Door, pickup and fountain approaches require the caller's interaction radius
  and sight to the target. The door fallback also checks sight before pressing.
  Some door coordinates are inside their collision proxies. For those, the
  planner can use a free position immediately before a confirmed exit, within
  interaction range and matched to the same door ID and coordinates.
- Geometry includes visible lava and active blasts at the walk graph's
  clearances. SawTrap, SpearTrap, ArcherTrap and DartTrapEmitter use a visible
  bearing when provided and an emitter buffer otherwise. SpikeCube uses a
  circular buffer. Existing combat walk graph outputs are preserved.
- Every new leg is checked from the observed position. A change in position or
  hazards can trigger one correction. Failed targets then use trail and graph
  fallbacks for the rest of the visit. The live-measured `walk_to` code and
  constants are unchanged.
- Dash export requires free take-off and landing, penetration into a mapped gap
  and no blocking polygon intersection. It also requires a non-combat crossing
  or matching evidence from distinct visits. Both planning and execution reject
  wall crossings. **Zero of the prior 18 edges survived.** A_MiniBoss04,
  A_Combat14 and A_Combat11 each had one qualifying geometric crossing during
  combat without a confirming second visit. A_Combat08A has no validated gap
  polygon, so the old lip link is no longer exported.

The replay used the same two archived logs. Strict reach requires sight to the
raw target. Routes to independently identified interaction positions from
confirmed exit events are counted separately. These positions were extracted
from the replay logs, so the additional routes measure coverage of the archived
approach points and do not measure generalisation to unseen exits.

| Combat replay metric | db0ce28 | Review round 1 |
| --- | ---: | ---: |
| Candidate routes to a raw target | 530/574 | 323/574 |
| Additional routes to recorded door approach points | — | 102/574 |
| Blocked straight segments with a fully clear plan to the raw target | 258/400 | 95/400 |
| Entire successful trails clear | 81/228 | 41/115 |
| Successful-trail frames clear | 116,258/156,752 | 100,847/121,170 |
| Raw door targets reachable from the first recorded position | 32/194 | 5/194 |
| Raw door targets reachable from grounded spawn | 167/179 | 12/179 |
| Additional recorded approach points reachable from grounded spawn | — | 101/111 with points, 101/179 overall |

| Room | Candidate routes, old → strict + recorded | Clear plans on blocked straight segments, old → strict | Grounded doors, old → strict + recorded |
| --- | ---: | ---: | ---: |
| A_Combat08A | 15/23 → 10 + 5 / 23 | 7/19 → 2/19 | 7/7 → 2 + 5 / 7 |
| A_Combat07 | 18/18 → 9 + 0 / 18 | 8/12 → 1/12 | 5/5 → 0/5 |
| A_Combat24 | 11/11 → 2 + 2 / 11 | 7/8 → 0/8 | 4/4 → 0 + 2 / 4 |

Outside combat rooms, 6/7 old candidates became 0/7 strict and 5/7 via
recorded door approaches. The revised A_Combat24 cache timings were 0.54 ms
median, 1.44 ms p95 and 2.02 ms maximum. Cold load took 53.25 ms. The two-log
replay took 45.88 s with 860,438,528 bytes of maximum resident memory.
The three regenerated PNGs were opened and decoded with FFmpeg. A_Combat07
shows the archived track without a planned door route. None of the three
real PNGs has a certified dash leg. A synthetic test verifies violet dash
legs and red walk legs.

`python -m pytest -q tests` under the `hades` conda environment passed all
539 tests in 6.45 s. `python -m pyflakes scripts agent tests` and
`git diff --check` passed. Running the same planner test file against an
archived `db0ce28` tree yielded 15 expected failures and 8 passes.
No game run was performed. Grounded coverage remains incomplete, including
A_Combat07 and two A_Combat24 doors, and unobserved directional lanes
remain limited by the bridge's current trap rows.

### Review round 2

- A plan uses sight to select and verify the approach. Sight excludes blocking
  polygons containing the target and door-named meshes placed within 50 world
  units of a door. The observed Tartarus front meshes were 21.5–39.4 units
  from their anchors. Walking clearance still includes all those polygons.
  The door press uses the legacy distance of less than 260 units, and pickup
  and interactable fallbacks keep the caller's radius.
- Removed the recorded door approach and its 25-unit gate. The replay plans to
  the door coordinates using the current room's geometry and visible hazards.
- Restored the legacy known-landing dash and its input timing. Planned dash
  legs check the measured link length along the current controller heading,
  exclude the target door's meshes, and check the banks, gap and live hazards.
- A missing or failed geometry route now runs the original fallback sequence
  with the original per-step caps, within the overall door budget if supplied.
  A stalled geometry walk caches its failure for the visit. A leg that expires
  while making progress can retry.
- BlastCubeFused contributes the blast circle only while visibly fusing. The
  far-side fixture places the door inside a collision polygon and checks that
  the plan ends across the wall on the door side.

In live029 and live030, 123/123 confirmed exit stances passed the runtime
arrival predicate, including 117/117 in combat rooms. The archived exit
event does not give a door ID. This count identifies a confirmed stance by
the last visible, out-of-combat HUD position and a unique lit door within
260 units. Candidate replay still uses the 240-unit planning radius for doors.
The per-room counts are in the ignored `runtime/geometry/walk-validation.json`.

| Combat replay metric | db0ce28 | Review round 1 | Review round 2 |
| --- | ---: | ---: | ---: |
| Candidate routes | 530/574 | 323/574 strict | 485/574 |
| Blocked straight segments with a fully clear plan | 258/400 | 95/400 strict | 239/400 |
| Entire successful trails clear | 81/228 | 41/115 | 81/228 |
| Successful-trail frames clear | 116,258/156,752 | 100,847/121,170 | 116,258/156,752 |
| Doors reachable from the first recorded position | 32/194 | 5/194 strict | 32/194 |
| Doors reachable with sight from grounded spawn | 167/179 | 12/179 strict | 167/179 |

Successful trails use the db0ce28 definition again. A track must enter the
candidate's radius, and for doors the closest door at the exit event within
260 units must match. This restores the 113 trails lost to the sight filter.
Outside combat rooms, 6/7 candidates and 6/6 grounded door approaches routed.

| Room | Candidate routes | Blocked straight segments with a fully clear plan | Doors reachable with sight from grounded spawn | Confirmed exit stances in range |
| --- | ---: | ---: | ---: | ---: |
| A_Combat07 | 18/18 | 8/12 | 5/5 | 4/4 |
| A_Combat08A | 15/23 | 7/19 | 7/7 | 5/5 |
| A_Combat24 | 6/11 | 4/8 | 4/4 | 2/2 |

The 12 remaining grounded combat-room misses were six in A_Combat13 and
six in A_Combat14. No archived dash edges met the export criteria. The three
comparison PNGs were regenerated, opened and decoded with FFmpeg. All three
show a planned walking route. A_Combat08A still relies on the legacy fallback
when the hero needs the lip dash.

A_Combat24 was the largest regular combat raster. Cached planning took
0.90 ms median, 3.14 ms p95 and 3.62 ms maximum. Cold load took 54.30 ms.
The replay took 46.76 s with 850,624,512 bytes maximum resident memory.

The full conda suite passed 546 tests in 6.34 s. Pyflakes on `scripts agent tests` and
`git diff --check` passed. The revised planner test file produced 13 failures
and 17 passes when run against 62500f8. An initial full run caught a legacy
parser schema change. Door positions now go into the prepared planner map
only. Rebuild the maps in the checkout used for the live check. Gameplay and
the live A_Combat08A exit remain unverified.
