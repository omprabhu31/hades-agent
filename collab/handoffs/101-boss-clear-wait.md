# 101: Won Fury fights logged as timeouts (098 regression)
Status: DONE (merged 2026-12-14; live check in batch 3)
Owner: Claude (lead)

## Goal
A won boss fight ends the combat episode as "cleared", not "timeout".

## Context
live075 batch 1: all six Fury fights the agent survived ended as "timeout" (3 Megaera, 1 Tisiphone, 2 Alecto); the macro carried on into the next room each time. In runtime/logs/live075.jsonl, first Megaera fight: combat turned false at frame 3873, `requiredEnemies` was False for all 159 rows from 3873 to 4031, and the bridge latched `encounterEnding {id 4, cleared}` at frame 4030 (about 8 s later, the boss death presentation). Since 098 a clear needs that latch, but each step waits only `step_timeout` (3 wall seconds) for a usable frame, so the step timed out first.

## Change (agent/env/combat.py)
`_await_snapshot` gains `encounter_end`. While a snapshot shows combat false, no pause, no death and `requiredEnemies is False` (hidden, used for wait timing only), the step deadline is extended, capped at `ENCOUNTER_END_GRACE_S = 20` wall seconds, the same way as the Death Defiance grace. Used by the three step waits (ready, post-action, bank pose), not by reset.

## Tests
- `test_boss_death_presentation_waits_for_the_latched_clear` (fails on main): 0.3 s of combat-off frames with no required enemies against a 0.05 s step timeout, then the latch: outcome cleared.
- `test_combat_off_with_required_enemies_still_times_out`: with required enemies alive the timeout is unchanged.
- tests/test_env_combat.py 113 passed (full suite after the live batch).

## Report
(Reviewers.)

## Round 2 (lead)
- Antigravity P1: the 20 s cap restarted on every re-entry into the pending state. Now one budget per wait (`end_budget`), reduced by the time used in each pending streak. Test `test_encounter_end_grace_is_one_budget_per_wait` (100 ms budget, 0.1 s streaks with one-frame flickers) fails on round 1 (frame 46 reached) and passes.
- Antigravity P2: the encounter-end and Death Defiance graces can add while both are pending; accepted, still bounded (step_timeout + 20 + 3.5 s). P3 (held wait spins): unchanged, as for the existing graces.
- Antigravity confirmed 20 s covers the scripted boss presentations at speed 1.0 (Furies 8.15 s, Hydra 6.15 s, Theseus 6.65 s, Hades 11.95-13.15 s without dialogue; dialogue and the run-clear screen pause the game).

## Round 3 (lead)
- Grok P1: after Hades dies, his dialogue and the run-clear screen wait for input, so the latch cannot arrive inside the step (scripted waits alone 13.15 s; dialogue and the screen do not advance). `_encounter_end_pending` now counts menu screens, and when the wait gives up on a frame that is still pending (combat off, hero alive, no live required enemy) the step scores "cleared" (room change if the room changed). The hidden `requiredEnemies` is used for wait timing and outcome only, never policy input. Test `test_hades_dialogue_after_the_kill_still_scores_a_clear` fails on round 2 and passes. With required enemies alive the outcome is still "timeout".
- Grok P3 (tests never reach the cap): the budget and Hades tests now run to the cap with a 0.1 s budget.
- tests/test_env_combat.py 115 passed.

## Reviews (lead)
- Round 1 (0fe0bee): Antigravity REQUEST CHANGES (cap restarts on re-entry; grace stacking), Grok REQUEST CHANGES (Hades dialogue and run-clear screen: a Hades win still timed out).
- Rounds 2-3 (da9a7ab, 01b3662): Grok and Antigravity APPROVE (Antigravity P3s: a microsecond reader race can still score timeout; a false clear needs an Infernal Trove plus a boon menu in a wave gap, which the agent never does).
