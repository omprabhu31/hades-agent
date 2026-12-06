# 083: Bank recovery never starts from a short dead-end bank (074 P3)
Status: DONE (merged; Antigravity and Grok APPROVE at 0b4a1f9). P3 open: the wait counter keeps counting while escalation_failed_at blocks a target, so a second target at the same pose reopens at once (bounded by 4 attempts); an uncrossable channel without Crush Shot still idles after one failed recovery. Needs live confirmation.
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
Status: DONE (pending review). Owner: Claude subagent (Opus 5.5), branch `fix/083-bank-recovery-origin`.

**Reproduction (main at b602417).** Offline driver on the 078 short bank (wall at x = -62, lava 55 to 185, so a 130 channel), hero at x = 12.5, fresh target at x = 512.5, `castAmmo` 0 and no Aphrodite trait, the visit's ordinary slices and escalation slices both seeded before decision 1. Walks applied only when the 105-unit guard is dry, dashes applied when `dash_clear`. Over 1,800 decisions: 0 searches started, 0 attacks, 0 dashes, 1,800 idle decisions, the hero never moved from x = 12.5, `_bank_recovery_poses` stayed at the single origin. Two causes stack: the bank cannot meet the 150-unit spacing, and `_island_reposition` finds no dry pulse because every heading hits the wall, the lava or the bank edge within the 105-unit guard, so the hero cannot even try to leave the origin.

**Fix (`agent/env/navigation.py`).** Time-based reopen: `BANK_RECOVERY_WAIT_DECISIONS = 48`. Each capped decision with no route, escalation or handover in progress counts one; once 48 accrue, the next recovery may start from the current pose even inside 150 units of earlier poses. The count resets when a recovery starts and on a new visit, and survives `fresh_attempt`. Cost bound unchanged: a timed reopen still uses one of the `MAX_BANK_RECOVERY_SEARCHES` (4) attempts at `MAX_BANK_RECOVERY_SLICES` (64) each, so at most 256 recovery slices per visit. Livelock: at most 4 reopens, each at least 48 decisions apart, and `escalation_failed_at` still bars a repeat search for the same target from the same pose, so a failed recovery is not retried in place.

**After the fix (same driver).** 130 channel, no Crush Shot: 1 search at decision 49, 1 dash landing at x = 312.5, then 351 attacks over the remaining decisions. 400 channel (uncrossable), no Crush Shot: 1 search, it fails, no further searches in 1,800 decisions (bounded; there is no attack available, which is genuine). 130 channel with Crush Shot: the 078 far cast fires first (9 casts from decision 30), then the recovery at decision 49 dashes across and the hero attacks.

**Tests (`tests/test_bc05_combat_approach.py`).** `_short_bank_grid` factored out of `_short_bank_run`, which gains `crush=False`. New: `test_short_bank_recovery_crosses_without_crush_shot` (DASH on decision 49) and `test_timed_bank_recovery_keeps_the_per_visit_attempt_bound` (8 fresh targets at a pose that never moves, never-finishing searches: exactly 4 searches start). Both fail on main (with only the constant added so the module imports: `None` result, and 0 searches of 4) and pass after.

**Verification.** `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1313 passed, 16 skipped (local extracts; the bc05 and live070 fixtures ran). `pyflakes scripts agent`: clean. `git diff --check`: clean. The 074, 072 and 078 tests pass.

**Open.** The 48-decision wait is a judgement, not measured live; on a long bank the timed reopen may spend an attempt sooner than the 150-unit walk would (still within the 4-attempt bound). `heuristic.py` was not changed: the hero still cannot pulse on this bank, and on an uncrossable channel without Crush Shot it idles after the one failed recovery, which needs live confirmation.
