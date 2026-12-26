# 223: a dead interact key, and a pause menu read without its P
Status: IN PROGRESS (built; to review)
Owner: Claude (lead)
## Goal
No session lost to one stuck room. live111 ended 21 minutes early in `C_Combat11` (depth 28), 37 of 225 HP, after the first Hydra win of the session.
## Context
- He stood beside Aphrodite's boon for all nine attempts (18 s), with "Accept" drawn all the time (clip room_0073, 74 to 92 s). The movement keys worked, the interact key did nothing. **Inferred, not proven:** the game missed a release and took the key for held, so it saw no new press. That happened to "down" in live083, which is why `Controller.resync` exists; it ran only after a pause.
- After nine attempts he waited for the 240 s limit. The recovery then opened the pause menu, but macOS Vision read its title as "AUSED", with no P (reproduced on a screenshot of the same menu), so Give Up was refused and the session ended with the game open.
## The change
- `agent/macro/driver.py`: `_free_keys` (a `resync`: 0.1 s, opposite movement keys cancel) after a pick-up press that had no effect, and before a door is pressed again.
- `scripts/stall_recovery.py`: "AUSED" alone counts as the title if Continue, Settings, Controls, Display and Quit are all read in the middle as well.
## Checks
- Tests: `test_a_press_without_effect_frees_the_keys_for_the_next`, `cut_title` in `test_menu_recovery` with the text Vision really gave, and the same rows without "Display" refused.
## Live check
A press without effect should be followed by one that works. Nothing to count unless it happens again.
