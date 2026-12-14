# 099: Camera view export for the off-screen enemy filter (rule 5)
Status: OPEN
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
(Codex fills in.)
