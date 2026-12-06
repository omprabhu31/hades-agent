# 073: Exit door never reached from a pit-edge ledge (A_Combat11), ending the batch
Status: OPEN
Owner: Claude subagent (Codex out of usage until 15:24 UTC)

## Goal
After combat, the agent must reach a lit exit door from wherever combat left the hero, including a ledge or peninsula where the straight line to the door crosses a pit. A room where the door walk keeps failing must not end a live batch (user rule: one stuck room must not waste a session).

## Context
- live070b (2026-12-06, run dir `runs/20261206T140111Z-heuristic-live070b`, observation log `runtime/logs/live070b.jsonl`, batch log `runtime/batch_live070b.log`):
  - Episode 52, A_Combat11 (Tartarus, depth 12), cleared at 14:46:34 UTC. The GiftDrop reward was collected. Then `macro.take_door` returned None three times (`door None` in the batch log, printed at `scripts/run_agent.py:1005`), and the stall guard stopped the batch after 240 s: `stuck in ('A_Combat11', 12, None, (), False, 0, 2) for 240 s out of combat; stopping` (`scripts/run_agent.py:613`).
  - Two lit doors: Shop at (3099.6, 7636.9) and RoomRewardMaxHealthDrop at (3645.7, 7363.4). `room.exitsUnlocked` was true. There were no enemies, pickups or screens.
  - The hero sat between (3795, 8341) and (3944, 8405), walking a short way and coming back, for the whole 240 s.
  - The screenshot `runtime/analysis/073/screen_stuck.png` shows the hero on the tip of a stone ledge with a Styx blood pit on two sides. The doors are beyond the pit to the north-west, so the route has to go back along the ledge first.
  - Evidence extract: `runtime/analysis/073/ac11_live070b.jsonl` (9,631 A_Combat11 obs lines). Room geometry: `runtime/geometry/A_Combat11.json`.
- Read: `agent/macro/driver.py` (`take_door`, walk helpers), the walk planner in `agent/env/planner.py` / `agent/env/navigation.py`, `scripts/run_agent.py` (door failures, `MAX_DOOR_FAILURES`, `ROOM_STALL_S`), `scripts/validate_walk_planner.py` (offline planner check against geometry), and handoffs 042 and 060 (door use and post-boss stairs).

## Scope
- May edit: `agent/macro/*.py`, `agent/env/planner.py`, `agent/env/navigation.py`, `scripts/run_agent.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`. Do not launch the game, send it input or install the mod.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input (positions, mapped geometry, doors shown). Hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Explain from the evidence and the geometry why `take_door` fails from that pose: no planned route, a route vetoed by a guard, a stuck-detection loop, or something else. Give numbers.
- Fix it so that a door walk from that pose (and similar ledge poses) reaches a door. If a room's door walk still fails after the retries, fall back to something that keeps the session alive, without unsafe input (for example re-plan from a different start, walk back to the room entry, or retry with a relaxed guard), and only stop as a last resort.
- A test using the A_Combat11 geometry and the stuck pose (skip cleanly when `runtime/` data is absent, as other runtime tests do). It must fail on main and pass after.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/073-door-from-ledge` only. Do not push.

## Report
(owner fills in: cause, changes, verification, what the next live session must check, open issues)
