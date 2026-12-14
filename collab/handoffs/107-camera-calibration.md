# 107: Calibrate the on-screen box from existing clips; off-screen enemy filter behind a flag
Status: OPEN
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
(owner fills in)
