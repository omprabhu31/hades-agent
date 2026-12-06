# 078: Cast hit rate fell to 61% in live070c/d
Status: DONE (merged; Antigravity APPROVE at 4378fdb; lead rounds 3-6 re-checked by Codex and Claude, last APPROVE at f0d850a). P3 open: with pulses on, the open 130 channel records a failure, then casts at 539-545 although a crossing exists. Needs live confirmation.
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
The 97 misses are real (154 hits of 251 combat `RangedWeapon` fires in `runtime/logs/live070c.jsonl`, which also holds live070d). A hit is a `heroHits` row with the same fire id, the rule used for the 61% figure. live070 was 45/57 (79%) and live070b 144/158 (91%).

The drop is Crush Shot, not the room mix. `AphroditeRangedTrait` was equipped for 140 of the 251 casts and hit 62 (44%). The other casts: base stone 54/64 (84%), Poseidon 24/25 (96%), Ares 14/22 (64%). Those four miss counts are 78, 10, 1 and 8. live070b had no Crush Shot (base 76/79, Athena 19/23, Zeus 18/22, Artemis 16/18, Ares 15/16). Asphodel was the better biome in live070c/d (32/47, 68%) than Tartarus (119/201, 59%), so longer rooms and magma do not explain the drop. Target speed at the shot was about 0 for hits and for misses (one miss was moving faster than 200). `los` was present on every enemy row and false on none, so the bridge's line-of-sight flag does not mark blocked shots. A pot on the line to the faced enemy was about as common on hits (21) as on misses (13). Two casts had no enemy listed.

Crush Shot is `AphroditeProjectile`: straight, range 200, blast radius 200, launched 25 degrees off the aim. The trait sets `AutoLockRange` to 440. The policy was still willing to cast out to 550. Below 440, Crush Shot hit 51/70. From 440 up it hit 11/70, and those 59 misses are the bulk of the 97. Of that far band, 440 to 550 was 9 hits in 48 casts, and from 550 up was 2 of 22. The base stone did not fall off with distance (13/14 in the 500-550 bin).

Fix: while the visible trait tray lists `AphroditeRangedTrait`, the cast band ends at 440 instead of 550, including the island and stall paths, whenever a bank inside 440 can still be reached. The hero walks in rather than spending the stone. `tests/test_policy_heuristic.py::test_crush_shot_stops_at_the_blast_the_trait_aims_for` failed before the change (a cast at 441) and passes after. The base stone still casts at 441. Round 2, below, spends the stone out to 550 only after the island search has failed to find that nearer bank.

Not changed, and not established as our bug: the 19 Crush Shot misses below 440 (the 25 degree offset is a plausible remainder and was not isolated); 10 base-stone misses (84% here, 96% in live070b, too few to pin on a rule); 8 Ares misses. Ares also left 34 `AresProjectile` hits with no fire id. The blade's fuse is 4 s and the ledger keeps 2 s, so some of those 8 may have landed after the link expired. Which ones is not determined. The faced enemy is inferred from the hero's angle, not from the action, so a few of the "from 440 up" shots may have been meant for someone nearer.

Verification: `HADES_TEST_RUNTIME` pointed at the main checkout's `runtime`. `pytest -q tests` gave 1282 passed, 16 skipped. `pyflakes scripts agent` and `git diff --check` were clean.

### Round 2 (lead, after review of d15899f)
Antigravity APPROVE. Codex CHANGES REQUESTED. Codex independently reproduced 154 hits and 97 misses, and the per-trait counts.
- P2 (Codex): the hard 440 cap can remove the only attack across magma. On the synthetic island grid from `tests/test_asphodel_crossings.py`, widened to 400 units, with one stationary SpreadShotUnit 487.5 units away and Crush Shot equipped, the parent cast on decision 1. The patch spent 1,800 decisions without a cast, attack or dash, and never got closer than 483.3 units. Required: keep 440 as the normal cap, plus a bounded, guarded fallback that casts out to the old 550 once closer approaches and crossings are exhausted (for example, the island search for that target is capped or failed and no bank pose within 440 is reachable). Regression tests for both layouts: the widened island casts within a bounded number of decisions, and the recorded B_Combat05 fixture still casts from a closer bank position (Codex saw 423.8 units on decision 31).
- P3 (Codex): add the 440 to 550 band to the Report: 9 hits in 48 casts, plus 2 of 22 from 550 up.

### Round 2 report
P2. The 440 cap still applies on open ground and while a closer bank is reachable. Once the island search for that target has failed or spent its allowance, and the line is clear of walls and fuses, Crush Shot is fired from a standstill out to 550.

On `island_grid` widened to 400, one stationary SpreadShotUnit 487.5 away, the search fails on decision 1: the near bank is beyond 440, and a 300 dash cannot cross 400 of magma. Before this change the hero was still on that island, without a cast, attack or dash, after 32 decisions. After it, decision 1 is a stationary cast at 487.5, still west of the lava. A 130-wide channel with the enemy 500 away still dashes on decision 1, so a crossing that can reach a nearer bank is not replaced by the long shot.

The recorded B_Combat05 observation (frame 130661) with Crush Shot added still walks through the 440 to 550 band without casting, then casts from a bank inside 440. That regression passed before the change as well. Codex's 423.8 units on decision 31 used their own step; this harness uses the same 50-unit steps as `test_bc05_can_clear_urns_and_walk_to_cast_range`.

P3. The 11 hits in 70 casts from 440 up are 9 hits in 48 casts from 440 to 550, and 2 of 22 from 550 up. That split is in the distance paragraph above.

`test_crush_shot_casts_when_no_near_bank_is_reachable` failed before this change and passes after. `test_bc05_crush_shot_casts_from_the_closer_bank`, `test_crush_shot_still_crosses_when_a_near_bank_is_reachable` and `test_crush_shot_stops_at_the_blast_the_trait_aims_for` passed before and after.

Verification: `HADES_TEST_RUNTIME` pointed at the main checkout's `runtime`. `pytest -q tests` gave 1285 passed, 16 skipped. `pyflakes scripts agent` and `git diff --check` were clean.

### Round 3 (lead, after review of 4378fdb)
- Codex CHANGES REQUESTED, P2: `island_search_capped(key)` is also true once the visit-wide search budget is spent, so the 550 fallback could fire at a target whose own search never ran. Fixed: the fallback now needs that target's own slice cap (`CombatApproach.island_target_capped`, new) or a recorded failure for it. `test_crush_shot_does_not_fire_far_at_a_fresh_target_after_the_visit_cap` fails on 4378fdb and passes after.
- Codex re-check of fe72629, CHANGES REQUESTED, P2: with both visit-wide budgets spent and a short bank (wall at x = -62, so recovery cannot move 150 units), a fresh target never gets a search, so the per-target rule never lets the far shot fire. Fixed: once the visit-wide cap is spent, `CRUSH_NO_SEARCH_DECISIONS` (30, about 3 s) no-route decisions for that target also count as exhausted. The unit test covers the bounded wait. The lead's projection of that layout (`isl 400 + wall -62`, budgets seeded) cast on decision 1 on both fe72629 and this commit, so it did not reproduce Codex's case; the re-check reruns Codex's own reproduction.
- Claude re-check of 2c2e26a (for Codex, out of usage), CHANGES REQUESTED. It reproduced Codex's case: the seeds must go in before the first decision, with `_island_visit` set. P2: the 30-decision wait began once the island slices were spent, even with escalation budget left, so on a short bank with a dashable 130 channel it cast at 500 units on decision 30 instead of dashing at decision 50. Fixed: the wait now needs `CombatApproach.island_searches_spent` (no ordinary search and no escalation possible). New end-to-end tests drive `act()` on the short bank: 400 channel with both budgets spent casts within 40 decisions; 130 channel with escalation left dashes. The 130 test fails on 2c2e26a.
- P3 left open (pre-existing on fe72629): with bank pulses on and the visit cap spent, the open-ended 130 channel records a failure and then casts at 539 to 545 units on decision 53 or 57, although a crossing exists.
- Claude re-check of f0d850a: APPROVE. P3 fixed by the lead: if escalation never starts (the idle count resets on any visible enemy health drop), the far shot was held back for good. While escalation is still allowed, a longer bounded wait (`CRUSH_ESCALATION_WAIT_DECISIONS` = 48 + 128 + 30) now releases it. The short-bank 130 dash still comes first (decision 50).
