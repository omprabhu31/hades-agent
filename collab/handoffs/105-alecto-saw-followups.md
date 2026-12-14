# 105: Alecto saw orbit follow-ups (combat moves through the orbit checks, side seeding)
Status: OPEN
Owner: Codex

## Goal
Close the two P2 findings from the late Codex review of 100, so that while the saw orbit is engaged the hero's ordinary combat moves cannot undo the orbit, and the orbit side is chosen and reversed for the right reasons. Keep the 100 behaviour otherwise.

## Context
- Read `collab/handoffs/100-alecto-saw.md` in full (rounds 1-3, the replay tables and the follow-ups at the end).
- Code: `agent/policy/heuristic.py`, `_alecto_saw_walk`, `_reset_alecto_saw`, `_alecto_threats`, the `_ALECTO_SAW_*` constants, and the three call sites near the end of `_choose`.
- Findings to fix:
  1. P2: while the saw orbit is engaged (`_alecto_saw_engaged`), ordinary combat headings (the chooser's own walks, not only IDLE/CAST approaches) bypass the orbit's clearance and persistence checks, so they can break the ring. Rank them through the same checks (walls, pits, traps, lava, ranged guard, stall memory, radial rule, persistence). Dodges, wind-up reflexes and the 097 rage hold keep priority and are not rewritten.
  2. P2: the side rule. Seed an unset side from the previous heading's tangential sense; reverse an established side only after a block on the immediately preceding decision (check that the current two-block rule cannot be bypassed, e.g. by a block, an unreached decision, then a block).
- Lead decision on casts: casts stay as 100 round 3 left them (the walk replaces only the movement; the button is kept). Do not change this.
- Tools: `tests/offline_alecto_saw_replay.py` (open and closed loop, optional earlier heuristic as a third policy), `tests/offline_alecto_rage_replay.py`, `tests/offline_tisiphone_replay.py`. Fight extracts in the main checkout under `runtime/analysis/live074/` (copy to your worktree's `runtime/`, which is git-ignored).

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/test_alecto.py`, `tests/offline_alecto_saw_replay.py`, this handoff's Report section.
- Must not touch: `mod/`, `agent/env/`, `scripts/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Visible information only: the policy uses obs and its own input history; `info` only for offline scoring.
- The user is using the Mac. Do not launch the game, touch saves or install the mod. Run everything under `nice -n 19`; keep to one process at a time.
- Public repo: no absolute home paths or personal details in committed files. British English, no em-dashes. Commit only on branch `fix/105-alecto-saw-followups` in your worktree, staging specific paths. Every number in the report traces to a command you ran.

## Acceptance criteria
- Regression tests in `tests/test_alecto.py`, one per finding (plus the bypass case for 2), that fail on main and pass after. Say how you checked they fail on main.
- Saw replay (open and closed loop, main as baseline, main also as `earlier` or omitted): report the same closed-loop table as 100 round 3 (radial reversals, A->B->A flips by angle, 180-degree flips, saw/passthrough flips, orbit-side flips, entries into 240, mean distance, attack and cast presses, idle and swing within 240). Orbit-side flips (46 on main) should fall; 180-degree flips must not rise above main's.
- Rage replay: projected arrivals and hold stand-stills no worse than main. Megaera and Tisiphone: 0 decisions changed.
- `nice -n 19 conda run -n hades python -m pytest -q tests` (full suite) and `python -m pyflakes scripts agent` clean; `git diff --check` clean.

## Report
(owner fills in: changes, verification with commands and results, open issues, disagreements)
