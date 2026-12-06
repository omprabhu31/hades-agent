# 071: Wasted attacks and casts before a wave spawns
Status: OPEN
Owner: Claude subagent (Opus 5.5, medium), standing in for Codex

## Goal
Zagreus should not spend attacks or casts on empty floor while the next wave is still spawning. The game draws a spawn circle where each enemy will appear, but the enemy only spawns some time later. The agent should treat a drawn spawn circle as a cue: get into a good position for it and hold attacks and casts until an enemy is really there.

## Context
- User report (2026-12-06): "Zagreus firing the cast ability/attacking enemies before the next wave spawns in. The spawn circle is shown on screen, but it takes a while for the enemy to actually spawn in, so we are wasting some attacks and casts."
- Evidence to check first: the live069 run in `runs/20261206T055929Z-heuristic-live069/` (clips per room, `episodes.jsonl`), and the observation log `runtime/logs/live069.jsonl`. Find cases where the hero attacks or casts with no live enemy in `obs.enemies` (or only enemies that are not yet active) between waves. Count how often this happens and how many casts are lost (casts are a limited resource until they are picked up again).
- The mod (`mod/AgentBridge.lua`) does not export spawn circles today. `info.remainingSpawns` is hidden (future spawns) and must stay out of the policy.
- Game scripts (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/`. Look for how encounters draw the spawn telegraph (for example `SpawnEnemies`, `EnemySpawnPresentation` or a spawn-point animation in `EncounterData.lua`, `RoomManager.lua`, `CombatPresentation.lua`) and the delay between the drawn circle and the enemy becoming active.
- Policy: `agent/policy/heuristic.py` chooses attacks and casts. Read how it decides to attack with no enemy present, and how casts are fired.

## Scope
- May edit: `mod/AgentBridge.lua` (read-only export of the drawn spawn telegraph: position and time since drawn), `agent/policy/heuristic.py`, any `agent/` helper it needs, `tests/` (new and updated tests), `docs/knowledge/` (what you learned), and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`. Do not launch the game or install the mod.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input. The circle is drawn, so its position and the time since it appeared are visible. The number of remaining spawns, which enemy type will appear (unless the circle itself shows it), and the exact spawn timer are hidden: use them only for logging or reward, never as policy input.
- The mod stays read-only: no change to gameplay, damage, drops, RNG or difficulty. Any new global table must be listed in `SaveIgnores`.
- Public repo: no absolute home paths, secrets or personal details in committed files. Quote game scripts only as short cited excerpts.
- British English, no em-dashes. Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Acceptance criteria
- Evidence: counts from live069 of attacks and casts made with no active enemy while a wave was pending, with a few frame or clip references.
- The mod exports drawn spawn telegraphs (and stops exporting each when the enemy appears or the circle is removed), with a Lua fixture test in `tests/test_bridge_mod.py`.
- The heuristic holds attacks and casts while the only targets are spawn telegraphs, and moves to a sensible spot for them (not on top of them). It still dodges, still attacks real enemies at once, and still collects casts lodged in walls or enemies as before. Tests cover these.
- Each new test fails before the change and passes after (show both).
- `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` are clean; `git diff --check` is clean.
- Commit on branch `fix/071-spawn-telegraphs` only. Do not push.

## Report
(owner fills in: evidence, changes, verification, what the next live session must check, open issues)
