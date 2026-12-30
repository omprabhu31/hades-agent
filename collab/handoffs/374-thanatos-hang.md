# 374: The hang after a contest with Thanatos, and a pause menu that was not read
Status: REVIEWED (Codex and two Claude sessions: merge after fixes, taken); live check open: leaving a room after a contest with Thanatos
Owner: Claude (lead); analysis of part 1 by Codex
## Goal
A session does not end because a room hangs, and a room does not hang after Thanatos' contest.
## Facts
- live137 (seed 142) ended after 10 fights in A_Combat14 (depth 11). The contest was lost 7 to 10. He took the room's reward and then never moved again; the HUD went away 17 s after the fight; the exits stayed locked. A route to Thanatos exists on the map, so this is not 198.
- The 240 s watchdog opened the pause menu, but "Give Up was not visible in the pause menu", and the batch ended.
## Part 1: the hang
- Analysis by Codex (`runtime/analysis/374/report.md`, not in the repo). The room's exits wait until the hero comes near Thanatos. The runner's twelve approaches need only 0.24 s when no way leads to him, and none did from where he stood after the contest. About 5 s after the fight he teleported 824 units to where a way does lead, but the runner had stopped trying. The approaches carry no time in the log, so this order is inferred.
- `scripts/run_agent.py`: in a fought room, when the approaches are spent and a character stands more than 100 units (`TALK_RING_MOVED`) from where he was first approached (so a teleport between two approaches counts too), twelve more are given, once a visit, when he has stood still for 0.5 s (review by a Claude session: he may still be walking). The second round is written to `stalls.jsonl` (`talk_renewed`) with both places. It is given only when he is drawn where he now stands (inside the picture less its margins, `cue_box`; in live137 he was, 917 units from the middle of 1,129), and only for him (review by Codex). Story rooms are unchanged.
- Test: `test_a_character_who_moves_after_the_cap_is_approached_once_more`. Not verified: that he then leaves the room in the live game.
## Part 2: the menu
- Vision reads some capitals of the menus' font for others: "CIVE UP", "OUIT" and once a Cyrillic O in OK, on screenshots of that very menu and its dialog at several sizes. What it read at the moment itself is not logged (inferred).
- `scripts/stall_recovery.py`: labels of the pause menu, its dialog and the title screen are compared by shape (G as C, Q and 0 as O, Cyrillic capitals as Latin ones). The conditions on place, order and number stay; Give Up and OK, the two that are clicked, must be read once only and at their own height (review by Codex). The title of the slot screen is compared by shape too; the cards of the save slots are still read to the letter.
- Tests: 8 of the 9 new cases fail on the old code; `tests/test_stall_recovery.py` and `tests/test_macro_stall_guards.py`: 81 passed with the review's three.
- Open: log what Vision read when the recovery fails. Vision read Give Up correctly on three frames of live137's clip, so the misreading at the moment itself stays inferred.
- Open, older than this change: in Tartarus, Asphodel and Elysium the mod gives a character's place without checking that he is in the picture (`runCharacters`); only the Temple and the surface have that check. After a contest he can teleport more than 2,000 units away. Handoff 377.
