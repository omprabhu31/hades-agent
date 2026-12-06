# 085: Tisiphone avoidance from her drawn charges (084 proposals 1-3)
Status: OPEN
Owner: Claude subagent (Codex out of usage until 20:24 GMT)

## Goal
Against Tisiphone (`Harpy3`, A_Boss03) the hero stops attacking through her drawn charges: it moves away from `Fury3BeamCharge` (whip chain or orb ring) and sidesteps `TisiphoneWhipLassoCharge`, and keeps clear of the orb ring after a ring-length charge. These caused both kills in session 070.

## Context
- Read the 084 Report first (`collab/handoffs/084-tisiphone-deaths.md`) and the Furies section of `docs/knowledge/enemies_bosses.md`. Proposals 1-3 are this task. Proposals 4 (side beams after the lunge) and 5 (lightning centres into obs) are not.
- Key facts from 084:
  - `Fury3BeamCharge` is exported in `obs` (enemy `windup`). If it is still showing after 0.55 s, it was the whip chain in every sample. If it ended by 0.50 s, it was the 36-spoke `HarpySlowBeam360` ring, whose orbs hit 1.1 to 2.1 s later.
  - Whip combo 3 is a 450-radius burst.
  - `TisiphoneWhipLassoCharge` is in `obs` for the full 1.0 s before each lasso hit, but not in the dodge tables, so the agent stood and attacked through it. The lasso reaches about 1100.
- Existing machinery to reuse: the wind-up reflex and dodge tables in `agent/policy/heuristic.py` (`_windup_reflex`, the Alecto rage hold from 064/069/076, and Meg's fan reconstruction). Shot positions in `info.shots` are logging only and must not be used as policy input. The orb ring must be reconstructed from Tisiphone's visible position and facing when the pose ends, as Meg's fan is.

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/env/navigation.py` (083 is changing it), `agent/macro/`, `scripts/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input (drawn poses as exported in obs, positions, facing, HUD); hidden values (info.shots, AI timers) only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Tests (fail before, pass after):
  - With `Fury3BeamCharge` on Tisiphone within reach, the policy does not attack and moves away; it does not dash back towards her centre while a ring may follow.
  - After a charge that ends by 0.50 s, the hero keeps out of the reconstructed ring band until the tick window passes.
  - With `TisiphoneWhipLassoCharge` within about 1100, the hero sidesteps rather than standing and attacking.
- Replay check: run the policy offline on the two session 070 fights. live070b A_Boss03 is in `runtime/logs/live070b.jsonl`. live070d A_Boss03 is in `runtime/logs/live070c.jsonl`, where live070d also logged. Report how many decisions in the 1 s before each recorded hit would now differ (move away or no attack instead of attack), and confirm Megaera and Alecto decisions are unchanged.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` are clean. `git diff --check` is clean.
- Commit on branch `fix/085-tisiphone-avoidance` only. Do not push.

## Report
(owner fills in)

### Round 2 (lead, after review of 06806e5)
Grok APPROVE: the age bands match both fights; she is still attacked, though more slowly; the ring geometry matches the scripts. Antigravity CHANGES REQUESTED. It found no correctness, visible-information or safety defects, but three rules are not load-bearing: mutating each leaves every test passing. Round 2 (tests; code only if a test exposes a bug):
- P2: `_TISIPHONE_COMBO2_HOLD` (the 0.8 s disc after a charge that ended below 0.35 s) is untested. Add a post-charge case: within 0.8 s the hero keeps off her and does not attack.
- P2: ring expiry is untested. Mutating `_TISIPHONE_RING_RANGE = 1e9` (never clears `_tisiphone_ring`) passes. Assert the ring state clears after the window, and that behaviour then equals a fresh policy.
- P2: the urgent `tisiphone_dash` flag is never required. Add a case where only a dash escapes in time: a walk step would leave the hero inside the orb path or the whip disc.
- P3 (Antigravity, optional): the whip-hold cancellation on a later non-charge pose, and ring retention when `boss is None` mid-room.
- P3 (Grok, note only): the replay script covers live070b and live070c only. Correct the Report if it implies session058, session059 or live070 were replayed.
