# 374: The hang after a contest with Thanatos, and a pause menu that was not read
Status: IN PROGRESS (part 2 built, not reviewed; part 1 in analysis)
Owner: Claude (lead); analysis of part 1 by Codex
## Goal
A session does not end because a room hangs, and a room does not hang after Thanatos' contest.
## Facts
- live137 (seed 142) ended after 10 fights in A_Combat14 (depth 11). The contest was lost 7 to 10. He took the room's reward and then never moved again; the HUD went away 17 s after the fight; the exits stayed locked. A route to Thanatos exists on the map, so this is not 198.
- The 240 s watchdog opened the pause menu, but "Give Up was not visible in the pause menu", and the batch ended.
## Part 2: the menu
- Vision reads some capitals of the menus' font for others: "CIVE UP", "OUIT" and once a Cyrillic O in OK, on screenshots of that very menu and its dialog at several sizes. What it read at the moment itself is not logged (inferred).
- `scripts/stall_recovery.py`: labels of the pause menu, its dialog and the title screen are compared by shape (G as C, Q and 0 as O, Cyrillic capitals as Latin ones). The conditions on place, order and number stay; Give Up and OK, the two that are clicked, must be read once only and at their own height (review by Codex). The title of the slot screen is compared by shape too; the cards of the save slots are still read to the letter.
- Tests: 8 of the 9 new cases fail on the old code; `tests/test_stall_recovery.py` and `tests/test_macro_stall_guards.py`: 78 passed.
