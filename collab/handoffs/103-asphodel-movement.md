# 103: Asphodel movement analysis
Status: DONE (2026-12-14; report runtime/analysis/asphodel/report.md, git-ignored)
Owner: Claude subagent (Opus 5.5, medium), analysis only

## Goal
Explain, with numbers from recorded play, why the agent's movement in Asphodel shows many micro-adjustments and apparent confusion (the user's observation, 2026-12-14, suspecting the lava and the fire AOE attacks), and propose ranked, concrete fixes to the hand-written policy. No code changes in this task.

## Context
- Read `AGENTS.md` (hard rules), `docs/plan.md` "How it works", and `agent/policy/heuristic.py` (movement choice, lava and terrain handling, ground-warning and threat avoidance, the unstick and walk planners), `agent/env/combat.py` (step timing), `agent/macro/driver.py` (non-combat walking).
- Data from live session live075 (2026-12-14, speed 1.0, four batches), all git-ignored:
  - Bridge log: `runtime/logs/live075.jsonl` (2.4 GB, one JSON line per message; `k == "obs"` lines carry `d.obs` (policy observation: hero, enemies, projectiles, ground warnings, terrain, room) and `d.info` (hidden, reward and logging only, e.g. `hero.onLava`, `heroDamage`, `groundWarnings`). Stream it line by line; never load it whole (16 GB RAM).
  - Runs: `runs/20261214T*-heuristic-live075*/` with `episodes.jsonl` (per room: room name, outcome, damage, steps, navigation stats), `inputs.jsonl` (every action: time, frame, movement, buttons, aim) and `clips/room_NNNN.mp4` (one per room visit; `clips.jsonl` maps clips to rooms and wall-clock times).
  - Asphodel rooms are named `B_*` (B_Combat*, B_MiniBoss*, B_Intro, etc.). 12 of the session's 24 deaths were in Asphodel.
- Tartarus rooms (`A_Combat*`) from the same session are the baseline for comparison.

## Scope
- May create files only under `runtime/analysis/asphodel/` (git-ignored) and scripts under the scratchpad or that folder.
- Must not edit tracked files, launch or touch the game, or install the mod. Run heavy scripts under `nice -n 19`, keep memory well below 8 GB.
- Visible-information rule: any proposed fix may use only `obs` fields (what a player sees), never `info`. `info` may be used to measure (e.g. lava contact, damage sources).

## Acceptance criteria
- `runtime/analysis/asphodel/report.md` with:
  1. Metrics per area (Asphodel combat, Asphodel mini-boss, Tartarus combat): heading changes per second, 180-degree A->B->A reversals per minute, fraction of steps idle or paused, distance walked per unit of net displacement, lava contacts and lava damage per room, damage by source.
  2. Attribution: for each burst of dithering, what the policy was reacting to (lava edge or terrain, a ground warning or fire AOE, enemy proximity, target switching, walk-planner reroutes), with counts, and the code path in `heuristic.py` (file:line) responsible where it can be identified (e.g. by replaying recorded observations through the current policy offline).
  3. At least three concrete clips (path plus time range) that show the worst behaviour, with a description of what happens.
  4. Ranked fix proposals (expected effect, risk, how to verify offline), using visible information only.
- Every number traces to a script output; include the scripts' paths and commands.

## Report
(owner fills in)
Claude subagent, 2026-12-14. Offline replay of recorded observations through the current policy matches recorded moves in 96.8% of Asphodel and 97.8% of Tartarus decisions. Asphodel combat (22 visits) against Tartarus combat (212): 135-180 degree reversals 16.7 against 8.0 per minute; heading changes per second 1.81 against 2.30 (overall turning is not higher, the excess is reversals); lava 1.73 contacts, 1.46 s and 9.8 HP per visit (13% of Asphodel damage); damage per visit 73.7 against 24.5 HP.
Causes: (1) close-range toward/away ping-pong, 322 of 404 Asphodel reversals: under 100 units and facing the target the hero steps away (heuristic.py 4413-4415, bombers included even in reach), which turns him, so the next decision walks back (4422-4424); two thirds against SelfDestruct, Pitcher and Grenadier. (2) Lava-edge loop: 33 contacts, 16 outside the mapped lava (likely temporary magma); the exit (3737) runs only inside mapped lava and the next step's approach, walk or moving cast heads back in. (3) Spawn-wait shuttling (_await_spawns 4027-4049), 22 reversals. Fire AOEs are minor (threat zone at 3% of reversals, dodges 5%).
Ranked fixes: close-range spacing; lava-exit memory; spawn-wait hysteresis; optional mod export of drawn magma puddles (visible-information question, unconfirmed). Fixes go to handoff 104.
