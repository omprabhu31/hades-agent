# 099: Camera view export for the off-screen enemy filter (rule 5)
Status: DONE (merged 2026-12-14; live calibration and the obs filter still open)
Owner: Codex

## Goal
Give us the data to decide which enemies are on screen. The bridge logs, as hidden logging-only fields, everything the scripts know about the camera, and an offline tool turns a bridge log plus its clip into a calibrated on-screen test. The obs filter itself comes in a later handoff once the test is calibrated on live data.

## Context
- 098 finding 7: `Sections.units` in `mod/AgentBridge.lua` exports every enemy with a world location; the policy can see off-screen enemies. Report in `collab/handoffs/098-reward-hacking-fixes.md` (item 7) and reviews summarised in its "Review rounds" section.
- Both reviewers agreed the engine has no camera-centre or world-to-screen query. Available: `GetCameraZoom`, `GetCameraDynamicZoom` (check it exists), `IsCameraTrackingPlayer` (check), `LockCamera`/`PanCamera`/`FocusCamera` (the mod already wraps LockCamera/PanCamera for the Well, `AB.WareCamera`), `SetCameraClamp`, room `ZoomFraction`, `CameraWalls`. `docs/engine_cfuncs.txt` lists engine functions.
- Precedent: `agent/env/lightning.py` uses a hero-centred box (about 1066 by 600 units at ZoomFraction 0.9, less a 150-unit lag margin) calibrated on clips; `docs/knowledge/lightning_warnings.md` documents how. Grok noted that in boss rooms `LockCamera` often targets the boss, so a hero-centred box is wrong there.
- Clips: every run dir under `<repo>/runs/` has per-room clips and the bridge log path; the clip-to-frame mapping used for lightning is in that doc.

## Work
1. Mod: log (in `info`, never `obs`) per observation: zoom (and dynamic zoom if available), the current camera lock target id and its offset/fraction if the scripts set one, pan targets, whether the camera tracks the hero, the room's ZoomFraction and camera clamp if available. Wrap only, return game results unchanged, no new saved globals (SaveIgnores).
2. Offline tool `scripts/camera_view_check.py` (or under `tests/` as an offline script) that, given a bridge log and clips, estimates the visible world rectangle per frame from those fields and checks it against enemies drawn in the clip (method: your choice; a semi-automatic check on sampled frames is fine). It can only be calibrated once a live session logs the new fields; build it and test it against what exists now (hero-centred lightning calibration as a fixture).
3. Tests for the new mod fields (Lupa harness in tests/test_bridge_mod.py) proving they never reach obs.

## Scope
- May edit: `mod/AgentBridge.lua`, new `scripts/camera_view_check.py`, tests, `docs/knowledge/` (a new camera note), this handoff's Report.
- Must not touch: `agent/policy/heuristic.py`, `agent/env/*` obs encoding, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- A live session is running on this Mac. Do NOT run the full test suite; run only the test files you touch, under `nice -n 19`. Do not launch the game, touch saves or install the mod.
- Mod read-only: no gameplay, RNG or difficulty change. Hidden fields stay out of obs.
- Public repo: no absolute home paths or personal details in committed files. British English, no em-dashes. Commit only on `fix/099-camera-view` in your worktree, staging specific paths. Every number traces to a command you ran.

## Acceptance criteria
- New info fields listed with the script lines that justify each; a test that they are absent from obs.
- The offline tool runs on an existing run dir and reports what it can and cannot check without the new fields.
- Targeted tests and `pyflakes scripts agent` and `git diff --check` clean; Lua compiles (say how).

## Report
- Added `info.camera` in `mod/AgentBridge.lua`. It carries base and optional dynamic zoom, optional hero tracking, room zoom and clamp settings, lock and pan requests with target coordinates and offsets, and zoom, clamp and wall requests. The [camera note](../../docs/knowledge/camera_view.md#sources) maps each field to the installed script or engine symbol. Lupa verifies the emitted JSON, original call forwarding, room and map boundaries and omission from `obs`.
- Added `scripts/camera_view_check.py` and focused tests. It matches media timestamps against bridge observations, estimates a world rectangle, extracts sample images and compares manually labelled enemy visibility. It reports when a centre or match is unavailable. The model uses base zoom and a settled single-target approximation. Dynamic zoom, clamp geometry and the rendered camera centre still need live measurement.
- Archived check, from the main checkout: `nice -n 19 python3 <worktree>/scripts/camera_view_check.py runs/20261207T041858Z-heuristic-live071 --clip room_0024 --offset 2.997 --sample 95.797 --sample 95.864 --frames-dir <scratch>`. Inspected both images and reran with `--labels <scratch>/labels.json` in place of `--frames-dir`. Alecto (ID 510595) was visible and predicted inside on both samples. Both lightning centres fell inside the legacy inset. Log alignment deltas were +0.020 s and +0.003 s. The archived log has no camera export on those frames, so this exercises the legacy Fury calibration.
- `HADES_TEST_RUNTIME=<main-checkout>/runtime nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bridge_mod.py tests/test_camera_view_check.py` passed (138 tests). `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. Compiled the mod with `lupa.lua52.LuaRuntime().compile` in the `hades` environment. An additional lint run that included the existing bridge tests flagged a placeholder-free f-string from the base commit.
- Open: independent review, a new live recording with the camera export, and calibration on enemy edge crossings and off-screen examples. This handoff ran offline. The current enemy observation filter still awaits the follow-up.

### Round 2

1. The estimator uses the live position of a settled single-target pan, including pans without `Retarget`. It honours affirmative hero tracking after settling and declines when the target disappears and hero tracking is unconfirmed. Tests cover live positions that differ from request-time points, an active transition, and hero tracking with a previous request for another target. Updated the camera note.
2. Camera metadata and trace ownership now use `CurrentDeathAreaRoom` on House maps. Tests cover `DeathAreaBedroom`, `RoomPreRun` and a missing House room during transition.
3. Frame extraction replaces existing sample images and reports an error when ffmpeg produces no frame. A regression test starts with a stale sample and simulates a successful ffmpeg call that writes nothing.
4. A null or missing `bridge_log` now produces an argument error directing the caller to `--log`. The CLI test covers null.
5. The Lua harness now exercises `AdjustZoom`, `HaltCamera` and `DestroyCameraWalls`, including the recorded requests and original return values.

`HADES_TEST_RUNTIME=<main-checkout>/runtime nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bridge_mod.py tests/test_camera_view_check.py` passed (144 tests). `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, Lua 5.2 compilation with `lupa.lua52.LuaRuntime().compile`, and `git diff --check` passed. Verification was offline and limited to the two requested test files.

Open work includes independent round 2 review and calibration on a live recording with the new export, including enemy edge crossings, dynamic zoom and clamp effects.

### Review rounds (lead)
- Round 1 (fde60e2): Grok and Antigravity REQUEST CHANGES (P1 settled non-retarget pan pinned to pan.points; P3s House room, ffmpeg -n, null bridge_log, missing stubs).
- Round 2 (f6f2be2): both APPROVE, no findings. Lead fixed the DeathLoop.lua line citation Antigravity noted. Merged during live075; full suite run between batches.
