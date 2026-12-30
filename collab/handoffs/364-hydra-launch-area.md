# 364: launch area for Hydra Wave-Maker heads

Status: CLOSED without a change (0 to 2 HP a visit to be gained)
Owner: Gemini Helium

## Goal

Find out whether the area in which the launches of the Hydra's Wave-Maker heads (`HydraHeadWavemaker` and `HydraHeadImmortalWavemaker`, room `B_Boss01`) count as seen may be widened, following handoff 304 and the user's rule of 2026-12-27 (`AGENTS.md`). If the check holds and the gain is worthwhile, widen it.

## Finding

No code change is made, for two reasons:

1. **There is no 800 by 400 launch gate on Hydra heads in the current code.**
   - In `mod/AgentBridge.lua`, `WideLaunchUnits` (`SplitShotUnit`, `SplitShotUnitElite`) is only passed to `cueOnScreen(x, y, launchUnit)` for `AB.SplitShotEvents`. `HydraHeadWavemaker` and `HydraHeadImmortalWavemaker` are exported in `Sections.units` with no `cueOnScreen` call at all; their `firedAgo` and `windup` are always sent while they are alive and drawn.
   - In `agent/env/camera_view.py`, `CueView.launch_seen` (800 by 400) is only called for Soul Catchers (`agent/policy/heuristic.py:10217`). `CueView.apply` filters enemy `firedAgo` and `windup` with `cue_box(hero, view, last)` (`half=None`), which already widens the left, right and bottom edges to the HUD insets from handoff 171 (the same insets as `inLaunchPicture` in handoff 304).
   - In `agent/env/shot_view.py`, `BOX = (810, 350)` gates where an estimated flying wave has a row (gate 1 of 163), not where the caster launched it.
   - Adding Hydra heads to `WideLaunchUnits` in `mod/AgentBridge.lua` would therefore change nothing. Handoff 348 (`runtime/analysis/348/report.md`, section 4 point 4) counted hits outside 800 by 400, but 800 by 400 is not what gates these heads.

2. **Widening the only tighter edge (the 450-unit top cap in `cue_box`) fails the gain bar and crops the heads.**
   - `agent/env/lightning.py` caps the top of `cue_box` at 450 units above the picture centre (`CAMERA_HALF_HEIGHT = 450.0`), while `B_Boss01` zooms out to half-extents around 1063.5 by 598 up to 1340 by 753.5.
   - On the 11 post-327 visits (`live130` to `live133`), replaying `ShotView` and `HeuristicPolicy` with the top edge of `CueView` widened to `halfHeight - 200` gives 1 extra dash (11 HP, **1.00 HP/visit**). Widening to `halfHeight - 150` (which admits the same 5 hits as `halfHeight - 115`) gives 2 extra dashes (22 HP, **2.00 HP/visit**), both on `HydraHeadImmortalWavemaker` and **0** on `HydraHeadWavemaker`. Both are below the 3 HP/visit threshold in the brief.
   - On full-resolution clip stills near the top edge, both heads stand on a long neck with their skull, eyes, horns and health bar above the jaw/ground point, so at 122 to 166 units from the top edge the head is cropped by the top edge (and in the centre by the `LERNIE, THE BONE HYDRA` boss bar). At `top_margin = 115`, `HydraHeadImmortalWavemaker` also lets through 2 launches under the 85-unit camera centre error (68.4 and 81.4 units from the top edge).

## Change

None. No file under `mod/` or `agent/` was modified.

## Check

Scripts live in `runtime/analysis/364/`: `audit.py`, `frames.py`, `replay_gain.py`.

### 1. Recorded launches (`live124` to `live128`, `live130` to `live133`, `B_Boss01`)

`800` is `min(800, halfWidth - 100)` by `min(400, halfHeight - 115)`. `cue_box` is the active `CueView` box (left `max(100, 2*w*160/1920)`, right `100`, top `min(450, h - 115)`, bottom `max(115, 2*h*110/1080)`). `wt115` is `cue_box` with the top also widened to `h - 115`. `wt150` and `wt200` use top margins 150 and 200. Launches are deduplicated by probe `seq` and checked across all `obs.view` rectangles within 0.10 game seconds before and after the launch.

| Session | Visits | Kind | Total | Eligible w/ view | In `800` | In `cue_box` (added vs `800`) | In `wt115` (added vs `cue_box`) | `wt150` | `wt200` | In full rect |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live124 | 2 | Wavemaker | 15 | 15 | 2 | 5 (+3) | 6 (+1) | 6 | 6 | 9 |
| live124 | 2 | ImmortalWavemaker | 87 | 87 | 43 | 52 (+9) | 71 (+19) | 57 | 54 | 78 |
| live125 | 1 | Wavemaker | 16 | 15 | 6 | 6 (+0) | 6 (+0) | 6 | 6 | 8 |
| live126 | 3 | Wavemaker | 14 | 14 | 6 | 8 (+2) | 8 (+0) | 8 | 8 | 9 |
| live126 | 3 | ImmortalWavemaker | 224 | 224 | 81 | 130 (+49) | 197 (+67) | 189 | 165 | 210 |
| live127 | 3 | Wavemaker | 51 | 50 | 20 | 27 (+7) | 27 (+0) | 27 | 27 | 32 |
| live128 | 3 | Wavemaker | 22 | 22 | 6 | 6 (+0) | 7 (+1) | 6 | 6 | 9 |
| live130 | 3 | Wavemaker | 31 | 28 | 6 | 9 (+3) | 11 (+2) | 11 | 11 | 16 |
| live130 | 3 | ImmortalWavemaker | 96 | 96 | 32 | 53 (+21) | 59 (+6) | 58 | 55 | 85 |
| live131 | 3 | Wavemaker | 24 | 24 | 5 | 8 (+3) | 9 (+1) | 9 | 9 | 12 |
| live131 | 3 | ImmortalWavemaker | 97 | 97 | 48 | 66 (+18) | 88 (+22) | 88 | 86 | 89 |
| live132 | 2 | Wavemaker | 24 | 24 | 9 | 13 (+4) | 14 (+1) | 14 | 14 | 16 |
| live133 | 3 | Wavemaker | 23 | 23 | 7 | 9 (+2) | 10 (+1) | 10 | 9 | 12 |
| **Total** | **23** | **Wavemaker** | **220** | **215** | **67** | **91 (+24)** | **98 (+7)** | **97** | **96** | **123** |
| **Total** | **23** | **ImmortalWavemaker** | **504** | **504** | **204** | **301 (+97)** | **415 (+114)** | **392** | **360** | **462** |

Smallest distances to each picture edge across the plus/minus 0.10 s view window (`left, right, top, bottom`), and count under 85 units:

| Kind | Group | n | Min (L, R, T, B) | Under 85 | Missing before/after view | Unknown frame in window | All views in window pass |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |
| Wavemaker | `cue_box` (all) | 91 | (228.3, 104.1, 265.4, 145.6) | 0 | 0 | 0 | 24/24 added |
| Wavemaker | `cue_box` to `wt115` | 7 | (405.9, 1133.3, 126.8, 1190.7) | 0 | 0 | 0 | 7/7 |
| ImmortalWavemaker | `cue_box` (all) | 301 | (300.4, 104.6, 250.5, 438.8) | 0 | 0 | 0 | 94/97 added |
| ImmortalWavemaker | `cue_box` to `wt115` | 114 | (423.2, 119.7, 68.4, 1151.2) | 2 | 0 | 0 | 110/114 |

All 5 ineligible launches of `HydraHeadWavemaker` had their owner absent from `anchor.enemies`. Zero eligible launches lacked `obs.view`.

### 2. Body geometry and clip check

I inspected 13 contact sheets (16 frames at 0.5 s step) and 6 full-resolution stills (`960x540`) under `runtime/analysis/364/`, covering both kinds, 7 sessions (`live124`, `live126`, `live127`, `live128`, `live130`, `live131`, `live133`) and all four sides. No frames were copied out of `runtime/`. `live083` was not opened. The clip lags the log by roughly 3.5 to 4.5 s.

- **Side (`HydraHeadWavemaker`) near edges:** the head sits on a long bony neck; at the ground point (`x, y`), its skull, eyes, horns and health bar extend above the jaw/mouth (roughly 200 world units up in `live127:4311`). At the bottom and left/right edges the full head and magenta waves remain clear. At the top edge (`126.8` to `165.5` units), only the lower jaw tip and magenta wave flash appear; the eyes, crest and health bar are cut off above the frame.
- **Main (`HydraHeadImmortalWavemaker`) near edges:** the large head sweeps horizontally across the top of the arena, with its ground point near the snout/upper jaw and its crest and horns rising above it. At the left and right edges the face and wave volley show clearly (the back of the crest clips on the right at `104.6`). At the top edge (`68.4` to `148.0`), the crest and horns clip at the top edge and behind the `LERNIE, THE BONE HYDRA` boss health bar (which occupies the thin middle strip at the very top).

| Session | Seq | Kind | Weapon | Group | Side | Clip | Min edge (L/R/T/B) | What shows |
| --- | ---: | --- | --- | --- | --- | --- | ---: | --- |
| live128 | 3568 | Wavemaker | HydraRoar | `cue` to `wt115` | top | room_0077.mp4 | 126.8 (top) | Full still: only lower jaw tip and wave crescent show; skull, eyes, horns and bar cut off |
| live133 | 2556 | Wavemaker | HydraRoar | `cue` to `wt115` | top | room_0054.mp4 | 156.1 (top) | Full still: only lower jaw/teeth and roar flash show; eyes, crest and bar cut off |
| live130 | 1135 | Wavemaker | HydraRoar | `cue` to `wt115` | top | room_0024.mp4 | 191.1 (top) | Contact sheet: whole face and magenta waves visible below the boss bar |
| live130 | 5568 | Wavemaker | HydraRoar | `cue` to `wt115` | top | room_0125.mp4 | 259.3 (top) | Contact sheet: whole head, jaws and waves fully visible |
| live126 | 1609 | ImmortalWavemaker | HydraRoarVolleyInsideOut | `cue` to `wt115` | top | room_0024.mp4 | 68.4 (top) | Contact sheet: visible on approach, horns/top clipped at launch (`under 85`, Death Defiance) |
| live124 | 4009 | ImmortalWavemaker | HydraRoarVolleyInsideOut | `cue` to `wt115` | top | room_0096.mp4 | 81.4 (top) | Contact sheet: mostly cropped behind the boss bar; jaw and wave burst show |
| live130 | 3778 | ImmortalWavemaker | HydraRoarVolleyRight | `cue` to `wt115` | top | room_0074.mp4 | 111.6 (top) | Contact sheet: face and waves visible; crest/horns clipped at top edge |
| live126 | 4934 | ImmortalWavemaker | HydraRoarVolleyLeft | `cue` to `wt115` | top | room_0083.mp4 | 120.2 (top) | Full still: jaws, eyes and volley clear below boss bar; upper crest and horns clipped |
| live127 | 5135 | Wavemaker | HydraRoar | `800` to `cue` | left | room_0103.mp4 | 228.3 (left) | Contact sheet: full head and waves clear to the right of the boon tray |
| live127 | 4311 | Wavemaker | HydraRoar | `800` to `cue` | right | room_0079.mp4 | 104.1 (right) | Full still: full skull, horns and waves clear on right edge (neck rises above `+`) |
| live133 | 3888 | Wavemaker | HydraRoar | `800` to `cue` | bottom | room_0085.mp4 | 145.6 (bottom) | Contact sheet: full head, horns and waves clear above bottom HUD |
| live131 | 3456 | ImmortalWavemaker | HydraRoarVolleyLeft | `800` to `cue` | left | room_0060.mp4 | 300.4 (left) | Contact sheet: full head and sweeping volley clear of the boon tray |
| live126 | 1421 | ImmortalWavemaker | HydraRoarVolleyLeft | `800` to `cue` | right | room_0024.mp4 | 104.6 (right) | Full still: face, eye and volley clear; back of crest/neck clipped on right edge |

The two small desktop overlay figures on the lower right (already noted in handoff 304) appear in these recordings and did not cover any of the 13 launches above.

### 3. Policy gain since `live130` (11 post-327 visits)

All 8 post-327 Roar hits that were outside 800 by 400 and inside `cue_box` (88 HP) already had `firedAgo` admitted inside `cue_box` 0.97 to 1.68 s before impact.

Only 5 post-327 Roar hits (55 HP) had their launch above `dy = -450` and at least 115 units from the top edge (`live130/22984`, `live130/70189`, `live130/115371`, `live131/62741`, `live133/52761`). All 5 were at least 165.5 units from the top edge, so `wt150` and `wt115` admit the same 5 hits. (Three further hits were above `dy = -450` and closer than 115 units: `live130/70189` at `110.7`, `live133/86635` at `109.9`, `live133/52761` at `18.0`.)

Replaying those 5 visits with `ShotView`, `HeuristicPolicy(HeuristicConfig(**cfg))` and `UnstickPolicy`, patching only `camera_view.cue_box`'s top edge (leaving `ShotView`'s gate 1 box untouched):

| Variant | Visits | New hits with `_hydra_roars` | Extra dashes in `[-0.45, -0.05] s` | Extra-dash HP/visit | Side Wavemaker extra dashes |
| --- | ---: | ---: | ---: | ---: | ---: |
| `w200` (top `h - 200`) | 11 | 2 (22 HP) | 1 (11 HP: `live131/62741`, `-0.41 s`, ImmortalWavemaker) | **1.00** | 0 |
| `w150` (top `h - 150`) | 11 | 3 (33 HP) | 2 (22 HP: `live130/70189`, `-0.29 s`; `live131/62741`, `-0.41 s`, both ImmortalWavemaker) | **2.00** | 0 |

In `live130/22984`, total dashes dropped from 33 to 32 under `w150`. On `live130/115371` (`top = 259.3`), `ShotView` already emitted 3 `roar` rows in base. On `live133/52761` (`top = 165.5`), base already had 16 `_hydra_roars` frames. Note also that the `live131/62741` extra dash at `-0.41 s` is earlier than the dash i-frame window.

Across all 23 visits (`live124` to `live128`, `live130` to `live133`), hits between `dy = -450` and `h - 115` totalled 7 hits (74 HP) for `HydraHeadImmortalWavemaker` and 4 hits (44 HP) for `HydraHeadWavemaker`.

Because no code changed, no test suite or `pyflakes` run was needed.

## Live check

Not applicable until a code change is made. If widening the top edge of `cue_box` for Hydra heads is ever revisited after the side-head due-roar change (363) and the main-head volley facing fix (348 section 4 point 1) have run live:

- Base (`live130` to `live133`, 11 visits): 5 Roar hits (55 HP, 5.00 HP/visit) launched above `dy = -450` with at least 115 units to the top edge; 8 further hits (88 HP) already inside `cue_box`.
- Pass (if a later top-widening is tried, over at least 10 visits): fewer than 2.5 HP/visit from Roars launched between `dy = -450` and the chosen top margin, with zero dashes triggered by a head whose body was off the top of the screen.
- Revert: any cue accepted when the head is out of view on the clip, or no drop in Roar HP/visit after 10 visits.

## Open

- `runtime/analysis/348/report.md` section 4 point 4 should not be read as saying an 800 by 400 launch gate in `mod/AgentBridge.lua` blocks Hydra Roars; `cue_box`'s 450-unit top cap is the only edge tighter than the HUD-inset picture.
- On `HydraHeadImmortalWavemaker`, the larger Roar losses remain the volley facing bug noted in 348 section 4 point 1 (using live `enemy["angle"]` instead of facing before the sweep) and the `HydraLavaSpit` warning decals (356).
