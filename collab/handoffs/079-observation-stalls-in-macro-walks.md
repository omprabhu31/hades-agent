# 079: Observation stalls inside blocking macro walks (075 follow-up)
Status: DONE (merged; Grok and Antigravity APPROVE at 9906628; 122 live exits show at most a 0.652 s frame gap before LoadScreen). P3 open: house.py and mirror.py polls and the direct gift and Esc taps skip the guard (a freeze after a gift tap can latch the visit as unconfirmed); 11 guards have no dedicated stall-timing test. Needs live confirmation.
Owner: Codex (WIP 8bb8946), finished by a Claude subagent

## Goal
When observations stop arriving (for example a macOS dialog freezes the game) while a blocking macro is running, such as `walk_to`, a door walk, a shop or boon-menu macro or `talk_to`, the batch pauses and later resumes, as it does in combat since 075. It must not keep sending movement into a frozen game, give up on the macro, or count a failure for a door, pickup or story approach. `runtime/STOP` still ends the run at once, and the game exiting still ends it.

## Context
- 075 (merged 76f694d): `InterruptionPause.check_observations` in `scripts/run_agent.py` (about lines 349-420) raises `ObservationStalled` (an `InputOverride`) when the newest frame is too old: 1.5 s at 1x, plus a 3.5 s grace for zero-HP Death Defiance frames. Combat calls it. Read `collab/handoffs/075-observation-stall-timeouts.md`, including its Open note.
- The out-of-combat loop in `scripts/run_agent.py` catches `InputOverride` and calls `pause_for_override`, which shifts `deadline`, `stall_since` and, since 077, `first_door_refusal`. Macros in `agent/macro/driver.py` block for up to tens of seconds (`walk_to`, `_take_door`, `_walk_geometry`, `talk_to`, shop and boon helpers). They check focus and other input overrides, but not observation age.
- 077 (merged 7009a48) changed door retries and refusal counting in both files. Read its handoff.

## Scope
- May edit: `agent/macro/*.py`, `agent/input/*.py`, `agent/bridge/*.py` (Python only), `scripts/run_agent.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/policy/` and `agent/env/navigation.py` (handoff 078 is changing those). Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Tests (fail before, pass after): an observation stall during a blocking `walk_to` (and during a door walk) releases held keys, pauses, and resumes the room without counting a door failure; a STOP file during that stall ends the run; the game exiting during it ends it. Legitimate gaps must not pause: a LoadScreen after a door press, and the Death Defiance grace if it can occur mid-walk.
- Held input is released at the start of the pause (no stuck WASD into a frozen game).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean. Note: worktrees lack `runtime/geometry/B_*.json`, which drops about 24 tests compared with the main checkout.
- Commit on branch `fix/079-macro-observation-stalls` only. Do not push.

## Report

### Changes
Codex's WIP (8bb8946) was reviewed and kept, with two fixes and one extra test.

- `agent/macro/driver.py`: `Macro` takes the batch's `check_observations` guard. `obs()`, `_snapshot()` (every frame read in `walk_to` and the walks built on it), `wake_hud`, `interact`, `close_screen` and `click_ui` call it first, so a stall raises `ObservationStalled` (an `InputOverride`) out of any blocking macro; `walk_to`'s `finally` releases movement on the way out. A walk that times out on a frame older than `SETTLE_LATENCY` now waits for a new frame (or the guard) before returning False, so a short leg cannot end inside a stall and look like a failed approach. Attempt counters are spent only after the input is sent: door presses (`presses`, `far_presses`), the `talk_to` ring index, boon picks (`_last_pick`, `_refused_picks`), shop ware tries (restored if the press is interrupted) and ordinary pickup tries.
- `scripts/run_agent.py`: the runner passes `pause.check_observations` to `Macro`. `pause_for_override` also credits the pause to the shop budget and returns the paused seconds. The post-press door wait checks freshness until a LoadScreen is seen; a stall there pauses, shifts `t0` and keeps waiting for the press's result instead of counting a refusal. The boon-menu close wait checks freshness and shifts its timers across a pause. Dialogue clicks and shop close retries are counted after the input is sent.
- Fixes to the WIP (this round): the boon-menu close wait called `macro.obs()`, which broke `test_runner_pauses_the_shop_budget_for_a_boon_menu` (a fake macro returns None); it now reads `bridge.latest_obs`/`bridge.policy_obs()` with the guard. The 077 case "stale frames" (2 s old frames after a press) is now a real stall by 075's definition and pauses; the case became "stale revive frames" (zero-HP Death Defiance frames, 2 s old, inside the 3.5 s grace), which still covers 077's idle-timer guard (it fails with that guard removed).
- Tests: `tests/test_interruption_pause.py::test_blocking_macro_observation_stall` (10 cases, real `Macro` and runner) and `test_macro_presses_and_clicks_check_the_stream_first`; fakes in `tests/test_interruption_pause.py` and `tests/test_step_limit_rescue.py` gained `pause_shop_budget`.

### Verification
- On 14bb88f with the new tests copied in, `pytest -q tests/test_interruption_pause.py tests/test_macro_walk_detours.py tests/test_step_limit_rescue.py`: 8 failed, 212 passed. Failing: `test_blocking_macro_observation_stall[pickup-resume, door-resume, door-short-walk, door-stop, door-exit, door-after-press, story-resume, ware-resume]`, all on behaviour (no pause, door or pickup failure counted, STOP or exit not raised). `door-revive` and `door-load` pass on the baseline as intended (legitimate gaps must not pause).
- Mutation checks on this branch: without the `walk_to` trailing wait, `door-short-walk` fails; without the post-press freshness check, `door-after-press` fails.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 1297 passed, 16 skipped. `pyflakes scripts agent` clean. `git diff --check 14bb88f` clean.

### Next live session must check
- A frozen game mid-walk or mid-door-walk logs `interrupted` within about 1.5 s, held keys are up, and the room resumes without `door press refused` or `cannot reach a door`.
- Ordinary door transitions do not pause: in 077's evidence frames kept arriving between the press and LoadScreen, but a transition with a frame gap over 1.5 s before LoadScreen would now cost a pause (about 20 s of HID idleness), not a failure. Compare `inputs.jsonl` against the observation log for that.

### Open
- House macros in `agent/macro/house.py` and `mirror.py` read `bridge.policy_obs()` directly; their walks go through `walk_to` and are guarded, but their own reads are not.
- No end-to-end test drives a stall during the boon-menu close wait; the guard on `click_ui` is unit-tested.
