# 094: Keep the stall memory when terrain is unknown
Status: IN PROGRESS
Owner: Codex

## Goal
When every mapped heading fails the aligned terrain check (`terrain_unknown`), the combat policy must stop re-pressing headings it has already seen fail (its stall memory, `_failed_moves`), as long as some other heading is left. The hero must not stand pressing into a wall while a Fury attack lands.

## Context
- Source: live session 072, Tisiphone fight (episode 36, A_Boss03). Analysis in the main checkout at `runtime/analysis/live072/093_check.md` (section 3 and follow-up 1; git-ignored, read only). The hero stood at (5474, 5381), the south edge of the floor beside the colonnade, and pressed `down` without moving: 17.65 to 18.16 s (6 decisions, the combo2 dash `down` did not move him, combo3 hit for 8) and 20.24 to 22.15 s (15 decisions, 4 ring hits, 12 raw). `terrain_unknown` was set on all of these decisions and the pressed heading was in `_failed_moves` on 16 of 17. That is 20 of the fight's 50 raw damage. Other such runs in the same fight (no hit): 36.44 to 36.96 s, 44.47 to 44.69 s, 45.10 to 45.31 s, 98.20 to 99.78 s.
- Code: `agent/policy/heuristic.py`, around line 3055:
  `moves = [move for move in range(1, AIM_SECTORS + 1) if terrain_unknown or move not in self._failed_moves]`
  The `terrain_unknown or` exemption came in f49c3a7 (handoff 040, "recover from blocked ranged terrain"): when all eight headings fail the aligned terrain check, terrain is treated as unknown so the policy still moves. Also look at other places where `terrain_unknown` bypasses stall memory or `_failed_moves` (e.g. around lines 3205-3210 `rank >= start or terrain_unknown`, and dash choice via `_pick_dash`), and decide with evidence whether they share the bug. Stall memory is set around lines 1715-1732.
- Replay tooling: `tests/offline_tisiphone_replay.py` (matches recorded fights to decisions; covers live070b, live070c, live071b) and, in the main checkout, `runtime/analysis/live072/extract_boss03.py` and `b03_replay.py` (the 093 checker's per-decision replay of live072 episode 36; replay reproduced 1,401 of 1,472 live decisions). Bridge logs `runtime/logs/live072.jsonl` and earlier are in the main checkout (stream them; they are 0.5 to 1.1 GB). Use `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime` for tests needing runtime geometry.
- Decision already made: the direction of the fix is to keep excluding stall-failed headings under `terrain_unknown`, falling back to the full list only if that leaves no heading. You may propose something better with evidence.

## Scope
- May edit: `agent/policy/heuristic.py`, tests under `tests/` (new or existing), `tests/offline_tisiphone_replay.py` if it needs live072 added, and this handoff's Report section.
- Must not touch: `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `mod/`, `docs/blog-draft.md`, `docs/meg-fights.png`.
- Keep the change narrow. Do not change the 040 behaviour that the policy still moves when all headings fail the terrain check.

## Hard rules
- Visible information only: the policy uses `obs` (what is on screen) and its own input history; hidden values (`info`) only for reward, logging and offline evaluation.
- Do not launch the game, touch saves or install the mod.
- Repo is public: no absolute home paths, secrets or personal details in committed files. British English, no em-dashes in docs and comments.
- Commit on branch `fix/094-terrain-unknown-stall` only (your worktree). Stage specific paths. Commit trailer is fine.
- Every number in the report traces to a command you ran.

## Acceptance criteria
- A test built from the live072 situation (aligned A_Boss03 map or a minimal grid where every heading fails the terrain check, `down` in `_failed_moves`, a threat to escape) fails on main and passes after the fix: a non-failed heading is chosen.
- A test that with every heading in `_failed_moves` and terrain unknown the policy still moves (040 behaviour kept).
- Replay of live072 episode 36 at the stall windows (17.65-18.16 s, 20.24-22.15 s): show what the fixed policy picks instead of `down`, and whether that heading is clear of the visible threats. Report how many decisions change over the whole fight and across the earlier A_Boss03 fights (`tests/offline_tisiphone_replay.py`), and confirm 0 changed decisions in Megaera and Alecto fights if the replay covers them.
- `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` clean.

## Report
(owner fills in: changes, verification, open issues, disagreements)
