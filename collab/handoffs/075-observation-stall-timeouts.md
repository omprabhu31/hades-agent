# 075: Combat timeouts and observation stalls (permission dialog, live070d)
Status: DONE (merged 76f694d; Antigravity and Grok APPROVE at a4e4133). Needs live confirmation: a Death Defiance revive must not pause or time out; a real freeze must still pause.
Owner: Codex

## Goal
1. When observations stop arriving while Hades is still the frontmost app (for example a macOS permission dialog freezes the game), the batch pauses like any other interruption and resumes the same episode when frames flow again. It must not count two "timeout" truncations and end the batch. A `runtime/STOP` file still ends it at once; the game quitting still ends it.
2. Explain the other combat timeouts in live070d, and fix them if the cause is ours.

## Context
- Combat `timeout` = no decision snapshot arrived within `step_timeout` (`agent/env/combat.py` around 541-557); `scripts/run_agent.py` retries the room once and stops after "two consecutive truncations in this room visit".
- live070c (run dir `runs/20261206T154054Z-heuristic-live070c`, obs log `runtime/logs/live070c.jsonl`, batch log `runtime/batch_live070c.log`): in A_Boss01 a dialog "Allow T3 Code (Beta) to access your microphone?" froze the game. The last observation was frame 1047 at 15:41:44 UTC; NSWorkspace still reported Hades frontmost. Episodes 1 and 2 were `timeout` (237 steps, then 1 step) and the batch stopped. Screenshot of the dialog: `runtime/analysis/075/dialog.png`.
- live070d (run dir `runs/20261206T154755Z-heuristic-live070d`, batch log `runtime/batch_live070d.log`, obs log `runtime/logs/live070c.jsonl` because the bridge session was not restarted):
  - B_Combat03 `timeout` at 15:50:18 (324 steps, 53.15 game s, hero 88 HP), recovered on retry (cleared, but the hero ended on 39 HP). The lead's full pytest run overlapped it (about 15:49 to 15:50), so CPU contention is a candidate.
  - B_Combat06 `timeout` at 16:24:20 (380 steps, 88.85 game s, hero 88 HP), recovered on retry. Nothing else heavy was running.
  - B_Combat05 death at 15:51:45: 62 decisions in 36.35 game s (about 0.6 s per decision, against about 0.19 s when it cleared in live070b), 0 damage dealt. Check whether decisions were slow (search cost from 072, contention) and whether that is a timeout-like stall.
- Handoff 054 (interruption pause) and 072 (GameWindowNotFound pauses) describe the existing pause path: `InterruptionPause` in `scripts/run_agent.py`.

## Scope
- May edit: `agent/env/combat.py`, `agent/input/*.py`, `agent/bridge/*.py` (Python only), `scripts/run_agent.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- For each live070d timeout and the slow B_Combat05 visit, state the cause with evidence from the logs (frame gaps, decision timings from inputs.jsonl, observation timestamps), or say plainly that it cannot be determined.
- A test: an observation stall with the game still running and frontmost pauses and resumes the same episode; a STOP file during the stall ends the batch; the game exiting during the stall ends it. Fails before, passes after.
- Any fix for a found cause comes with a test that fails before and passes after.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/075-observation-stalls` only. Do not push.

## Report

### Causes and evidence

- **live070c, A_Boss01.** The microphone permission dialog is visible in `runtime/analysis/075/dialog.png`. The observation log ends its uninterrupted sequence at frame 1047 (15:41:44.637 UTC) and resumes with 1048 at 15:47:44.518, a 359.881 s gap. The batch log records timeouts at 15:41:47.588 and 15:41:50.612. The focus check never detected the dialog, so combat waited for frames that the game was no longer producing and the visit exhausted its retry.
- **live070d, B_Combat03.** `inputs.jsonl` logs an attack at 15:50:15.160 and the release for the bank-pose wait at 15:50:15.275. It logs no further action until 15:50:19.769. The batch timed out at 15:50:18.280, 3.005 s after the release. In the shared observation log, frame 3827 (15:50:15.740) to 3828 (15:50:17.245) took 1.505 s, then frame 3829 arrived another 1.124 s later, after the timeout. The hero's pose was changing across those late frames. The gap interrupted the bank wait. The logs do not identify what held up the observations, including whether the overlapping test run contributed.
- **live070d, B_Combat06.** The movement-only action from frame 41044 was logged at 16:24:17.816, after the short pulse released. Frames 41050 (16:24:18.066) and 41051 (16:24:20.650) were 2.584 s apart. The first two consecutive samples after the bank wait's post-gap settling delay are 41053 and 41054. Frame 41054 arrived at 16:24:20.867, after the timeout at 16:24:20.843. The logs contain earlier stationary pairs in both rooms, but do not show which frames the combat process sampled. They establish that delivery gaps affected both waits. The cause of the observation gaps remains unknown.
- **live070d, B_Combat05.** The batch counted 62 decisions over 36.35 game seconds (0.586 s per decision). The 61 wall-time action intervals averaged 0.612 s with a 0.503 s median. The longest was 2.488 s between actions on frames 5377 and 5422. Combat observations kept arriving, with a maximum gap of 0.201 s, and the hero was already stationary by frame 5378. A live070b clear averaged 0.185 game seconds per decision (143.20 s over 772 decisions). Short bank pulses explain part of the live070d difference. Applying the bank settle rule to the publisher's recorded frames after logged actions gives a median of about 0.189 s across the 57 intervals with a stationary pair. An offline replay of the archived live070d policy and navigator on the logged action frames measured a 4.2 ms median and 52.7 ms maximum for the policy, and a maximum below 1 ms for navigator adjustment. The replay used recorded action frames and room geometry, with no live input or concurrent capture. It cannot reproduce the combat consumer's sampling, policy state at every actual decision, or scheduling. The logs cannot determine the remaining latency or assign it to search cost, contention or the bank-pose reader. No B_Combat05 timing change was made.

### Changes

- `agent/env/combat.py` lets the batch check observation freshness while waiting for a combat snapshot or a reset speed acknowledgement.
- `scripts/run_agent.py` treats a stale observation as an interruption. At 1x, the combat wait releases its input after a 1 s gap, ahead of the 3 s decision timeout. The pause requires newer observations and the existing HID idle period before refocus and speed restoration. A fight still in progress resumes under the same episode number and seed, with a fresh rollout. STOP and process exit remain terminal during the pause. The guard uses only bridge frame numbers and receipt times.
- `tests/test_interruption_pause.py` drives the real combat environment and batch loop against a frontmost fake game through brief and sustained gaps, STOP and game exit. The fake bridges and controllers in `tests/test_learn_cli.py`, `tests/test_macro_walk_detours.py` and `tests/test_step_limit_rescue.py` supply the live interfaces used by the guard.

### Verification and live follow-up

- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_interruption_pause.py -k observation_stall` failed all four new cases on the baseline and passed all four with the fix.
- The first full pytest run exposed 41 failures in runner test doubles that lacked the new interface. After updating the doubles, the affected test group passed all 196 tests. `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` then passed with 1277 passed and 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- In the next authorised live run, confirm a frontmost freeze logs an interruption, releases held input, then resumes the same episode and room clip after new frames and HID idleness. Verify speed is back at 1.0 before the next action, and check STOP and game exit during a pause. Compare the new `inputs.jsonl` with the observation log for gaps near 1 s and check whether regular transitions trigger spurious pauses.
- If B_Combat05 slows again with frames still arriving, capture wall time separately for policy search, bank-pose polling and input dispatch, with the action frame and the frames actually sampled during settling. That separates the remaining hypotheses.

### Round 2

- **B_Combat03 and B_Combat06 correction.** Both waits crossed Death Defiance during `_await_bank_pose`. In `runtime/logs/live070c.jsonl`, frame 3827 shows 0 HP with `dead: false`, and 3828 restores 88 HP after 1.505 s. Frame 3829 arrived another 1.124 s later with HP already at 88. The cause of that second gap is unknown. In B_Combat06, frame 41050 shows 0 HP with `dead: false`, and 41051 restores 88 HP after 2.584 s. The bank wait restarted its settling interval on recovery. The second settled sample, frame 41054, arrived 24 ms after the step timed out. `PlayerLastStandPresentationStart` slows the game clock to 0.005 for the presentation, which delays the bridge's game-time sampling.
- **Stall detection.** A frame with visible 0 HP and `dead: false` gets a 3.5 s freshness limit, with margin above the roughly 2.6 s presentation gaps seen at 1x. A freeze on that frame can still trigger the interruption path. The ordinary combat limit at 1x is 1.5 s, allowing the separate 1.124 s delivery gap after B_Combat03's revive. On startup, the guard measures time from the first missing observation and waits for the caller's timeout. The runner keeps polling in that interval.
- **Step timing.** All combat snapshot waits preserve the remaining timeout budget during the possible revive, capped by the same 3.5 s grace. The bank-pose wait still requires its settled samples. Eligible zero-HP frames continue to count for rewards, which preserves lethal-hit accounting. Timing uses the existing visible hero fields and bridge receipt times.
- **Open.** A blocking macro such as `walk_to` only gets the batch's observation guard after it returns. Live confirmation of revive and freeze recovery still needs an authorised run.

#### Round 2 verification

- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_interruption_pause.py -k 'death_defiance or missing_observation or revive-freeze' --tb=short` failed all five cases with the new tests overlaid on `119afd5` and passed all five with the fix.
- The first full suite caught a reward regression caused by excluding zero-HP frames. After restoring their eligibility, `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1282 passed and 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
