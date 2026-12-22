# 166: The cue box follows the camera

Status: DONE, awaiting review
Owner: Claude (implementation subagent)
Branch: `fix/166-view-centre`

## Goal

Every gate that withholds a cue, and the optional off-screen enemy filter, is
centred where the camera is, without passing hidden values to the policy.

## Context

162 centred its 910 by 450 inset on the hero. At a room edge the camera stops
or lags, so the picture is not centred on him. `docs/knowledge/camera_view.md`
is being edited in 165, so the findings are here.

## Scope

`mod/AgentBridge.lua`, `agent/env/{camera_view,lightning,combat}.py`,
`agent/policy/{heuristic,elysium_splitter,petrify_shots}.py`, tests, this file.
Not touched: the probe 163 block, `scripts/shot_probe_report.py`,
`tests/test_shot_probe.py`, `docs/knowledge/camera_view.md`.

## Report

**The mod changed.** The next live session needs it reinstalled. The change
reads game state and writes only to `AgentBridge`, which `SaveIgnores` lists.

### Design

1. **Source.** `obs.view = { x, y, halfWidth, halfHeight }`, nothing else.
   No script call returns the centre: in the executable the only script
   functions that return camera values are `GetCameraZoom`,
   `GetCameraDynamicZoom` and `IsCameraTrackingPlayer`. The mod therefore
   computes the centre with the engine's clamp rule (`Camera::ApplyClamp`) from
   the lock, pan and clamp requests it already records. Reading the executable
   again agreed with the lead's formula and added three details:
   - A rectangle smaller than the picture gives its far side, not its middle.
   - A rectangle with no width or no height does not clamp.
   - A clamp request without `SoftClamp` means 0, a hard stop.
2. **When it is sent.** Only when the camera has settled on one target, without
   an offset, and every clamp marker was located. A settled lock on another
   unit gives the picture round that unit. A pan or lock in progress, a pan to
   another unit, several targets, `UnlockCamera`, `HaltCamera`,
   `ClearCameraClamp`, a load or a failed query send nothing.
3. **When it is missing.** The stricter of two boxes: the inset round the hero,
   cut to the inset of the last view of this room visit. If the visit has had
   no view, only the hero's box is left, as in 162.
4. **Where it is used.** `CueView` (with estimated beams), Fury lightning and
   its dash-landing check, the Splitter and petrify gates, the death-lob check,
   `enemy_view`, and the mod's 800 by 400 gate (traps, launches, Brimstone,
   magma landings, split shots). `stadiumSpear` keeps its 480 by 240 box round
   the hero, which is far inside the picture.
5. **Old logs.** `rendered_view(info.camera, hero)` in
   `agent/env/camera_view.py` rebuilds `obs.view` for scoring and tests. The
   policy never calls it. A test compares it with the Lua version.

### Margin

The box stays 910 by 450, and now also at least 100 units (sides) and 115 (top
and bottom) inside the picture. That second limit only matters above zoom 0.95.
Measured error of the modelled centre, as camera movement over 1 s windows in
which the model puts the centre over 40 units from the hero:

| Clips | Windows | Hero-centred, median / 90% | Model, median / 90% |
| --- | ---: | --- | --- |
| Asphodel, 9 clips | 2,523 | 26 / 116 | 4 / 19 |
| Tartarus and Furies, 6 clips | 3,482 | 77 / 184 | 17 / 71 |

The worst single clip had 85 at 90%, so 100 covers it. This error includes clip
timing: two of the Tartarus clips are as far out away from the edges.

Cost: among rows with a pose or a launch at most 0.3 s old, 9,006 are still
withheld although their ground point is on the modelled picture (Tartarus
3,772, Asphodel 4,785, Elysium 419, opening room 30). That is the 162 inset,
which was kept because bodies are cropped near the top edge.

### Asphodel edges in clips

One still per clip at a large offset (177 to 422 units), nine clips of live084,
live089, live090, live093, live094 and live095. The hero's feet were within
about 33 units of the predicted point in six. In one he was about 50 units off
on each axis. In two he was hidden by a column or an effect. The hero-centred
view would be wrong by the whole offset. All nine offsets are horizontal.

### Replay, main against branch

181,082 decisions of live084 to live095 (live085 has no input trace), with room
geometry loaded and the view rebuilt from `info.camera`. The replay is open
loop: it shows what is pressed, not whether a dodge works. A cue is one attack
field of one enemy in one decision. Brackets give decisions.

| Rooms | Decisions | Changed | Cues now withheld | Cues now passed | Dashes | Swings |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Tartarus | 75,644 | 507 | 572 (517) | 2,458 (2,164) | 1,403 -> 1,404 | 5,798 -> 5,793 |
| Tartarus mini-bosses | 13,058 | 29 | 191 (176) | 375 (363) | 293 -> 294 | 1,756 -> 1,756 |
| A_Boss01, Megaera | 9,935 | 210 | 0 | 415 (368) | 427 -> 429 | 812 -> 809 |
| A_Boss02, Alecto | 8,978 | 57 | 43 (37) | 173 (159) | 458 -> 458 | 492 -> 492 |
| A_Boss03, Tisiphone | 8,619 | 113 | 42 (42) | 74 (69) | 406 -> 408 | 310 -> 310 |
| Asphodel | 40,461 | 11 | 3 (3) | 34 (22) | 865 -> 865 | 3,016 -> 3,016 |
| Asphodel mini-bosses | 4,743 | 34 | 145 (145) | 55 (52) | 151 -> 146 | 663 -> 664 |
| B_Boss01, Hydra | 9,590 | 0 | 0 | 0 | 183 -> 183 | 1,097 -> 1,097 |
| Elysium | 5,960 | 23 | 48 (42) | 139 (124) | 127 -> 127 | 470 -> 471 |
| C_Boss01, Theseus | 392 | 0 | 0 | 0 | 20 -> 20 | 37 -> 37 |
| Opening room | 3,702 | 0 | 0 | 0 | 26 -> 26 | 267 -> 267 |
| All | 181,082 | 984 | 1,044 (962) | 3,723 (3,321) | 4,359 -> 4,360 (-16, +17) | 14,718 -> 14,712 (-49, +43) |

Lightning rows passed: 4,240 -> 4,221.

Of the rows with a fresh cue that only the hero's box let through, none had its
ground point off the modelled picture: 25 were within 50 units of its edge and
228 elsewhere in the margin. So in these logs 162 used no cue from beyond the
picture by ground point, only cues in the uncertain margin. The larger effect
is cues a player can see and the agent was missing.

No view was available in 7,672 decisions, 457 of them with a cue. Nearly all
are the 2 s pan on entering a room, before any view is known. All 596 cue rows
the hero's box lets through there are also inside the modelled box. In the
clips, 32 decisions with a cue during that pan had the camera 15 units from the
hero at the median and 59 at 90%. Early in the pan it can be several hundred
units off, but few cues exist then.

### Verification

- The 78 files `tests/test_*.py` in four parallel parts, with
  `HADES_TEST_RUNTIME` set: 2,471 passed, 23 skipped.
- `python -m pyflakes scripts agent`: clean.
- With the view ignored in `cue_box` and in the mod's gate, the new tests fail.

### Unverified and open

- The mod has not run in the game. In the first live session check that
  `obs.view` is present in combat and equals `rendered_view(info.camera, hero)`.
- The effect of the mod's own 800 by 400 gate can't be replayed: the logs hold
  only what the old gate let through.
- Styx: no active decision in these logs, so its clamps are unchecked. The
  Elysium polygon was checked by 162 only, with an equivalent formula.
- Vertical Asphodel offsets, a boss lock and the 1.1 zoom during a fight were
  not checked against clips.
- The offline replay scripts in `tests/` do not add the rebuilt view, so on old
  logs they use the hero's box.
- `scripts/live_move_test.py` acts at import and matches pytest's `*_test.py`
  pattern. A bare `pytest` in a checkout with `runtime/logs/CURRENT` would focus
  the game and send input. Always pass `tests`. It should be renamed or given a
  main guard. In this task a mistyped command imported it once. It stopped at
  the missing log file, before any input, and the game was not running.

## Lead changes after the reviews (Grok and Antigravity, both approve with changes)

- Fury lightning kept the last view for one decision only, so a longer camera
  move fell back to the hero's box. The environment now carries it through the
  room visit, as `CueView` and the bridge do.
- The Splitter and petrify gates take no last view, and don't need one: the
  poses and launches they read have already passed `CueView`. The death-lob
  check is no cue gate; it tells a unit that left the picture from a dead one.
- The bridge works the view out only for traps whose aim is exported.
- `rendered_view` returns None for a malformed record instead of raising.
- `scripts/live_move_test.py` now acts only when run as a script (main, 158f482).
- Still so: before the first view of a visit (the entry pan) the hero's box
  applies alone.
