# 043: Asphodel: stay off lava in and out of combat
Status: OPEN (starts after 040 is merged; both edit agent/policy/heuristic.py)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
In Asphodel the hero stops taking lava damage, both while fighting and while walking to pickups and doors.

## Context
- **Live032, 2026-11-29: first time in Asphodel.** The agent beat Meg (run `heuristic-live032i`).
  - Run `heuristic-live032j-asphodel` cleared B_Combat01 (depth 17), then died in B_Combat05 (depth 18): 97 damage taken in 17.8 s.
  - Of the de-duplicated heroDamage rows, `LavaTileWeapon` 70 and `LavaTileTriangle02Weapon` 24 make up 94 of 101.
  - The hero stood on lava for 143 logged frames (`info.hero.onLava`). Log: runtime/logs/live032.jsonl, room B_Combat05.
- **What exists:**
  - The mod exports lava tiles as hazards (`mod/AgentBridge.lua` around line 117: LavaTile, LavaTileTriangle01/02) and a visible on-lava cue `hero.lava` (LavaVignette, line 161).
  - The heuristic has a lava reflex that backtracks the path into the lava (`agent/policy/heuristic.py` around line 930).
  - `planner.live_zones` includes lava (radius 150).
  - Prepared planner maps exist only for Tartarus rooms (`runtime/geometry/A_*.json`), built by `python -m scripts.validate_walk_planner` from Tartarus logs; there are none for `B_*` rooms. Without a map, CombatApproach (039) and `_walk_geometry` fall back to legacy movement.
  - Asphodel has river and lava tiles that the 038 notes say are not in the bridge rows ("Asphodel's river tiles are not in the bridge rows", driver.py near DOOR_DASHES).
- **Find out from the logs and game data, and report:**
  - why the hero stayed on lava: the reflex not firing, firing the wrong way, being overridden by combat movement, or lava tiles missing from the hazards;
  - which lava shapes are exported, and how their footprint matches the hits.
- **Hard rule 5:** lava is drawn on screen, so its tiles and the on-lava cue are fine as input.
- **The heuristic is the BC teacher.** Obs layout v4 must not change unless that is unavoidable and argued.

## Scope
- **May edit:** agent/policy/heuristic.py, agent/env/navigation.py, agent/macro/planner.py, agent/macro/driver.py, scripts/validate_walk_planner.py, scripts/room_geometry.py, tests/.
- **Must not touch:** mod/ (if the mod needs a change, stop and report what and why), scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.

## Acceptance criteria
- **Diagnosis:** a written diagnosis of the B_Combat05 death, from the log.
- **Combat:** combat movement never chooses a step into a visible lava tile when a non-lava step exists; on lava, the hero leaves by the shortest visible way off. Prove it with multi-decision tests (position and facing updated each step) that fail on the parent.
- **Asphodel maps:** if the room geometry export can build planner maps for `B_*` rooms from the game's map files, without logs, do it and document the rebuild command. Otherwise say what is needed.
- **Offline replay:** of live032's Asphodel frames, the projected lava-exposed decisions, against the parent.
- **Checks:** `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` are clean.

## Report
(Codex fills in.)
