# 107: Calibrate the on-screen box from existing clips; off-screen enemy filter behind a flag
Status: DONE (merged f1467c4, 2026-12-14; filter off until the live camera export settles the box)
Owner: Codex

## Goal
Measure, from the footage we already have, which world rectangle around the hero is drawn on screen in ordinary (hero-tracking) rooms, with its error, so that the policy can stop seeing enemies a player could not see (rule 5, 098 finding 7). Then provide the filter that applies it, switched off by default until a live session checks it against the 099 camera export.

## Context
- 099 (`collab/handoffs/099-camera-view-export.md`, `docs/knowledge/camera_view.md`, `scripts/camera_view_check.py`) added `info.camera` to the bridge and an offline checker. That export has never been logged: 099 was merged during live075 and the mod was not reinstalled, so `runtime/logs/live075.jsonl` (2.4 GB) has no `"camera"` key. This task therefore calibrates without it.
- Existing hero-centred model: `agent/env/lightning.py:56-58` and `docs/knowledge/lightning_warnings.md` (ZoomFraction 0.9 in the Fury rooms, half view about 1066 by 600 world units, less a 150-unit lag margin). It was calibrated on Fury rooms only and assumes world y maps to screen y at the same scale as x. Both assumptions need checking: other rooms can have a different `ZoomFraction` (room data in the installed `Scripts/RoomData*.lua`), and Hades draws the floor at an angle, so the vertical world-to-screen scale may differ from the horizontal one.
- Data: run dirs `runs/20261214T*-heuristic-live075*` (124+ room clips each, `clips.jsonl` with start and end times, `meta.json` names the bridge log) and earlier runs (live071 to live074b). Bridge logs are in `runtime/logs/`. They are large: stream them line by line, never load one whole (the Mac has about 16 GB and the user is working on it).
- The offset between media time and log time comes from a visible HUD health change matched to `info.heroHealth`, as `docs/knowledge/camera_view.md` "Checking a clip" describes.
- Boss rooms may lock the camera on the boss (Grok's 099 note). Treat boss and scripted-camera moments separately or exclude them, and say which.

## Work
1. Calibration. Sample frames from a spread of rooms (Tartarus and Asphodel, small and large, including rooms with different `ZoomFraction`) where enemies enter or leave the picture. Label each enemy drawn or not drawn (semi-automatic or by inspecting images; the method is your choice, documented). Fit the visible half extents in world units (x and y separately, per zoom fraction if it varies) and any centre offset or lag, and report how well the fit separates drawn from not-drawn labels (counts, errors, worst cases). Note where the hero-centred model fails (room edges where the camera stops at a clamp, boss locks, transitions).
2. Filter. A small function (new module, e.g. `agent/env/camera_view.py`) that, given the hero position and room, decides whether a world point is on screen using the fitted box with a stated safety margin. Wire it into the obs construction for enemy units behind a config flag that defaults to OFF. Leave `info` untouched (hidden values may stay there for logging and reward).
3. Replay impact with the flag ON over live075 (offline): how many enemy rows per decision are dropped, how many heuristic decisions change, split by room type (combat, boss/Fury, other). Use the existing replay tooling (see `tests/offline_alecto_saw_replay.py` and the 106 replay scripts for patterns).
4. Update `docs/knowledge/camera_view.md` with the measured numbers and their sources, and fill in this Report.

## Scope
- May edit: `scripts/camera_view_check.py`, a new `agent/env/camera_view.py`, the obs construction for enemy units in `agent/env/` (flagged code only), the config file that holds the flag, new or touched tests, `docs/knowledge/camera_view.md`, `agent/env/lightning.py` only if the calibration shows its constants are wrong (say so first in the report and keep its behaviour otherwise), this handoff's Report.
- Must not touch: `mod/` (no mod changes), `agent/policy/heuristic.py`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- The user is working on this Mac. Run everything under `nice -n 19`, one heavy process at a time (one ffmpeg or one replay at once). Do not launch the game, touch saves or install the mod. Run the targeted test files you touch; the full suite once at the end under nice is fine.
- Visible information only: the filter may use only what the obs already contains plus static room data a player effectively sees (the room's zoom). Never hidden values.
- Public repo: never commit clips, frames, logs or game files (`runs/`, `runtime/`, `backups/` are git-ignored); put extracted frames and label files under `runtime/analysis/camera/`. No absolute home paths or personal details in committed files. Quote game scripts only as short cited excerpts.
- British English, no em-dashes. Every number traces to a command you ran; say which numbers are from inspection and how many frames you inspected.
- Commit only on branch `fix/107-camera-calibration` in your worktree, staging specific paths, with the trailer `Co-Authored-By: Codex <noreply@openai.com>`.

## Acceptance criteria
- A calibration table: rooms, frames, labels (drawn / not drawn), fitted half extents (x, y) and centre offset with their uncertainty, and the separation error of the fitted box against labels, plus the margin you recommend for the filter.
- With the flag OFF, live075 replay decisions are unchanged (0 changed). With it ON, the counts from Work 3.
- Tests for the filter (inside, outside, margin, flag off is a no-op, info untouched).
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `python -m pyflakes scripts agent` clean; `git diff --check` clean.

## Report
Implemented on `fix/107-camera-calibration`. The experimental
`CombatConfig.filter_offscreen_enemies` defaults to off. Enabling it filters
enemy rows in the raw and encoded combat observations and in the inputs to
navigation. The decision uses the hero and enemy locations, the visible combat
and screen state, and static room zoom, with the bridge ledger kept intact.
`scripts/camera_view_check.py` reports the fitted box for ordinary rooms
without camera telemetry. Lightning keeps the Fury calibration. The tests
cover both sides of both axes, the margin, missing locations, bypassed
views, reset and step, the default path, and ledger integrity.

### Calibration

Inspected 30 combat frames and annotated 94 unambiguous enemy instances
from live075. Offsets came from HUD health changes matched to bridge health.
Half extents are medians of visual pair measurements, with observed ranges
in brackets. The centre estimates are relative to the hero and likewise
show median and observed range. A single pair per axis provides no
observed range.

| Room and clip | Zoom | Frames | Drawn / absent | Measured half extents X, Y | Centre X, Y | Nominal / padded label errors |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| A_Combat17, 0002 | 0.95 | 5 | 21 / 10 | 997 [984, 1011], 598 [557, 605] | +27 [25, 29], +41 [34, 47] | 1 / 6 |
| B_Combat05, 0007 | 0.88 | 5 | 3 / 11 | 1200 [1161, 1205], 551 [510, 736] | +11 [-55, 18], 0 [-23, 32] | 0 / 7 |
| B_Combat06, 0008 | 0.88 | 5 | 5 / 2 | 984, 624 | 0 [-5, 45], +5 [5, 28] | 0 / 1 |
| A_Combat12, 0010 | 0.90 | 5 | 10 / 0 | 1008, 604 | +7 [4, 13], +18 [-5, 32] | 0 / 0 |
| A_Combat04, 0011 | 0.95 | 5 | 18 / 0 | 1015 [967, 1015], 561 [533, 568] | +4 [4, 8], -4 [-112, 13] | 0 / 0 |
| A_Combat02, 0017 | 0.85 | 5 | 9 / 5 | 1202 [1161, 1243], 622 [617, 628] | +47 [-5, 99], -43 [-120, 34] | 0 / 0 |

At unit zoom the pooled medians were 964 × 534, with observed ranges of
866–1060 × 448–648. Eighteen hero anchors gave median offsets (+9, +7)
and ranges [-55, 99] and [-120, 47]. Adopted half extents are
(960 / zoom, 550 / zoom), centred on the hero, with a 250-world-unit
outward margin. The nominal box missed one partially drawn target whose
centre was 66 units outside the box. The padded box kept all 66 drawn
targets and dropped 14 of 28 absent targets. The farthest retained absent
centre was 247 units beyond the nominal box.

### Replay

Matched 119,375 action frames across live075, live075b, live075c and
live075d. This is open-loop replay with movement-stall inference disabled.
Changed decisions are differences in movement, button or aim against the
same current heuristic receiving the pre-filter view.

| Type | Decisions | Before rows | Dropped rows | Decisions dropping rows | Dropped rows / decision | Changed off | Changed on |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Combat | 77,836 | 255,556 | 26,228 | 14,689 | 0.337 | 0 | 2,960 |
| Boss / mini-boss / Fury | 36,736 | 103,872 | 0 | 0 | 0 | 0 | 0 |
| Other | 4,803 | 9,253 | 0 | 0 | 0 | 0 | 0 |

### Verification and open questions

- Ran `ffprobe` and single-threaded `ffmpeg` for the clip dimensions, HUD
  strips and sampled frames. Streamed the bridge log with
  `extract_calibration.py` and ran `sample.py` and `fit.py`. The evidence is
  under the main checkout's `runtime/analysis/camera/`.
- Ran `scripts/camera_view_check.py` with each clip's offset and labels.
  It scored all 94 labels with one nominal-box disagreement.
- Ran `PYTHONPATH=. python tests/offline_camera_replay.py CHECKOUT EXTRACT`
  first with `--extract`, then without it. The extraction matched all
  119,375 recorded action rows and the replay produced the table above.
- The three targeted pytest files passed all 132 tests. The full
  `python -m pytest -q tests` suite passed 1,621 tests with 88 skipped in
  the worktree. `python -m pyflakes scripts agent` and `git diff --check`
  passed. The pytest and pyflakes runs used the `hades` conda environment.
- The measurement is in-sample. Camera lag, tether and room clamps can move
  the rendered centre, and the footage cannot isolate their contributions.
  Boss cameras and scripted entrances and fades were excluded. Live 099
  telemetry is still needed to validate the margin near clamps and during
  camera changes. The game, saves and installed mod were untouched.

### Review rounds (lead)
- Round 1 (d3b1fcb): Antigravity APPROVE (P3: booleans accepted as coordinates; the test checks neither the navigator input nor the full vector). Grok REQUEST CHANGES: P2, the box is not supported at a fixed zoom (0.88 pairs: B_Combat05 1161 to 1205, B_Combat06 984, nominal 1091); P3, the test compares only `vector[:BASE_SIZE]`, so the encoder should take the filtered bridge obs rather than `_policy_view`; P3, the input watchdog still reads unfiltered enemy motion as a liveness signal.
- Lead fixes: the encoder and navigator share `HadesCombatEnv._visible` (the filtered bridge obs, no lightning rows or frame counts); the test compares the full vector with a reference `HistoryEncoder` and checks the navigator's input; booleans are not coordinates; `docs/knowledge/camera_view.md` states the box is provisional and that the live 099 export must settle the 0.88 width before the flag is switched on. The flag stays off, so Grok's P2 is recorded as an open precondition, not fixed here. The watchdog note is left open: it reads enemy motion only to decide whether the game world is live, never as a policy input.
