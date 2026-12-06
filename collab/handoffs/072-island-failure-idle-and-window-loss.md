# 072: Idle after island failures (B_Combat05) and a hidden window ending the batch
Status: DONE (merged 577928d; Grok and Claude APPROVE at fcacbb8, Antigravity CHANGES REQUESTED at 8627f16 fixed in round 2). Lead note: P3s open: recovery can pace a dead-end bank strip longer than the 10-entry trail; the revisit score is a half-plane penalty; the 40-step live070 test does not pin the bounce by itself (the corner test does). Needs live confirmation.
Owner: Codex

## Goal
1. When every visible enemy is an island-approach failure at the hero's pose, the agent must not stand still for the rest of the room. It must try something else that can make progress (for example move to a different bank position and search again, use a ranged attack or cast if one can reach, or another approach the evidence supports).
2. A Hades window that stops being visible (another app in front, a call, a Space change) must pause the batch like other interruptions, and resume when the window is back, instead of ending the run. A STOP file must still end it at once.

## Context
- live070 (2026-12-06, run dir `runs/20261206T123214Z-heuristic-live070`, observation log `runtime/logs/live070.jsonl`):
  - Episode 11, B_Combat05 (Asphodel, depth 17): `step_limit` after 1,800 steps, 0 kills, 0 damage dealt or taken, `paused_steps` 1,679. The hero stood at (5781.1, 8126.2) for about 4 minutes while two BloodlessGrenadiers stayed near (4100-4300, 7600-8100), with line of sight, firing nothing.
  - Offline replay (`runtime/analysis/072/replay05.py` over `runtime/analysis/072/bc05_live070.jsonl`, frames 14600-15200, `UnstickPolicy(HeuristicPolicy())`): both grenadiers end up in `CombatApproach._island_failures` keyed to the hero's pose with radius 240; after that the policy returns movement 0 every decision. Because the hero never moves, the failure disc keeps covering it, so nothing changes.
  - B_Combat05 had an earlier `step_limit` with 0 kills on 2026-12-05 08:40, so this predates the 068 follow-up, but the merged 068 retirement may make it more likely.
  - The batch retried the room once, then ended with `GameWindowNotFound: The Hades window is no longer visible.` (`agent/input/quartz.py:159`). The screen was not locked; the window was behind other apps. The user's standing rule: calls and pop-ups must not end a run; the agent pauses and resumes on its own (see handoff 054 and `scripts/run_agent.py` interruption handling).
- Read: `collab/handoffs/068-island-approach-livelock.md`, `collab/handoffs/054-*` (interruption pause), `agent/env/navigation.py` (CombatApproach), `agent/policy/heuristic.py`, `scripts/run_agent.py`, `agent/input/quartz.py`. Room geometry is under the main checkout's `runtime/geometry`.

## Scope
- May edit: `agent/env/navigation.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `scripts/run_agent.py`, `agent/input/*.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Explain from the replay why the island search fails from that pose (no route at all, budget, a guard rejecting the crossing) with numbers.
- A replay-based test on the B_Combat05 frames (or a minimal fixture derived from them, since `runtime/` is not committed: skip cleanly when the data is absent, like other runtime tests) showing the agent leaves the idle state and makes progress within a bounded number of decisions. It must fail on main and pass after.
- A test that `GameWindowNotFound` during a batch pauses and resumes rather than ending the run, and that a STOP file still ends it. Fails before, passes after.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/072-island-idle-window` only. Do not push.

## Report

### Cause

- In the live070 replay, the ordinary search for Grenadier 1000002 returned no route after 8 calls, including 7 pending slices. Escalated searches for 1000001 and 1000002 also exhausted their frontiers after 9 and 10 calls respectively, within their slice allowances. Unlimited dry-and-dash searches at the same starting positions and 190-unit search radius returned no route for all three attempts, including with the 27 routing zones removed. The Grenadiers use the policy's melee approach, so the 3 visible casts did not extend that radius.
- The macro planner's diagnostic mixed route found a crossing from (4712.5, 7587.5) towards (4416.3, 7735.6). Along that 331.2-unit leg, lava spans distances 83.4 to 181.2 from takeoff. The nominal dash from that takeoff has only 4.1 units of clearance over its landing span, below the 20-unit guard. This is one example of a crossing outside the combat planner's dry-and-dash route set. The combat replay never adopted a crossing that was later vetoed.
- At (5781.1, 8126.2), both targets had failed by frame 14828. Ordinary failure reuse checks a 150-unit pose radius and escalation retirement checks 105 units. The 240-unit value in the context is the melee strike range. The away-only fallback produced 36 idle actions in the final 36 sampled decisions, leaving both pose conditions unchanged.
- Quartz reported the hidden window as terminal input loss. The controller could latch that error while releasing input, and watchdog refocus could turn it into an `input_lost` result.

### Changes and evidence

- When every visible enemy's island approach has failed at the current pose, the heuristic can move along the dry bank. It checks mapped terrain, lava clearance and visible routing hazards, favours less recently visited positions and then shorter distance to an enemy. It preserves the guard for the input-time Navigator check. When a search from a new pose fails, recovery can keep moving instead of reversing towards the old pose. Active hazard avoidance and the existing route and search limits still apply.
- On the same fixed 150 replay decisions, idle actions dropped from 56 to 19, with no idle actions in the final 36. With a 48-unit Navigator guard and 35-unit projected strides, the policy started a fresh search from 206.9 units away on decision 7. The hero moved 306.7 units from the starting pose by decision 9 and reduced the nearest enemy distance from 1572.8 to 1266.8. The projection updates the hero position and keeps the recorded enemy positions fixed.
- Window loss now uses the interruption pause in the shared runner and propagates through watchdog refocus. The runner releases held input, retries while the game is running, retargets the recovered window and resumes after the original speed is acknowledged. The batch test verifies the same episode resumes after one refocus fails, and that a STOP created on that failed attempt prevents any further attempt or gameplay input.

### Verification

- Exported `9aed5ba` with `git archive` and ran the same four focused regressions against the export. All four failed there and passed with the fix. The selection was `-k 'window-resume or window-stop or window_loss_during_refocus or live070'` across `tests/test_interruption_pause.py`, `tests/test_bc05_combat_approach.py` and `tests/test_env_combat.py`.
- With an empty `HADES_TEST_RUNTIME`, the live070 selection reported 1 skipped and 13 deselected.
- `HADES_TEST_RUNTIME="$runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`, with `runtime` set to the main checkout's runtime directory, reported 1259 passed and 16 skipped in 34.81 s.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` both exited 0.

### Next live session

- At normal speed, confirm the guarded pulses move the hero away from the failed bank, that a fresh approach can reach a valid attack position and that B_Combat05 can clear. Record the clip and compare displacement, damage and kills with live070. The offline result establishes movement and a fresh search, with the final crossing and room clear still open.
- Hide the window during combat and confirm released inputs, an interruption event, speed restoration, re-targeting and continuation in the same episode when the window returns. On a separate interruption, check that creating `runtime/STOP` ends the batch before it can resume.

### Fix round 2

- Bank recovery scores revisits along the projected movement segment. A return towards a recent pose now counts even when the guard projects past that pose. In the frame 14828 corner regression, the old heading 6 returned exactly to the start of the 18-unit north-east pulse. The new policy chose a different guarded heading. In the longer replay projection with 18-unit steps, the first fresh search started 176.9 units from the failed pose and displacement reached 315.4 units by decision 18.
- The recovery check uses the same ordinary search cap as `CombatApproach.move`. A target with its ordinary slices spent counts towards the all-target fallback outside the earlier failure discs. The regression exhausts the visit's escalation allowance across two targets and simulates a final cast hit 175 units from the old failure pose. Recovery re-enters, and a subsequent replan attempt keeps the budgets spent.
- The corner and budget regressions both failed on a `git archive` export of `8627f16` and passed with the fix. The focused selection `-k 'live070 or relatches'` with the main runtime reported 3 passed. With an empty runtime it reported 1 passed and 2 skipped.
- `HADES_TEST_RUNTIME="$runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`, with `runtime` set to the main checkout's runtime directory, reported 1261 passed and 16 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` exited 0.
- Verification was offline. The next normal-speed live session still needs to confirm a valid crossing and a room clear.
