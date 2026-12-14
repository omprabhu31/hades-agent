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

Without camera fields, the tool uses the legacy hero-centred approximation
only in the Fury rooms. The fixture uses the inherited `ZoomFraction = 0.9`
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
