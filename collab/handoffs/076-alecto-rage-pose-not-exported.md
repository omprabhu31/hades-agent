# 076: Alecto's rage wind-up still not exported live (069 failed)
Status: OPEN
Owner: Codex

## Goal
Alecto's rage blast wind-up, which the game draws on screen, reaches the agent as a visible attack cue during the fight, so the 069 hold and spacing logic can act on it. Find why the 069 fallback never fires live and fix it in the read-only mod (and the Python side if needed).

## Context
- Analysis: `runtime/analysis/070/live070_checks.md` (section 069) and its scripts in `runtime/analysis/070/scripts/`.
- The one Alecto fight in session 070 was live070b episode 14 (A_Boss02, depth 14). The hero died after 35 s, and the rage blast dealt 61 of the 105 damage taken, including the killing hits, at 25 to 110 units from Alecto. Observation log: `runtime/logs/live070b.jsonl`. Clip: `runs/20261206T140111Z-heuristic-live070b/clips/room_0016.mp4`.
- `AlectoRageBuild` appears 0 times in the three session-070 observation logs. `info.windupDiagnostics` shows `loopReadFailed` in 790 lines of live070b and `loopFallback` 0 times. Each increase in `loopReadFailed` lines up with a burst of rage-blast damage (around frames 16034, 16265 and 16634).
- 069 added `KnownWindupLoops = { AlectoRageBuild_Start = "AlectoRageBuild_Loop" }` in `mod/AgentBridge.lua` (merge 080c6ca). Read `collab/handoffs/069-*.md`, `collab/handoffs/066-*.md` and `064-*.md` for the history, the earlier diagnostics and the game-script excerpts. The game scripts are in the Steam install under `Contents/Resources/Content/Scripts/*.lua`; read them, but do not modify them.
- The inferred cause from the analysis is that the chain lookup returns something other than `AlectoRageBuild_Loop`, and not even the start pose is exported, so the cue is lost at or before the pose read. This is unverified.

## Scope
- May edit: `mod/AgentBridge.lua` (read-only state export only, with any new global listed in `SaveIgnores`), `agent/bridge/*.py`, `agent/policy/heuristic.py` (only if the cue format changes), `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, the game's own files. Do not launch the game, install the mod or send input.

## Hard rules (repeat of AGENTS.md)
- The mod must not change gameplay, damage, drops, RNG or difficulty, and exports only what a human can see on screen: a drawn wind-up pose or animation is visible; AI timers and intentions that are not drawn are hidden.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Explain, from the game scripts and the live diagnostics, why the pose is not exported (which lookup fails and what it returns). Give evidence.
- A fix, with a test that fails before and passes after (the existing Lua and bridge tests show how the mod logic is tested offline).
- State exactly what the next live Alecto fight must show (log fields and values) to confirm the fix.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/076-alecto-rage-export` only. Do not push.

## Report
(owner fills in: cause, changes, verification, what the next live session must check, open issues)
