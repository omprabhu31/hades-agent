# Offline Hades room geometry

The macOS room files contain placed collision geometry. The parser reads all 169 `SGB1` files in the installed build, comprising 178,791 placements. Eight of the 177 files use older layouts. The export is useful for inspecting a room and proposing routes. In the two existing logs, 4.84% of hero samples still overlap a candidate blocker after aligning rooms by their doors. That rules out using the export as an authoritative walkability map.

## Placement and definitions

`Content/Maps/<Room>.map_text` is JSON with group labels, hierarchy, visibility and counts. The corresponding `Content/macOS/Maps/<Room>.thing_bin` holds the actual placements, including graphics, collision objects and objects used by scripts. In the installed 02/07/2022 build, the first 12 bytes of the supported format are the four-byte `SGB1` magic, a little-endian 32-bit record offset (12) and a little-endian 32-bit record count. A record has a presence marker, a prefix with a variable-length list of linked IDs, optional strings, a group list, and the placement data below. Strings use a one-byte presence marker and, when present, a 32-bit byte count followed by the string.

| Field | Byte offset and encoding |
| --- | --- |
| Body `Angle` | Record start + 12, float32 degrees. The render skew angle is a separate field. |
| `Collision` | Record start + 26 + 4 × linked-ID count, one byte. The linked-ID count is at record start + 16. |
| Object ID, X, Y | At the placement identity after the variable-length prefix. The ID is a uint32, then two other bytes, then X and Y as float32 at identity + 6 and + 10. |
| Definition name | Optional string at identity + 14. |
| Per-instance collision points | uint32 count at end-of-name + 8, then pairs of float32 X and Y. A non-empty list supplies the instance shape. |
| Instance `Scale` | float32 at end-of-name + 12 + 8 × point count. |

The offsets were checked against the installed executable's `MapData::LoadMapThings`. For example, the loader writes the collision byte to field `0xb8` at `0x10009a746`, and `ReflectionHelper::GetPropertyInfo<MapThingDef>` maps `Collision` to that field at `0x100236fe1`. The reflection entry for `Angle` maps to `0x44` at `0x100236fd0`. `Thing::InitMapThing` uses that field with the degrees-to-radians multiplier and applies the instance scale at `0x100228d5b`. `Thing::SetupGeometry` reads the instance point vector when present.

Most shapes come from `Game/Obstacles/*.sjson`. Look up the record's name, resolve `InheritFrom`, and read the effective `Thing.Points`, `RotateGeometry`, `StopsUnits` and `Scale`. `ClearPoints` clears inherited points. The projection scales each local vertex by the definition and instance scales, rotates it by the body angle when `RotateGeometry` is enabled, then adds the placement X and Y. The source `Thing.Offset` can be a large sprite offset. Applying it to the footprints increased overlaps in the offline comparison, so the export leaves it out. The projection also omits parent transformations, offsets in height, engine-generated bounds for shapes without points and runtime changes to collision.

Worked examples from the installed build

- A_Combat08A object 487825 is a `_Impassable_Tile64Iso` with identity at `0x2260f`, position `(3760.768, 7790.508)`, no per-instance points and scale `1.091105` at `0x22643`. The inherited diamond from `Game/Obstacles/Graybox.sjson:682` gives a right vertex at `(3830.599, 7790.508)`.
- A_Combat08A object 487789 has body angle `269.509°` at `0x21304`, identity at `0x21347` and scale `0.515787` at `0x21387`. Its definition inherits the rotating oval in `Graybox.sjson:5`. The projected first vertex is `(5002.244, 7969.646)`.
- A_Combat04's `TartarusWallBrick05` object 485403 has identity at `0xb818` and a point count of four at `0xb846`. The first local point is `(-2500, -810)`. Scale `0.092138` at `0xb86a` and world centre `(5671.749, 3324.377)` put that vertex at `(5441.404, 3249.745)`.

The older `D_Traversal01` to `D_Traversal06` and `RoomTreasure01` to `RoomTreasure02` files fail at byte 0. Their leading words are 12 and 9 respectively, and their strings use a different length encoding. The parser rejects them without emitting a partial map. All rooms in the two validation logs use the supported layout.

## Blockers and gaps

- **Walking blockers.** A placed obstacle with `Collision` enabled and an effective polygon is a candidate. Explicit `StopsUnits = false` removes it. Missing `StopsUnits` does occur on wall definitions, so the candidate export keeps those with collision enabled. Invisible logic objects are excluded, with an exception for the `_Impassable*` proxies used to author physical boundaries. Objects with `Life.DieOnCollision` are excluded as transient. For example, `TartarusSpiderWeb01` has points but breaks on contact. See `Game/Obstacles/Tartarus.sjson:4010`.
- **Short collision proxies.** The three `*_UnitsOnly_Short` or `*UnitsOnly_Short` graybox definitions inherit a polygon and use `Tallness = 1` and `StopsProjectiles = false`. The export treats these as **candidate** gaps, blocked for walking. A_Combat07 contains four. The tall variants show why `StopsProjectiles = false` alone cannot identify a gap. The unit-only tile base still inherits tallness of 9,999,999. See `Game/Obstacles/Graybox.sjson:572–840`.
- **Pits and lava.** `TartarusTerrainPit01` inherits `StopsUnits = false` from `1_BaseTerrainTile` and has no collision points. Its visible artwork therefore does not encode the obstacle boundary. Asphodel `LavaTile` and its variants have unit footprint definitions and `StopsUnits = false`. Lava is a traversable hazard. See `Game/Obstacles/Tartarus.sjson:4517`, `Game/Obstacles/1_DevObstacles.sjson:218`, and `Game/Units/Enemies.sjson:4405–4470`.
- **Dash validation.** A_Combat08A has 288 blocking candidates and zero identifiable short proxies. Prior live work recorded dashes across the door-platform gap. The files do not establish which segments of its boundaries are dashable. A crossing also requires a reachable landing within the applicable range. The base `RushWeapon` uses `BLINK`, `WeaponRange = 300` and `BlinkMaxRange = 400`, and `BlinkWeapon::Fire` calls `Thing::CalcValidLocationOnVector` in the installed executable. See `Game/Weapons/PlayerWeapons.sjson:7–56`. [Prior live result](../../collab/LOG.md#L112)

## Bridge alignment and validation

X increases right and Y increases down in the exported world plane, in the same units as the bridge's `GetLocation` X and Y. The bridge rounds to one decimal place. The canonical A_Combat08A door 430012 has identity at `0x3710` and source position `(4368.7686, 7750.8403)`. It appears at `(4368.8, 7750.8)` in both logs. In `live030`, it also appears at `(2709.9, 7750.8)`, consistent with reflection about X ≈ 3539.33. `Scripts/RoomManager.lua:203–209` and `5069–5075` show the room flip option, and `ObstacleManager::Create` in the executable reflects placement X while preserving Y. Door 2000086 appears in both logs and has no matching placement ID in this room file. [Bridge coordinate source](../../mod/AgentBridge.lua#L88)

`--audit` streams both logs and tests every observation with a room and a finite hero position against the candidate blocking polygons. The raw check uses the canonical map directly. The aligned check compares visible door IDs and Y values to placements and, for reflected visits, maps the logged X coordinates back into the canonical map using the sum of the observed and stored door X values. A single door only proposes the reflection axis. Frames without a known orientation use the canonical map. The audit found 226,468 canonical frames, 96,123 with inferred reflection and 12,609 without a usable orientation. Of 106 distinct log/room/door/position observations, 50 directly match to rounding tolerance, 43 are consistent with the door-based reflection rule and 13 have no matching placement ID.

| Logs | Rooms | Hero samples | Raw overlaps | Door-aligned overlaps |
| --- | ---: | ---: | ---: | ---: |
| `live029` | 26 | 48,177 | 4,123 (8.56%) | 2,719 (5.64%) |
| `live030` | 29 | 287,023 | 27,529 (9.59%) | 13,505 (4.71%) |
| Combined | 31 | 335,200 | 31,652 (9.44%) | 16,224 (4.84%) |

Across both logs, aligned overlaps were 1,600/20,552 (7.79%) in A_Combat08A, 159/5,451 (2.92%) in A_Combat07 and 545/11,453 (4.76%) in A_Combat24. The denominator includes frames during movement and room transitions, and repeated frames at the same position. The preview shows some crossings beyond the main floor, plus overlaps near walls and inside the room. A point overlap alone cannot identify a false collider, a dash or scripted movement. The calculation also cannot measure missed barriers where the hero never went. The raw and aligned rates both exceed the near-zero target.

Run from the checkout root

```sh
/opt/miniconda3/bin/conda run -n hades python -m scripts.room_geometry A_Combat08A --audit
```

This writes `runtime/geometry/A_Combat08A.json` and `runtime/geometry/A_Combat08A.png`. The preview uses grey for blocking candidates, blue for short gap candidates, mint for hero samples outside blockers, red for overlaps and yellow for observed doors. It uses the door-aligned frame and crops around the observed area. Dark areas only indicate the absence of an exported blocker. The audit took 11.29 s and used 124,092,416 bytes maximum resident memory with the conda invocation. It read the installed files and existing logs without running Hades. [Parser and audit](../../scripts/room_geometry.py)

## Path-planning implications

Keep the export offline until the lead checks which polygons correspond to visible terrain and which active room objects retain collision. Rule 5 permits geometry the player can see or has already observed. A full map file includes off-screen placements, invisible logic and objects changed by scripts. The parser emits collision candidates only and should have no policy caller while that validation is outstanding.

The cheapest next step for A_Combat08A is to extend the existing walk graph with explicit, directed dash edges learned from confirmed, visible dash traversals. This can use the existing door anchors and room-visit traces. It needs an observed landing and provides no coverage for an unvisited gap. A room-by-room visual check can then validate candidate static footprints. Engine probes could reduce that manual work if a read-only point query is exposed for visible terrain. The current Lua `IsLocationBlocked` callers pass object IDs, and the line-of-sight probe needs live validation. A screen-derived floor mask would observe the current arrangement directly, at the cost of camera calibration, occlusion handling and segmentation. [Existing graph](../../agent/macro/walkgraph.py), [geometry notes](../plan.md#L48)
