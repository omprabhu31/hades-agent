# Offline Hades room geometry

The macOS room files contain placed collision geometry. The parser reads all 169 `SGB1` files in the installed build, comprising 178,791 placements. Eight of the 177 files use older layouts. After correcting placement flips and the angle sign, applying the engine's authored height cutoff and aligning rooms by visible doors, 1.17% of hero samples in combat-capable rooms overlap a candidate blocker. The export supports offline inspection and route hypotheses. An active walkability map still needs validation against room state and movement.

## Placement and definitions

`Content/Maps/<Room>.map_text` is JSON with group labels, hierarchy, visibility and counts. The corresponding `Content/macOS/Maps/<Room>.thing_bin` holds the actual placements, including graphics, collision objects and objects used by scripts. In the installed 02/07/2022 build, the first 12 bytes of the supported format are the four-byte `SGB1` magic, a little-endian 32-bit record offset (12) and a little-endian 32-bit record count. A record has a presence marker, a prefix with a variable-length list of linked IDs, optional strings, a group list, and the placement data below. Strings use a one-byte presence marker and, when present, a 32-bit byte count followed by the string.

| Field | Byte offset and encoding |
| --- | --- |
| Body `Angle` | Record start + 12, float32 degrees. `SkewAngle` is a separate rendering field. |
| `AttachToID` | Record start + 20 + 4 × linked-ID count, int32. Zero denotes no attachment in the installed SGB1 files. |
| `Collision` | Record start + 26 + 4 × linked-ID count, one byte. The linked-ID count is at record start + 16. |
| `FlipHorizontal`, `FlipVertical` | One byte each at end of the optional editor label + 12 and + 13, immediately before the group count. |
| Object ID, X, Y | At the placement identity after the variable-length prefix. The ID is a uint32, then two other bytes, then X and Y as float32 at identity + 6 and + 10. |
| Definition name | Optional string at identity + 14. |
| `OffsetZ` | float32 at end-of-name, followed by a separate float32. |
| Per-instance collision points | uint32 count at end-of-name + 8, then pairs of float32 X and Y. A non-empty list supplies the instance shape. |
| Instance `Scale` | float32 at end-of-name + 12 + 8 × point count. |

The offsets were checked against the installed executable's `MapData::LoadMapThings` and `ReflectionHelper::GetPropertyInfo<MapThingDef>`. The loader stores `AttachToID` in field `0x60` at `0x10009a6ef`, `Collision` in `0xb8` at `0x10009a746`, the flips in `0x5c` and `0x5d` at `0x10009a8de` and `0x10009a8f9`, and `OffsetZ` in `0x4c` at `0x10009ac0a`. `Thing::InitMapThing` converts body `Angle` from degrees, adds placement Z and multiplies by the instance scale at `0x100228d2d`–`0x100228d60`. `Thing::SetupGeometry` reads the instance point vector when present.

Most shapes come from `Game/Obstacles/*.sjson`. Look up the record's name, resolve `InheritFrom`, and read the effective `Thing.Points`, `RotateGeometry`, `StopsUnits` and `Scale`. `ClearPoints` clears inherited points. The projection scales each local vertex by the definition and instance scales, negates local X for `FlipHorizontal` and local Y for `FlipVertical`, then rotates by `-Angle` when `RotateGeometry` is enabled. Finally, it adds the placement X and Y. In `Thing::SetupGeometry`, the flips reflect each vertex about the placement position at `0x1002273d0` and `0x100227450`. The sign mask at `0x1002274af` negates the body angle before the call to `Polygon::Rotate` at `0x1002274e7`. The source `Thing.Offset` is a sprite offset. Applying it to the footprints increased overlaps in the offline comparison. The projection uses authored position and scale, so it omits parent motion, engine-generated bounds for shapes without points and scripted collision changes.

Worked examples from the installed build

- A_Combat08A object 487825 is a `_Impassable_Tile64Iso` with identity at `0x2260f`, position `(3760.768, 7790.508)`, no per-instance points and scale `1.091105` at `0x22643`. The inherited diamond from `Game/Obstacles/Graybox.sjson:682` gives a right vertex at `(3830.599, 7790.508)`.
- A_Combat08A object 487789 has body angle `269.509°` at `0x21304`, identity at `0x21347` and scale `0.515787` at `0x21387`. Its definition inherits the rotating oval in `Graybox.sjson:5`. The flip bytes at `0x21324` are both zero. Rotating local vertex `(338, -38)` by `-269.509°` at the stated scale and adding centre `(5023.337, 8143.808)` gives `(5041.443, 8318.306)`.
- A_Combat08A's `TartarusWallBrick11` object 486826 has horizontal and vertical flip bytes `1, 0` at `0x1b836`. The first vertex `(-1715, -569)` from `Tartarus.sjson:3236` projects to `(3984.172, 7678.134)` after negating local X.
- A_Combat04's `TartarusWallBrick05` object 485403 has identity at `0xb818` and a point count of four at `0xb846`. The first local point is `(-2500, -810)`. Scale `0.092138` at `0xb86a` and world centre `(5671.749, 3324.377)` put that vertex at `(5441.404, 3249.745)`.

The older `D_Traversal01` to `D_Traversal06` and `RoomTreasure01` to `RoomTreasure02` files fail at byte 0. Their leading words are 12 and 9 respectively, and their strings use a different length encoding. The parser rejects them without emitting a partial map. All rooms in the two validation logs use the supported layout.

## Blockers and gaps

- **Walking blockers.** A placed obstacle with `Collision` enabled and an effective polygon is a candidate. Explicit `StopsUnits = false` removes it. Missing `StopsUnits` does occur on wall definitions, so the candidate export keeps those with collision enabled. Invisible logic objects are excluded, with an exception for the `_Impassable*` proxies used to author physical boundaries. Objects with `Life.DieOnCollision` are excluded as transient. For example, `TartarusSpiderWeb01` has points but breaks on contact. See `Game/Obstacles/Tartarus.sjson:4010`.
- **Elevation.** `Thing::InitThing` at `0x1002281d4` and `Thing::InitMapThing` at `0x100228d41` add definition and placement `OffsetZ` to the stored Z. `GridManager::RegisterObstacle` retains `StopsUnits` only if stored Z is at or below `MaxCollisionZ` (`0x100381556`–`0x100381564`). `GridManager::DetectCollisions` repeats that check at `0x100385a33`–`0x100385a3f`. `ObstacleData` initialises `MaxCollisionZ` to 150 at `0x10037e1dc`, and the definition can override it. The export uses the authored Z sum as an estimate, records positive sums and attachment IDs, and puts candidates above the cutoff in `elevated_polygons`, outside the ground audit. Positive Z below the cutoff can still block. Parent motion and runtime Z can change the result.
- **Overhead gable.** In A_Combat09, `TartarusGable03` object 480099 has `OffsetZ = 960.593` at `0x250e` and attaches to cornice 480098. Its XY footprint covers part of the approach to exit 480738. Retaining elevated polygons yields 1,495 overlaps from 8,477 samples in this room. The gable alone accounts for 1,388 of those, and 107 remain after applying the cutoff.
- **Short collision proxies.** The three `*_UnitsOnly_Short` or `*UnitsOnly_Short` graybox definitions inherit a polygon and use `Tallness = 1` and `StopsProjectiles = false`. The export treats these as **candidate** gaps, blocked for walking. A_Combat07 contains four. The tall variants show why `StopsProjectiles = false` alone cannot identify a gap. The unit-only tile base still inherits tallness of 9,999,999. See `Game/Obstacles/Graybox.sjson:572–840`.
- **Pits and lava.** `TartarusTerrainPit01` inherits `StopsUnits = false` from `1_BaseTerrainTile` and has no collision points. Its visible artwork therefore does not encode the obstacle boundary. Asphodel `LavaTile` and its variants have unit footprint definitions and `StopsUnits = false`. Lava is a traversable hazard. See `Game/Obstacles/Tartarus.sjson:4517`, `Game/Obstacles/1_DevObstacles.sjson:218`, and `Game/Units/Enemies.sjson:4405–4470`.
- **Dash validation.** A_Combat08A has 288 blocking candidates and zero identifiable short proxies. Prior live work recorded dashes across the door-platform gap. The files do not establish which segments of its boundaries are dashable. A crossing also requires a reachable landing within the applicable range. The base `RushWeapon` uses `BLINK`, `WeaponRange = 300` and `BlinkMaxRange = 400`, and `BlinkWeapon::Fire` calls `Thing::CalcValidLocationOnVector` in the installed executable. See `Game/Weapons/PlayerWeapons.sjson:7–56`. [Prior live result](../../collab/LOG.md#L112)

## Bridge alignment and validation

X increases right and Y increases down in the exported world plane, in the same units as the bridge's `GetLocation` X and Y. The bridge rounds to one decimal place. The canonical A_Combat08A door 430012 has identity at `0x3710` and source position `(4368.7686, 7750.8403)`. It appears at `(4368.8, 7750.8)` in both logs. In `live030`, it also appears at `(2709.9, 7750.8)`, consistent with reflection about X ≈ 3539.33. `Scripts/RoomManager.lua:203–209` and `5069–5075` show the room flip option, and `ObstacleManager::Create` in the executable reflects placement X while preserving Y. Door 2000086 appears in both logs and has no matching placement ID in this room file. [Bridge coordinate source](../../mod/AgentBridge.lua#L88)

`--audit` streams both logs and tests each finite hero position against the ground blocking candidates. The raw check uses the canonical map directly. The aligned check matches visible door IDs and Y values to placements. For reflected visits, it maps the logged hero X back using the sum of observed and stored door X. One matching door can propose a reflection axis. Consistent anchors corroborate it, and a frame with conflicting or missing anchors retains the last usable orientation within the visit. All 321,389 samples in the combat-capable rooms had an alignment, including samples before and after combat. Across all room groups, 50 of 106 distinct log/room/door/position observations match directly, 43 are consistent with the door-based reflection rule and 13 lack a matching placement ID.

The combat totals cover regular chambers, minibosses, the boss, RoomSimple01 and RoomOpening. Both RoomSimple01 and RoomOpening have combat observations in each log. The baseline uses the same room names and samples and the parser from commit `34b3db9`.

| Combat-room samples | Hero samples | Raw overlaps | Door-aligned overlaps | Baseline aligned |
| --- | ---: | ---: | ---: | ---: |
| `live029` | 44,758 | 2,296 (5.13%) | 930 (2.08%) | 1,767 (3.95%) |
| `live030` | 276,631 | 16,997 (6.14%) | 2,824 (1.02%) | 10,295 (3.72%) |
| Both logs | 321,389 | 19,293 (6.00%) | 3,754 (1.17%) | 12,062 (3.75%) |

| Combat room, both logs | Hero samples | Raw overlaps | Door-aligned overlaps |
| --- | ---: | ---: | ---: |
| A_Boss01 | 1,022 | 1 (0.10%) | 1 (0.10%) |
| A_Combat01 | 4,308 | 876 (20.33%) | 66 (1.53%) |
| A_Combat02 | 6,402 | 676 (10.56%) | 177 (2.76%) |
| A_Combat03 | 24,102 | 1,196 (4.96%) | 207 (0.86%) |
| A_Combat04 | 7,284 | 819 (11.24%) | 227 (3.12%) |
| A_Combat05 | 5,950 | 560 (9.41%) | 170 (2.86%) |
| A_Combat06 | 5,824 | 232 (3.98%) | 142 (2.44%) |
| A_Combat07 | 5,451 | 1,738 (31.88%) | 159 (2.92%) |
| A_Combat08A | 20,552 | 999 (4.86%) | 160 (0.78%) |
| A_Combat09 | 8,477 | 107 (1.26%) | 107 (1.26%) |
| A_Combat10 | 11,304 | 3,194 (28.26%) | 219 (1.94%) |
| A_Combat11 | 1,866 | 301 (16.13%) | 59 (3.16%) |
| A_Combat12 | 6,001 | 134 (2.23%) | 94 (1.57%) |
| A_Combat13 | 11,909 | 210 (1.76%) | 81 (0.68%) |
| A_Combat14 | 20,650 | 1,609 (7.79%) | 202 (0.98%) |
| A_Combat15 | 10,937 | 1,234 (11.28%) | 127 (1.16%) |
| A_Combat16 | 10,149 | 490 (4.83%) | 210 (2.07%) |
| A_Combat18 | 4,021 | 943 (23.45%) | 66 (1.64%) |
| A_Combat19 | 1,043 | 106 (10.16%) | 43 (4.12%) |
| A_Combat20 | 2,067 | 1 (0.05%) | 1 (0.05%) |
| A_Combat21 | 9,186 | 1,374 (14.96%) | 254 (2.77%) |
| A_Combat24 | 11,453 | 62 (0.54%) | 62 (0.54%) |
| A_MiniBoss01 | 6,903 | 464 (6.72%) | 100 (1.45%) |
| A_MiniBoss04 | 10,299 | 1,318 (12.80%) | 171 (1.66%) |
| RoomOpening | 109,253 | 475 (0.43%) | 475 (0.43%) |
| RoomSimple01 | 4,976 | 174 (3.50%) | 174 (3.50%) |

A_Combat08A dropped from 1,600 overlaps (7.79%) to 160 (0.78%). A_Combat24 dropped from 545 (4.76%) to 62 (0.54%). A_Combat07 still has 159 (2.92%). House rooms appear separately in the CLI. Of 6,115 DeathArea samples, 2,522 overlap (41.24%). Of 4,114 DeathAreaBedroom samples, 509 overlap (12.37%). The Contractor's conditional items can change visibility and collision in both rooms, so their static footprints are especially unreliable. See `Scripts/DeathLoopData.lua:742,1184,2999` and `Scripts/RoomEvents.lua:1047–1120,1199`.

The rate counts frames, including repeated positions and scripted transitions. It cannot detect a missing barrier where the hero never went. Three spot checks illustrate different reasons for a remaining overlap.

- **Door transition.** In A_Combat08A, `live029` frames 15451–15473 intersect proxy 487817 after the `leave_room` event at frame 15435. The trace moves through exit 430012 towards `(4569.0, 7460.6)`. `LeaveRoomPresentation` disables obstacle collision for the scripted walk when a nearby `HeroExit` exists. See `Scripts/RoomPresentation.lua:1106–1150`.
- **Dash.** In A_Combat09, a `RushWeapon` fire first appears at `live030` frame 53864. The hero is inside proxy 486333 at frame 53865 and outside it again at 53866, moving from `(6295.0, 5070.0)` through `(6295.0, 4992.8)` to `(6295.0, 4887.5)`. The fire ledger is used here only to classify the archived trace.
- **Suspect polygon.** In RoomSimple01, the canonical trace remains inside `TartarusCornice03` 431362 at `live029` frames 2158–2163 during combat, with five distinct positions and no new dash or recorded damage near the crossing. The file marks this cornice attached to 431363. A mismatch between the exported footprint and active collision is plausible. The trace cannot resolve whether attachment or another runtime property caused it.

Run from the checkout root

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.room_geometry A_Combat08A --audit
```

This writes `runtime/geometry/A_Combat08A.json` and `runtime/geometry/A_Combat08A.png`. The preview uses grey for ground blocking candidates, blue for short gap candidates, mint for hero samples outside blockers, red for overlaps and yellow for observed doors. It uses the door-aligned frame and crops around the observed area. Dark areas only indicate the absence of a ground candidate. The rerun took 11.75 s and used 122,404,864 bytes maximum resident memory with the conda invocation. It read installed files and archived logs offline. [Parser and audit](../../scripts/room_geometry.py)

## Path-planning implications

The research export needs live checks of which polygons correspond to visible terrain and which active room objects retain collision. Rule 5 permits geometry the player can see or has already observed. A full map file includes off-screen placements, invisible logic and objects changed by scripts. The parser emits collision candidates, which the out-of-combat planner below uses as a testable hypothesis.

The cheapest next step for A_Combat08A is to extend the existing walk graph with explicit, directed dash edges learned from confirmed, visible dash traversals. This can use the existing door anchors and room-visit traces. It needs an observed landing and provides no coverage for an unvisited gap. A room-by-room visual check can then validate candidate static footprints. Engine probes could reduce that manual work if a read-only point query is exposed for visible terrain. The current Lua `IsLocationBlocked` callers pass object IDs, and the line-of-sight probe needs live validation. A screen-derived floor mask would observe the current arrangement directly, at the cost of camera calibration, occlusion handling and segmentation. [Existing graph](../../agent/macro/walkgraph.py), [geometry notes](../plan.md#L48)

## Second review (Grok, 2026-11-28): what the remaining overlaps are, and what the export omits

- The 3,754 door-aligned overlaps in combat rooms are not all door transitions. 2,629 (70.0%) are at or after `leave_room` in that visit; 84 (2.2%) are within 5 frames of a dash that is not an exit; 30 come only after `room_cleared`; 1,011 (26.9%) are none of those. In A_Combat08A: 106 exit, 10 dash, 1 after clearing, 43 other, of 160. Part of the "other" share may be wrong or scripted polygons; a planner should be validated room by room.
- Placements whose names are not in `Game/Obstacles/*.sjson` are omitted: breakable pots (1,255 across the 169 maps), lava tiles (702, `StopsUnits = false`), traps (`PhalanxTrap`, `SpikeTrap`, `AxeTrap` and others), whose definitions live in `Game/Units/Enemies.sjson`. Pots and traps are visible and block or hurt; a planner must take them from the bridge's live rows and must never treat a missing polygon as walkable floor.
- 93 collision placements have scale 0 and no points and are skipped.
- A planner must also mirror by the door axis (two thirds of mirrored combat samples take their axis from a single door), ignore `elevated_polygons`, not treat short proxies as proven dash lanes, and drop scripted states (`CollideWithObstacles = false` in the leave-room presentation near a hero exit; Contractor items in the House).

## Out-of-combat planner

Prepare the local maps before the live check. Run this from the checkout that
will drive the game. The log-only command below reproduces the historical replay.

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner \
  runtime/logs/live029.jsonl runtime/logs/live030.jsonl
```

The command reads the installed maps and writes the planner maps, replay
summary and three comparison PNGs to the ignored `runtime/geometry/`
directory. The macro loads and caches prepared maps on demand. The
`room_geometry` research CLI can also draw candidate footprints. The
static build below can merge these log-derived anchors and dash links.

Rebuild the main checkout's prepared maps after merging projectile clearance
support. The validator command above adds the per-obstacle
`stops_projectiles` flag. Older maps retain conservative wall behaviour until
rebuilt.

The planner uses 25-unit cells with 20 units of provisional hero clearance.
Elevated polygons are excluded and ground-level attachments retain their
blocking footprints. A visible door anchors the room orientation. An approach
uses a goal within interaction range and with sight to the target's XY.
Sight disregards blocking footprints that contain the target and, for doors,
door-named meshes placed within 50 world units of the target. In the replay,
the matching front meshes were 21.5–39.4 units from their anchors. Both
footprints keep their full walking clearance. Rebuild prepared maps to include
the door mesh positions used by this check.

The macro checks each leg from the observed position and can replan once
around a corner or new hazard. On a failed geometry approach it tries the
original straight walk, followed by the legacy fallbacks for that target.
Door presses use the original distance of less than 260 world units. A
stalled geometry approach is skipped for the rest of the visit. A walk
that times out while making progress can try geometry again.

The route search is bounded to a box of 32 cells (800 units) round the
start and target. When that finds nothing, the macro planner searches
again over the whole mapped room, but only on floor enclosed by the
mapped walls and pits, so it never routes round the outside of an open
map, and for at most 60,000 cell expansions. Live070b showed why: in
A_Combat11 the hero ended combat on a pit-edge ledge at (3823, 8341), and
the only way to either door looped east to x = 4838, past the box's
edge at column 185 (handoff 073).

A door walk that fails is counted per visit. The next `take_door` call
plans afresh from the new pose (the per-visit failure cache is cleared
for that room), prefers the lit door with the fewest misses and, if the
direct plan fails again, walks back towards the room's mapped start
and plans from there. The run loop gives each door attempt a quarter of
the 240 s room window, so several such attempts fit before the stall
guard. An Asphodel boat room uses the same miss count. Lit boats with
fewer misses are tried first, and within one count a dry route still
comes before a route that walks the magma. A boat with no mapped route
is skipped, so a later boat can still be chosen.

Live obstacles include plates, axe sweeps, pots, lava and active blasts.
Directional traps use the visible bearing when the row carries one, with
a buffer around the emitter when the row gives only its position. SpikeCube
uses a circular buffer. The bridge's trap rows currently omit facing, so
the replay cannot reconstruct a full lane from those rows alone.

Directed dash links require two free banks, a segment that penetrates a
mapped gap and clearance from blocking polygons. One out-of-combat
observation or matching observations across visits can certify a link. The
macro checks the recorded segment, its live heading and hazard clearance
before issuing the dash, and then verifies the landing. The A_Combat08A
lip lacks a confirmed gap polygon in the current export.

The replay reconstructs target opportunities from visible observations.
There are no archived macro call records with exact target and start times.
PNG legend and colours are grey for candidate blockers, blue for gap
candidates, mint for the archived track, red for planned walk legs, violet
for dash legs and yellow for the target.

### Static maps across the four biomes

Run from the checkout that will use the maps.

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner --all-rooms --sweep
```

The build scans the installed A, B, C and D placement files and the two
Tartarus opening rooms. It prints the map counts and reports individual files whose format it cannot read.
`--sweep` checks each authored entrance against every placed exit and writes
`runtime/geometry/connectivity.json`. For ordinary entrances it starts at
the closest authored HeroEnd, where the scripted move hands control back.
For boat entrances it uses the authored start or a nearby dry pose, as in
handoff 043. The sweep counts every planned gap or lava traversal and lists
pairs with no route or more than two crossings.

Add archived log paths to the build command to merge observed door anchors
and measured dash links into the emitted maps and run the walk replay.
`--asphodel` still builds the Asphodel set on its own.

The static anchors come from the exit group and placed obstacle types
defined as exits in `Scripts/ObstacleData.lua`. Matching visible door or
breakable IDs can align a new room visit, including mirrored rooms. The
export includes the visible static placement and omits rewards and room
selection logic.

For a static pit dash the planner needs a short collision proxy between
two banks. It infers candidate floor by excluding the exterior of the
authored collision enclosure. It tries the eight controller headings and
requires a free takeoff, a clear wall corridor and hero clearance on
enclosed floor over the full 225–420 unit landing span. It charges the
usual dash cost and only considers a static crossing after the ordinary
route search fails. The driver checks the same landing span from the
observed takeoff, corrects an unsafe takeoff where possible and replans
from a safe observed landing. Open contours and missing proxies
can leave genuine crossings unrecognised. A floor mask inferred this way
cannot account for scripted collision changes. Existing maps and measured
dash links retain their prior checks.

The connectivity sweep reports both planner coverage and coverage under
the live driver’s crossing rules. The live driver enables non-lava gap
dashes in Tartarus only. Both counts come from offline planning.
