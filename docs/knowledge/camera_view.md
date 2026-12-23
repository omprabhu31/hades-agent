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

### Live check of the scale (live076, 2026-12-15)

The first session with `info.camera` settles the scale at zoom 0.88. The
export read base zoom 0.88 at the median of every Asphodel combat room
(0.8846 at most, in B_Combat01). The picture shift between two moments
when the hero was still, divided by the hero's displacement, gives the
scale without labels. The 10 Asphodel clips checked (9 combat, 1
mini-boss) gave 9 usable results and one, a B_Combat10 clip, with no
usable shift. The expected value is `0.5 * zoom` (960-pixel clips of the
1920-unit logical screen): 0.440 at 0.88 and 0.425 in B_MiniBoss01. The
eight usable combat clips gave X medians of 0.418 to 0.442 pixels per
unit (seven of them 0.439 to 0.442) and Y medians of 0.435 to 0.439.
B_MiniBoss01 gave 0.425 and 0.420. The half extents are therefore 1091 by 614 at zoom 0.88,
that is 960 / zoom by 540 / zoom. The earlier pairs (984 and 1161 to
1205) were measurement error. The filter's 550 / zoom height is about 10
units too tall, which the margin absorbs.

The export also showed, over every logged combat observation:
`trackingPlayer` was false, the latest lock or pan target was the hero in
ordinary rooms, mini-boss rooms and all five Fury fights, and
`dynamicZoom` stayed near 0.6 whatever the base zoom.

The centre was still open here: many Tartarus clips gave shifts well below
the expected scale. The next section settles it.

### Where the camera stops at a room edge (handoff 162, 2026-12-19)

The recorded clamp requests explain the missing shift. Phase correlation
between successive clip frames gives the camera's movement. Over 1 s windows
it was compared with the movement of a modelled centre, in 62 clips of
live086, live089 and live090 (a 63rd, an A_Combat03 clip, failed time
alignment). The model has no fitted parameter:

    if the hero is outside the region and SoftClamp > 0:
        centre = hero + SoftClamp * (P - hero)
    if SoftClamp <= 0:
        centre = P

This is a static reading of `Camera::ApplyClamp` at `0x10035bbb0` (hull
branch `0x10035c6d5`, rectangle branch `0x10035c660`), not a live
measurement. `P` is the hero's position projected onto the clamp region:

- Three or more clamp points (most of Tartarus, Elysium): the polygon in
  the order of the points as given. The engine uses an even-odd test and
  the nearest point on the edges. It builds no convex hull.
- Two or fewer points (Asphodel, A_Boss01, a few Tartarus rooms): the
  rectangle they span, shrunk by half a view on each side. Half a view is
  `floor(size / zoom) * 0.5`.

So with `SoftClamp` 0.75 the camera follows a quarter of his movement beyond
the region. With 0 (Asphodel) it stops at `P`. In windows where the model moves the
centre off the hero by more than 40 units, the error in the camera's
displacement was:

| Rooms | Windows | Hero-centred, median / 90% | Model, median / 90% |
| --- | ---: | --- | --- |
| Tartarus, hull (live090) | 7,972 | 34 / 117 | 22 / 74 |
| Tartarus, hull (live089, live086) | 8,266 | 33 / 144 | 16 / 80 |
| Elysium, hull | 8,238 | 9 / 69 | 7 / 36 |
| Tartarus, two points | 34 | 90 / 138 | 24 / 52 |

The two-point case rests on few windows. No compared Asphodel clip reached
its edge by this measure. There the hero-centred view is right to a median of
1 to 11 units. These are errors in movement, not in absolute position.

Over the active decisions of live084 to live095 the modelled centre is less
than 50 units from the hero in 83%, at least 100 units in 12% and at least
300 units in 1.9%. It always moves back towards the middle of the room, so
what the view loses lies on his wall side.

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

## Attack cues

`CueView` in `agent/env/camera_view.py` runs at the start of the heuristic's
`act`, before the pose clock. It removes `windup`, `firedAgo`,
`beamFiredAgo` and `leaping` from enemies outside the lightning inset (910 by
450 around the hero), and estimated Brimstone rows nobody saw fire. Positions,
facing and health stay. It is separate from `filter_offscreen_enemies` above,
which removes whole rows outside a box padded outwards and stays off: that
one must not lose a drawn target, this one must not use an undrawn pose.

An attack counts from when the player first saw it:

- A pose already running when its enemy enters view starts at age 0 and then
  advances normally. The bridge exports an age, but not whether the drawing
  shows it, and some poses are loops. If the player saw that same pose
  earlier, it keeps its age.
- A launch passes only if the enemy was in view when it happened, also after
  it leaves view and comes back.
- An enemy that was not exported at the previous decision (a spawn, the first
  decision in a room) keeps its exported ages.
- What a policy site learned from a visible cue runs on after the enemy
  leaves view. An estimated beam that was seen also lasts until it ends. A
  beam that enters view while it fires keeps its full age, an exception that
  none of the recorded beams used.

Effect on timings: a release predicted from a pose that was entered late
comes out late by the unseen part (for example Megaera's first beam tick, by
up to her 0.5 s charge). A launch in view then corrects it. Reflexes that only
need the pose to be present (lunges, whirls, bolts) start at once. The length
of such a pose is unknown (`late`), so the Hydra's two dart attacks are then
told apart by its health alone (3 of 49 recorded poses).

**Since handoff 171** the box follows the picture where `obs.view` is known:
100 units inside its right edge, 110 of 1,080 pixels inside the bottom, where
the health bar and coins are, and 160 of 1,920 pixels inside the left, where the boon icons (to 100 px) and their "+N" badge (to
154 px) are drawn at a fixed size. The top stays at 450 units, or 115 inside
the picture. The 910 by 450 below is what holds without a picture.

HUD edges measured in seven live096 clips, on a 1920 by 1080 picture: boon
icons x 0 to 100 and y 246 to 806; health and call bars x 46 to 372, the top 86
px above the bottom edge; Death Defiance pips 110 px above it; coins 110 px wide
at the bottom right.

### Why the inset and not the whole picture

In the recorded decisions of live084 to live095, 74,047 enemy rows inside the
inset had a pose or a launch at most 0.3 s old. None was outside the modelled
picture and 17 were within 50 units of its edge.

Beyond the inset but within 1067 by 600, about 98% of the cues have their
centre in the modelled picture. That overstates what can be read. Eleven
frames were inspected at the predicted positions. The attacker was clear in
the two at the side with margins of 82 and 55 units, and in the two at the
bottom. In the six near the top edge the body was cropped, hidden by the boss
bar or not recognisable, because it stands above its ground point. One at the
left edge (21 units) was behind the boon column.

A wider box is therefore defensible at the sides (960 / zoom - 100) and the
bottom (540 / zoom - 50), but not at the top. In replay it returned 50 of the
327 dashes the inset loses, so the inset is the default. Handoff
171 widened those sides once the bridge sent the picture itself.

## Alecto's saw pose

The general filter above decides whether Alecto's `AlectoWhipShotCharge` pose
is in view. Her centre must be within 910 world
units horizontally and 450 vertically of Zagreus. Camera clamps at the arena
edges can shift the rendered view relative to this hero-centred rectangle.

The six-second saw window starts at the first in-view decision for a sighting.
A single glimpse of the animation does not establish its elapsed time. The
window keeps running on game time if the pose or Alecto goes out of view.
A pose seen again after a gap counts as a new sighting.
