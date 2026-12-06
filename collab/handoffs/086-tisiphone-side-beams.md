# 086: Tisiphone lunge side beams (084 proposal 4)
Status: OPEN
Owner: Grok (the Claude subagent hit its usage limit before committing anything)

## Goal
The hero stops being hit by the two perpendicular `HarpyBeamTisiphone` side beams that Tisiphone fires with her lunge (`HarpyLungeSurgeBeam`): 7 hits and 28 raw in live070b, including the hit that spent the Death Defiance, and 1 in live070d. They hit even when the agent dashed, and even beyond 900 units.

## Context
- Read the 084 Report (`collab/handoffs/084-tisiphone-deaths.md`, "Side beams" and proposal 4) and the 085 Report and code. 085 added `_tisiphone_threats` in `agent/policy/heuristic.py`. The side beams have no pose of their own. `Fury3LungeCharge` is exported in `obs` and is already a generic dodge out to 1200, but that dodge does not account for the beams fired perpendicular to the lunge line.
- Game data (read only, Steam install): `WeaponData.lua` and `EnemyWeapons.sjson` for `HarpyLungeSurgeBeam`, and `EnemyProjectiles.sjson` for `HarpyBeamTisiphone`. Find the beam angles relative to the lunge, the speed, the range, the width and the timing.
- The hit and shot ledgers in `info` (logging only) and `inputs.jsonl` in the run dirs give the recorded timings: `runs/20261206T140111Z-heuristic-live070b`, `runtime/logs/live070b.jsonl`.

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/env/`, `agent/macro/`, `scripts/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input. The beams can be rebuilt from Tisiphone's visible position, facing and lunge pose, plus game data. Never use `info.shots`.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Explain the side-beam geometry and timing from the game data, checked against the 8 recorded hits.
- Tests that fail before and pass after: during and for the beam window after `Fury3LungeCharge`, the hero's chosen move or dash does not end on a rebuilt side-beam lane. Each new rule must be load-bearing: mutate it and a test fails.
- Rerun `tests/offline_tisiphone_replay.py`. Side-beam pre-hit windows should now change (0 of 70 and 0 of 10 changed after 085), and Megaera and Alecto decisions must be unchanged.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/086-tisiphone-side-beams` only. Do not push.

## Report
(owner fills in)
