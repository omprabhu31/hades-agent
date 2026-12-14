# Camera view diagnostics

`info.camera` records script requests and engine readings for offline clip
comparison. A request describes what the script asked the camera to do. The
rendered centre can lag the request, follow a weighted group or be constrained
by the room. The export is logging-only.

## Sources

Script references below are to the installed Hades macOS build. The bridge
wraps the camera commands already called by the game and records successful
calls. The load wrapper clears the request history before a map transition, and
snapshots also check run and room identity. Room-start calls made before the
bridge's load callback remain available.

| Field | Source and meaning |
| --- | --- |
| `zoom` | `GetCameraZoom({})`, read by `Scripts/EventPresentation.lua:2274` before the Styx fountain presentation. |
| `dynamicZoom`, `trackingPlayer` | `GetCameraDynamicZoom` and `IsCameraTrackingPlayer` appear in `docs/engine_cfuncs.txt:83` and `:154`. A missing, failed or unexpected-type query leaves the field absent. The tool retains dynamic zoom for inspection while the relationship to base zoom awaits live measurement. |
| `heroId`, `width`, `height`, `time` | The hero ID is the same ID passed to `LockCamera` in `Scripts/RoomPresentation.lua:31`. Logical screen size comes from `Scripts/UIData.lua:2499–2500`. Snapshot and request times use the bridge's `_worldTime` clock. |
| `room.zoomFraction`, `room.clampIds`, `room.softClamp`, `room.ignoreClamps`, `room.cameraWalls` | The room supplies its zoom and clamp configuration in `Scripts/RoomPresentation.lua:15–25`. `Scripts/RoomManager.lua:2122–2124` checks whether to create camera walls. On House maps, the bridge uses `CurrentDeathAreaRoom`, set by `DeathAreaRoomTransition` (`Scripts/DeathLoop.lua:234`), which passes it to `SetupCamera` (`:219–228`, called at `:250`). The actual clamp request may use default IDs. |
| `lock`, `pan`, `position`, `targets` | `lock` and `pan` are the last requests of each kind. `position` identifies the latest positioning request (`lock`, `pan`, `UnlockCamera` or `HaltCamera`). Lock and pan requests preserve supplied IDs, offsets, timing and options. See the boss lock in `Scripts/EventPresentation.lua:2064`, the offset and retargeting examples in `Scripts/RoomPresentation.lua:1273,1286`, and a multi-target lock at `:6513`. Unlock and halt appear in `docs/engine_cfuncs.txt:384,135`. `targets` holds live world positions for the latest lock or pan. A pan also records `points` at request time for comparison. |
| `zoomRequest` | The last `FocusCamera` or `AdjustZoom` request, including the supplied fraction and transition settings. See `Scripts/RoomPresentation.lua:6514,133`. |
| `clamp`, `softClamp`, `walls` | Latest set or clear clamp request, any subsequent soft-only override, and the latest wall creation or removal request. See `Scripts/RoomPresentation.lua:25,1381,2338,2781,3848`. Clamp requests include available world positions of their markers. The native clamp and wall geometry still needs to be inferred from footage. |

## Checking a clip

Use `scripts/camera_view_check.py RUN --clip ROOM_STEM --sample MEDIA_SECONDS
--offset OFFSET_SECONDS --frames-dir DIRECTORY`. Repeat `--sample` for
another frame. Sample images with the same names are replaced on each run.
The tool reads the bridge path from `meta.json` or `--log`. It accepts
finished records from `clips.jsonl` and reports partial and gap
markers when present. Use contiguous footage for calibration.

Work out the offset from a visible HUD health change and the matching
`info.heroHealth` change. Subtract the log time since the clip record's start
from the frame's media time. Use a change near the sample because the offset
can drift. See [the lightning calibration](lightning_warnings.md) for the
original procedure. `--tolerance` controls how far the nearest observation
can be from the aligned time. Check the reported alignment delta before
labelling a frame.

Inspect the extracted image and label identifiable enemies by bridge ID.
A label file maps media seconds to IDs and booleans, for example
`{"95.797": {"510595": true}}`. Use `true` if the enemy is drawn and
`false` if you can establish its absence. Omit ambiguous IDs. Pass the same
samples and offset with `--labels FILE` to compare against the predicted
rectangle. The tool lists disagreements and label IDs missing from the
matched observation.

The model divides the logical screen size by base zoom. It centres the
rectangle on the hero when the engine reports hero tracking. It includes a
script offset if the current request addresses only the hero. Otherwise it
uses the live position and offset of the latest settled single lock or pan
target. A pan without `Retarget` can still follow the hero after settling
(`Scripts/RoomPresentation.lua:1004–1009`), so the request-time point is
diagnostic only. The tool declines to estimate during known transitions or
when there is neither confirmed hero tracking nor a resolved single target.
When a script omits the duration it uses the bridge's existing Well settling
assumption of 0.3 s. `--centre-offset X Y` lets a
reviewer test a measured correction in world units. Dynamic zoom, clamps,
tethering, lag and screen shake can affect the actual result. A sprite may
cross the boundary before its centre does, or be hidden behind scenery.

## Archived fixture and live calibration

Without camera fields, the tool reports the measured ordinary combat box
in supported rooms or the legacy hero-centred approximation in Fury rooms.
The Fury fixture uses the inherited `ZoomFraction = 0.9`
(`Scripts/RoomDataTartarus.lua:310,428,525`), giving approximately 1066.7 by
600 world-unit half extents. For lightning rows it separately reports
membership in the documented 910 by 450 inset. In live071's `room_0024`,
Alecto (ID 510595) was drawn at media times 95.797 and 95.864 s. With offset
2.997 s, the fixture predicted that her centre was inside both times and
both sampled lightning centres fell inside the inset.

A recording with the new fields is still needed. Check hero and boss locks,
pans, room edges and zoom changes, including frames with enemies entering
and leaving the image. Measure the centre error and the contribution of
dynamic zoom and clamp geometry before using the rectangle for filtering.

## Ordinary combat calibration from live075

Six clips from the first live075 run supplied 30 inspected combat frames
and 94 enemy labels. Five frames came from each clip, including compact
Tartarus arenas and the larger Tartarus and Asphodel layouts. The labels
refer to a recognisable sprite or a clipped part of it. Ambiguous IDs,
spawn effects and occlusion were omitted. One frame in B_Combat06 had no
enemy rows. The sample excludes bosses, fades, entrances and other
scripted presentations. The A_Boss02 fixture above is separate.

The clips are 960 × 602 at 15 fps. Measurements used the 480-pixel-wide
contact sheets with a 480 × 270 picture centred at approximately (240,
156). The HUD strips matched the first rendered health change to the
first bridge row with the new value. Offsets below are media time minus
the bridge time since clip start. Nearest-row discrepancies were at most
0.025 s in 29 of the 30 combat samples and 0.067 s in A_Combat12 at 10.2 s
during a hit. The HUD transition itself adds roughly one video or bridge
frame of timing uncertainty.

Half extents came from the median pixel/world separation on each axis,
using pressure-plate centres in A_Combat04 and A_Combat12 and identified
enemy ground contacts or shadows in the other rooms. The centre estimate
uses the visible hero's ground contact relative to the picture centre,
with the adopted scale. Square brackets give the observed range, which
includes annotation and alignment noise. A single measurement has no
observed spread. The tall and airborne sprites in Asphodel make its
vertical scale particularly uncertain.

| Room and clip | Zoom | Offset (s) | Frames | Drawn / absent | Measured half extents X, Y (world units) | Centre offsets X, Y (world units) |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| A_Combat17, `room_0002` | 0.95 | 2.366 | 5 | 21 / 10 | 997 [984, 1011], 598 [557, 605] | +27 [25, 29], +41 [34, 47] |
| B_Combat05, `room_0007` | 0.88 | 3.900 | 5 | 3 / 11 | 1200 [1161, 1205], 551 [510, 736] | +11 [-55, 18], 0 [-23, 32] |
| B_Combat06, `room_0008` | 0.88 | 3.800 | 5 | 5 / 2 | 984, 624 (one pair) | 0 [-5, 45], +5 [5, 28] |
| A_Combat12, `room_0010` | 0.90 | 3.411 | 5 | 10 / 0 | 1008, 604 (one pair per axis) | +7 [4, 13], +18 [-5, 32] |
| A_Combat04, `room_0011` | 0.95 | 3.219 | 5 | 18 / 0 | 1015 [967, 1015], 561 [533, 568] | +4 [4, 8], -4 [-112, 13] |
| A_Combat02, `room_0017` | 0.85 | 3.925 | 5 | 9 / 5 | 1202 [1161, 1243], 622 [617, 628] | +47 [-5, 99], -43 [-120, 34] |

Zoom sources are `Scripts/RoomDataTartarus.lua` at the
`A_Combat02`, `A_Combat04`, `A_Combat12` and `A_Combat17` entries, and
`Scripts/RoomDataAsphodel.lua` at `BaseAsphodel`, inherited by B_Combat05
and B_Combat06. `Scripts/RunData.lua:83–84` substitutes the room's
`ZoomFractionSwitch` when console menus are enabled.

Pooling the pairs at unit zoom gives median half extents of 964 × 534
and observed ranges of 866–1060 × 448–648. The samples do not resolve a
systematic vertical stretch relative to the horizontal scale and the
logical 16:9 viewport. The 18 usable hero anchors give median offsets
(+9, +7), with ranges [-55, 99] horizontally and [-120, 47] vertically.
An offset fitted to a moving frame combines camera lag, tether, clamps,
screen shake and the estimate of the ground contact. For example, at
15.4 s in A_Combat02 the hero sits about 21 pixels left and 25 pixels
below picture centre in the contact sheet. A constant offset cannot
explain both that frame and the near-centred 17.2 s frame in the same
room. These clips cannot isolate the clamp boundary or dynamics.

The policy estimate uses the rounded scales `960 / zoom` and
`550 / zoom` with the hero as centre. In order from zoom 0.85 to 0.95,
the nominal boxes are 1129 × 647, 1091 × 625, 1067 × 611 and 1011 × 579
in world-unit half extents. The nominal box separates 93 of 94 labels.
The miss is an armoured ranged enemy drawn against the lower edge of
A_Combat17 at 40.2 s, with its logged centre 66 units beyond the box.
In B_Combat05, the upper-edge SpreadShotUnit is absent at 20.8 s and
drawn at 21.8 s. Its logged vertical displacement changes from -651 to
-486 units. Both observations agree with the nominal 625-unit half
height.

The filter pads each world edge outward by 250 units for camera motion
and partial sprites. It retains all 66 drawn labels and removes 14 of
28 absent labels. The outward allowance favours preserving a visible
target in the uncertain edge band. The farthest absent centre retained
in the labelled set was 247 units outside the nominal box. These are
in-sample comparisons and the sample has little horizontal boundary
coverage at the smaller zooms. The margin needs the live 099 checks
before enabling the filter.

The box is provisional, not a calibration of record. At the single zoom
0.88 the horizontal pairs disagree: B_Combat05 gave 1161 to 1205 and
B_Combat06 gave 984, against a nominal 1091 (a spread of about 220 world
units, the size of the margin). The screen has a fixed shape, so one
scale per zoom is expected, and the short pixel separations behind these
pairs (56 to 94 pixels in `room_0007`, one 60-pixel pair in `room_0008`)
carry roughly 100 world units of error each; that noise, rather than a
room-specific view, is the likely cause, but these clips cannot show it.
A rectangle chosen to match B_Combat06 alone would drop enemies that
B_Combat05 shows drawn, so the filter keeps the recall-first margin. The
live 099 export (`info.camera`) must settle the 0.88 width before the
flag is switched on.

### Reproducing the comparison

The local evidence under `runtime/analysis/camera/` in the main
checkout contains `labels_*.json`, the frame contact sheets, HUD strips,
`sample.txt`, `fit.py` and `calibration_results.txt`. The selected frames
and their offsets are listed in `sample.py`. Use the label files with
`python -m scripts.camera_view_check` as above. For example, for
`room_0007` pass `--offset 3.9`, `--labels labels_0007.json` and
`--sample 20.8 --sample 21.8 --sample 22.4 --sample 23.2 --sample 24.8`.

`CombatConfig(filter_offscreen_enemies=True)` applies the estimate to
enemy rows in the raw and encoded policy observations and navigation.
The flag defaults to off. It only applies in supported ordinary
Tartarus and Asphodel combat rooms during gameplay. Boss, mini-boss,
unknown-room, loading and menu views bypass it. The bridge ledger is
preserved for scoring and diagnostics. Fury lightning keeps its own
calibrated inset. The next live comparison should sample camera clamps,
lag after dashes, scripted locks and partial sprites against
`info.camera` and the footage.

### Open-loop replay

The four live075 run directories share one bridge log.
`tests/offline_camera_replay.py` streams that log and matches the input
action records by bridge frame and wall time, following the Fury replay
pattern. It evaluates the current heuristic with the pre-filter view, the
default flag off and the flag on. Policy state is reset per room visit.
Movement-stall inference is disabled because the hero follows the
recording regardless of each policy's proposed action. Changed tuples
count movement, button or aim differences, including later differences
caused by changed policy state. The replay samples recorded action
frames, including macro frames in the other category. It does not
compare against the recorded applied inputs or simulate any room outcome.

| Room type | Decisions | Original enemy rows | Dropped rows | Decisions dropping rows | Dropped rows / decision | Changed off | Changed on |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Combat | 77,836 | 255,556 | 26,228 | 14,689 | 0.337 | 0 | 2,960 |
| Boss / mini-boss / Fury | 36,736 | 103,872 | 0 | 0 | 0 | 0 | 0 |
| Other | 4,803 | 9,253 | 0 | 0 | 0 | 0 | 0 |
