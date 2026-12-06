# 074: Reopen island searches from a new pose after the per-visit caps (072 follow-up)
Status: OPEN
Owner: Codex

## Goal
After 072, once a target's island search slices (64) and the escalation budget are spent, bank recovery keeps the hero moving but no new crossing search ever starts, even from a pose where a valid route exists. The room can still reach `step_limit`. Make a genuinely new pose able to search again, while keeping the per-visit caps meaningful (no unbounded search cost, no livelock).

## Context
- Codex's review of 072 at fcacbb8 (P2): with the synthetic `B_Test` grid, two SpreadShot enemies across a 130-unit channel, no casts, and both budgets seeded as spent, the agent issued no attack, cast or dash and started zero searches in 1,800 projected decisions. With the same geometry and fresh budgets it crossed and attacked by decision 15. See `agent/policy/heuristic.py` around 3242 (`_island_reposition`, `island_search_capped`) and `agent/env/navigation.py` around 454 and 713 (`CombatApproach.move`, the `capped` check, `MAX_ISLAND_SEARCH_SLICES`, `_escalation_allowed`).
- Before 072 the hero stood still in this state, so this is not a regression; it is the remaining gap.
- Read handoffs 068, 072 (Report and both review rounds) and `tests/test_bc05_combat_approach.py`.
- B_Combat05 cleared live on its first visit in live070b (2026-12-06, 772 steps, 6 kills) with 072 merged.

## Scope
- May edit: `agent/env/navigation.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/macro/`, `scripts/run_agent.py` (handoff 073 is changing those). Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- A test that reproduces the review scenario (both budgets spent, a valid crossing from a reachable new pose) and shows the agent starts a search and crosses or attacks within a bounded number of decisions. It must fail on main and pass after.
- Total search cost per visit stays bounded (state the new bound) and the 072 B_Combat05 tests still pass.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/074-island-search-reopen` only. Do not push.

## Report
(owner fills in: cause, changes, verification, what the next live session must check, open issues)
