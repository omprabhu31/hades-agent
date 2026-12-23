# 167: A House HUD that never comes back
Status: DONE (merged, not run in the game)
Owner: Claude (lead)
Branch: `fix/167-house-hud`

## Goal
A HUD that stays hidden in the House must not stop the agent and end a batch.

## Context
live096 ended about 7 minutes early. After a dialogue in Zagreus's bedroom the HUD stayed hidden. `ready_for_action` waits for the HUD, so the loop took a short step down about every 1.5 s, reached the bottom wall, and stood there until the 240 s watchdog stopped the batch.

In `UIScripts.lua` a step shows the HUD only if nothing is left in `CombatUI.Hide`. A dialogue adds the reason "Speech" (`Narrative.lua:343`) and takes it out only if its own flag is still set. That a stale "Speech" was left behind is an inference: the mod does not log `CombatUI.Hide`.

## Change
- `HudWait` in `agent/macro/house_route.py`: a step after each second without a HUD, down and up in turn. After `MAX_HUD_WAKES` (7, over 8 s) the agent goes on without it. A drawn HUD, an open screen, an engine menu or another House map starts the count again.
- Open screens and engine menus still hold the agent.
- `house.jsonl` gets a row `hud: "stays hidden"`, so attempts played without a HUD can be found.

## Reviews (of the first version, 3d12ed0)
Antigravity and a fresh Claude session (Grok and Codex out of usage): both approve with changes. Taken: the timer is cleared when the HUD comes back, the reset is tested, the wait is longer than the longest presentation found that blocks input (`KeyAchievementPresentation`, about 7.5 s), the run log row, and the wider "Open" note below. They disagreed on carrying the count over to the next House room; it now starts again there, at the price of about 10 s a room in this rare case.

## Verification
- Four deliberate faults (count ignored, never reset in the loop, count kept on reset, kept across maps) are each caught.
- Full suite in four parts: 2,572 passed, 10 skipped, 1 xfailed; afterwards only a test changed, and its two files pass (66). pyflakes clean.
- Not run in the game.

## Open
If the stale reason lasts into the next escape attempt, the HUD stays hidden until the next dialogue clears "Speech". Until then the mod sends no health, money, cast ammo, call pips, Death Defiances or boons, so the policy does not cast, buys nothing and loses its health-based choices, and a refused door is noticed late. That is still better than losing the batch. In the House the gift is skipped and the keepsake may be logged as `unconfirmed`; the Mirror, the contractor and the exit do not need the HUD (from reading the code).
