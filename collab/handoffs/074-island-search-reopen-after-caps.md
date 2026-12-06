# 074: Reopen island searches from a new pose after the per-visit caps (072 follow-up)
Status: DONE (merged; Antigravity and Grok APPROVE at d2aa6fd). Lead note: P3 (Grok) fixed by 083 (timed reopen). Was: the recovery origin is the first capped decision with no route in progress, so on a short dead-end bank after a dash the 150-unit spacing may never be met. Needs live confirmation.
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

### Cause and changes

072 let the heuristic walk the dry bank when every remaining enemy's island approach failed. The ordinary slice cap still rejected every new search for a capped target, and the escalation cap ruled out the other route to a fresh search. Moving the hero could invalidate a pose-specific failure, but it could not reopen either allowance.

`agent/env/navigation.py` records the first exhausted pose and allows up to four additional searches per visit. A search must start at least 150 units from that pose and every previous recovery search origin. Each attempt takes up to 64 slices, including any frontier restart. A cancelled search still uses an attempt. The origin history and ordinary visit count survive same-room retries. Recovery reuses the existing sliced escalation, hazard handling and guarded route following, with no changes to the visible policy inputs.

The per-visit ceiling for island searches is 1,854 generator advances. Ordinary searches have 1,024 advances across all targets, including terminal results, alongside the existing 64 pending slices per target. Existing escalations use at most 574 advances, including handed-over frontiers. Bank recovery adds at most 256 advances. The planner can perform up to two 1,536-pop phases on an ordinary advance, and uses one phase per escalation or recovery advance, for at most 4,420,608 heap pops across island searches in a visit. Planner setup and geometry checks are separate from the heap-pop count.

### Verification

- The new two-enemy `B_Test` regression failed before implementation against `main` at `ac46a5b`, with zero searches and no attack in 80 projected decisions. With the fix, the first search started at `(-88, 12.5)`, 162 units from the exhausted pose. The Navigator admitted a safe dash over the channel and the policy attacked from `(284, 12.5)` on decision 16.
- `tests/test_bc05_combat_approach.py` also checks the four-attempt and 64-slice limits, revisits after interrupts and same-room retries, and terminal ordinary search costs across enemy IDs. The runtime-backed B_Combat05 test file reported 19 passed, including the 072 regressions.
- `HADES_TEST_RUNTIME="$runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` reported 1,264 passed and 16 skipped in 35.74 s, with `runtime` set to the main checkout's runtime directory.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` exited 0.

### Next live session

- At normal speed, capture a room visit with both original allowances spent. Check that a guarded bank walk reaches a fresh pose, that the reopened search produces a safe crossing and an attack, and that the room clears before `step_limit`. Record the clip and the decision counts. Recheck B_Combat05 because it cleared live with 072 before this change.
- The projection holds enemy positions fixed and applies nominal movement. Live crossing, combat outcomes and independent review remain open.
