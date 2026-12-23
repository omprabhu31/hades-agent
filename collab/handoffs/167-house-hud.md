# 167: A House HUD that never comes back
Status: IN REVIEW
Owner: Claude (lead)
Branch: `fix/167-house-hud`

## Goal
A HUD that stays hidden in the House must not stop the agent and end a batch.

## Context
live096 ended about 7 minutes early. After a dialogue in Zagreus's bedroom the HUD stayed hidden. `ready_for_action` waits for the HUD, so the loop took a short step down about every 1.5 s, reached the bottom wall, and stood there until the 240 s watchdog stopped the batch.

In `UIScripts.lua` a step shows the HUD only if nothing is left in `CombatUI.Hide`. A dialogue adds the reason "Speech" (`Narrative.lua:343`) and takes it out only if its own flag is still set. That a stale "Speech" was left behind is an inference: the mod does not log `CombatUI.Hide`.

## Change
- `ready_for_action(obs, hud_wakes)`: after `MAX_HUD_WAKES` (4) steps without a HUD the agent goes on. Open screens and engine menus still hold it.
- `scripts/run_agent.py` counts the steps, resets the count when the HUD is drawn or the hero leaves the House, and alternates down and up.

## Verification
- Unit test and a run-loop test with the bedroom exit; the run-loop test fails when the count is not passed on.
- Full suite in four parts: 2,565 passed, 10 skipped, 1 xfailed. pyflakes clean.
- Not run in the game.

## Open
If the stale reason lasts into the next escape attempt, the HUD stays hidden there until the next dialogue clears it, and the agent has no health reading until then.
