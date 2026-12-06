# 078: Cast hit rate fell to 61% in live070c/d
Status: OPEN
Owner: Grok

## Goal
Find out why 97 of 251 casts missed in live070c/d (61% hit rate, against 79% in live070 and 91% in live070b), and fix the cause if it is ours, so casts are spent on shots that hit.

## Context
- Session analysis: `runtime/analysis/070/live070_checks.md` (the table near line 98 and the note at line 102: the misses are not at spawn circles). Scripts that computed it: `runtime/analysis/070/scripts/spawn071.py` and `extract.py`.
- Logs: `runtime/logs/live070.jsonl`, `live070b.jsonl`, `live070c.jsonl` (live070d also wrote to live070c.jsonl). Per-decision inputs: `inputs.jsonl` in each run dir under `runs/20261206T*-heuristic-live070*` (four dirs: 123214Z, 140111Z, 154054Z, 154755Z). Clips are in each run dir's `clips/`.
- Cast logic: `agent/policy/heuristic.py` (search for cast/RangedWeapon/castAmmo). Handoffs 061 (dry cast position), 071 (spawn circles) give history.
- Candidates to check, not proven: the rooms differ (more Asphodel, longer range, moving targets), aim lead at range, casts fired across magma at targets that moved, casts at enemies about to die, Bloodstone ammo rules.

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/`, `docs/knowledge/`, analysis scripts under `runtime/analysis/078/` (git-ignored) and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `scripts/run_agent.py` and `agent/macro/` (handoff 077 is changing those). Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- A breakdown of the 97 misses by cause (range, target motion, room, target type, magma, etc.) with counts, compared with the hits and with live070b. Say plainly what cannot be determined.
- If a cause is ours, a fix with a test that fails before and passes after. If the analysis shows the drop is room mix or noise, say so with evidence and change no code.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/078-cast-hit-rate` only (create it even if only the Report changes). Do not push.

## Report
(owner fills in)
