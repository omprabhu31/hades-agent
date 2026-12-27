# 304: the area in which an enemy's launch counts as seen
Status: IN PROGRESS
Owner: Codex
## Goal
The policy is told of the launches a player sees, also near the edge of the picture. First kind: Elysium's Splitters (`SplitShotUnit`, `SplitShotUnitElite`), of whose launches 49 of 79 in live115 and 42 of 64 in live116 never reached the policy (266).
## Context
- User decision (2026-12-27, `AGENTS.md`): the area may be widened up to near the picture's edge and never outside it, for each kind of enemy only after a check against recorded launches. Gate 1 of 163 (the box for the shots' own places) is another thing and stays.
- The mod notices a launch only if `cueOnScreen` holds (`mod/AgentBridge.lua`, `PictureHalfWidth, PictureHalfHeight = 800, 400`; traps, ground and Brimstones use the same function). `agent/policy/elysium_splitter.py` has the same 800 by 400 for the last part of the wind-up.
- `agent/env/lightning.py` `cue_box` is how the policy already decides where a pose counts as seen in rooms with a wide picture: the picture's own sides and bottom less margins (screen furniture on the left and at the bottom), and at the top at most 450 above the centre, because a body stands above its ground point and is cropped there. `docs/knowledge/camera_view.md` and handoffs 166 and 171 have the measured errors of the picture's centre (up to 85 units).
- Earlier counts: `runtime/analysis/266/`, among them `why.py`. The bridge logs hold `obs.view` (centre and half sizes) and the launches (`info.probe163`, logging only).
## Scope
May edit: `mod/AgentBridge.lua`, `agent/policy/elysium_splitter.py`, their tests, this file. Not: `agent/env/shot_view.py`, `agent/policy/heuristic.py` (others work there), STATUS, LOG, AGENTS, README.
Only the Splitters' launches (and their wind-up in `elysium_splitter.py`) get the wider area; traps, Brimstones and every other kind keep the old one. Make the kinds that have it a short table, so that others can follow after their own check.
## Hard rules that matter here
The policy gets only what is on the screen. When the picture is not known (the camera moves), keep the old, stricter rule. The mod is read-only: no change to gameplay, random numbers or difficulty, and any new global table goes into SaveIgnores.
## Acceptance criteria
1. A check against the recorded launches of live115 to live121 and live123, with a script in `runtime/analysis/304/`: how many Splitter launches the old and the new area let through, and that every one let through by the new area had its caster in the picture with room for the known error, also with the picture of up to 0.1 s before and after. Give the smallest distance to each edge.
2. A check on pictures: for at least ten launches that only the new area lets through, spread over sides and sessions, a frame from the clip (`runs/*LIVE/clips/room_NNNN.mp4`, `clips.jsonl` has the times) that shows the caster. Say for each whether the caster and its orb are visible. Look at the frames yourself; never copy frames out of `runtime/`.
3. What the policy does with it: a replay of the Splitters' rooms of three sessions, how many bursts and orb hits he would have been told of in time.
4. Tests, the full suite (`python -m pytest -q tests`, 0 failures) and pyflakes clean.
## Report
(owner fills in)
## Reviews
