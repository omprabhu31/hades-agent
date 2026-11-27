# 026: Code review of task 025 (and the open task 021)
Status: DONE
Owner: reviewers Grok (Grok 4.7, high), Antigravity (Gemini 4 Hydrogen, high), Cursor (Composer 2.5). The code was written by Codex, so no Codex reviewer.

## Goal
An independent check of the code that implements `docs/knowledge/synthesis.md` before it is run in the game and used for training.

## What to review
- Primary: `git diff d89e244..a9fb86b` (three merged Codex branches):
  - part L: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/observations.py`, `agent/env/combat.py`, `agent/learn/network.py`;
  - part M: `mod/AgentBridge.lua`, `docs/game_state_reference.md`;
  - part P: `agent/macro/*.py`, `scripts/run_agent.py`;
  - and the tests for all three.

  The brief they built from is `collab/handoffs/025-implement-synthesis.md` (shared schema); the plan is `docs/knowledge/synthesis.md`.
- Also, two earlier lead fixes in the mod: commits 3da0098 (Trial door gods) and 04dcb99 (invisible enemies).
- Secondary (task 021, so it can close): commits 632c934 and b24c442 (live-session fixes: Mirror reach, prompt-aware House walks, HUD wake, idle stop checks, door detours, optional whiff penalty).

## Hard rules that matter
- (5) The policy observation (`obs`, and anything the heuristic, the encoder or the macro rules read) carries only what is drawn on screen. Hidden values are in `info`, used for reward and logging only.
- (4) The mod is read-only. Wrappers forward the original once with identical arguments, returns and errors. They never `wait`, never call `Random`, and never write game or enemy fields. Global tables are in `SaveIgnores`.
- (6) Milestone evaluations at game speed 1.0.
- (1) Never touch `Profile1*` saves.
- (7) One Hades instance.

## Scope
READ-ONLY. No edits, commits or pushes. Do not launch or touch the game. No network. Throwaway files only under `/private/tmp`, deleted afterwards.

Allowed checks:
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`

Game scripts for fact checks: "~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/*.lua" and the sibling `Game/` sjson.

## What to check
1. Rule 5: any hidden value reaching `obs`, the encoder, the heuristic or the macro rules; any `obs` field not gated on its drawn cue, or not cleared when the cue ends, the unit dies or the room changes.
2. Rule 4: any mod wrapper that could change gameplay or break when the wrapped function errors, yields or is called with nil arguments; any Lua error path that could stop the snapshot loop.
3. Correctness against the plan: wrong thresholds, inverted conditions, field-name mismatches between the mod and the Python readers, and fallbacks that do the wrong thing when a new field is absent (old logs, or the mod not yet installed).
4. The learning pipeline: does BC still train on old logs plus new ones? Is the 407-feature layout consistent between the encoder, the network and the dataset? Do the reward terms default to off?
5. The run loop (`scripts/run_agent.py`):
   - Could a change hang a live run or skip the stop and safety checks?
   - Could it gift or spend in the wrong room?
   - Could it bypass the `D_Hub` stop?
6. Tests that do not test what they claim.

## Report
- First line `VERDICT: SIGN OFF` or `VERDICT: CHANGES NEEDED`.
- `CHANGES NEEDED` only for a defect that would give a wrong result, break a rule, hang or crash in realistic use.
- Then findings ranked blocker / should-fix, each with `file:line`, the problem and a concrete fix, then "Optional hardening".
- Concise, no praise.

## Result: Grok, Antigravity and Cursor all SIGN OFF (round 1)
Fixed after review (lead):
- STOP checks in pure polling loops: `house._wait`, `mirror._wait_for` and `Macro.walk_to` now call `Controller.ensure_safe` each iteration (Cursor should-fix 1-3).
- `choose_door` drops `TrialUpgrade` (Chaos gate) doors until gate costs are handled (Cursor should-fix 4).
- Heuristic: `EnemyWretchThugAttackChargeFast` added to the lunge table; the dead `EnemyHydraSlamCharge` whirl entry removed (its wind-up pose is idle, so it is never exported); the axe reflex skips disabled axes (Antigravity optional).
- Test for an unparented wave on the swing tick; mutation-checked (fails with the fallback disabled) (Antigravity optional).
Not taken (optional, recorded for the live session): Grok's notes on `SetAnimation` clearing overlay cues, one-shot fx lifetimes, undrawn-owner decals, fountains restored empty, the extra `GetWeaponProperty` read and the `neutral` fallback. Each would trade one small error for another, so the live session checks them first.
Task 021 (session-015 fixes) is covered by this sign-off.
Status: DONE.
