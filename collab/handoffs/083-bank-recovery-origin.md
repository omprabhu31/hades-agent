# 083: Bank recovery never starts from a short dead-end bank (074 P3)
Status: OPEN
Owner: Claude subagent (Codex out of usage until 20:24 GMT)

## Goal
After both island search budgets are spent, 074's bank recovery must be able to start a new search even when the hero stands on a short bank where moving 150 units (`ISLAND_RETRY_DISTANCE`) from the recorded exhausted pose is impossible. Keep the per-visit cost bound from 074, and avoid livelock.

## Context
- 074 (merged): `agent/env/navigation.py` `CombatApproach.move` records the first exhausted pose in `_bank_recovery_poses` and starts up to `MAX_BANK_RECOVERY_SEARCHES` (4) recovery searches, each from a pose at least 150 units from every earlier one. Read `collab/handoffs/074-island-search-reopen-after-caps.md` (status line: Grok's P3 says the recovery origin is the first capped decision with no route in progress; on a short bank after a dash the spacing may never be met).
- 078 (merged) tests build such a short bank: `_short_bank_run` in `tests/test_bc05_combat_approach.py` (wall at x = -62, so the bank from -62 to 55 is about 117 units). With both budgets spent and a fresh target, 078 now falls back to a far Crush Shot after a bounded wait, but without Crush Shot (base stone or no ammo, or melee only) the hero still has no attack: check that.
- 072's `_island_reposition` in `agent/policy/heuristic.py` walks the dry bank; read it.

## Scope
- May edit: `agent/env/navigation.py`, `agent/policy/heuristic.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/macro/` and `scripts/run_agent.py`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- First, reproduce: on the short bank with both budgets seeded before decision 1, a fresh target across a crossable channel (for example 130) and no Crush Shot, show what the hero does over 1,800 decisions on main (searches started, attacks, dashes).
- If it never searches again, fix it (for example, a recovery origin spacing scaled to the reachable bank length, or a time-based reopen) with the per-visit cost bound restated, and a test that fails before and passes after. If it does recover, say so with evidence and change no code.
- The 074, 072 and 078 tests still pass.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/083-bank-recovery-origin` only. Do not push.

## Report
(owner fills in)
