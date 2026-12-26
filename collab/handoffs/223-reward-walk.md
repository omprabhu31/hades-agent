# 223: press a reward as soon as he can reach it, and read a pause menu without its P
Status: DONE (merged after two reviews)
Owner: Claude (lead)
## Goal
No session lost to one stuck room, and no long walk round a reward. live111 ended 21 minutes early in `C_Combat11` (depth 28, 37 of 225 HP).
## Context
- The first walk to a room's reward aimed for 60 units. From some sides the reward's own body keeps him 75 away (closest 75 or 76 in five of the six waits of 27 to 28.6 s in live107, live109, live110 and live111, and 86 in the sixth), so the walk never arrived: he circled it for its whole 25 s and only then pressed, which worked at once from 75 to 86 away. "Accept" is drawn all that time; the use distance is 140.
- In `C_Combat11` the 25 s ran out while he was 236 units away. No press was made. The eight tries from other sides found no way there and were used up at once, a reward was never tried more than nine times, and he stood there until the 240 s limit.
- The recovery then opened the pause menu, but macOS Vision read its title as "AUSED", with no P (reproduced on a screenshot of the same menu), so Give Up was refused and the session ended with the game open.
## The change
- `agent/macro/driver.py`: the first walk to a reward that keeps the exits shut ends within 100 units. When all tries on one are used up, one pass goes to fountains and doors, then the tries start again from where he stands, three times a visit at most. The 240 s limit still holds. No press while a character's or fountain's own prompt is drawn.
- `scripts/stall_recovery.py`: "AUSED" alone counts as the title if Continue, Settings, Controls, Display, Give Up and Quit are read under it in that order, Give Up once only, and no OK or Cancel.
## Checks
- Tests: a reward with a body of 75 units is pressed within 3 s (fails with the old 60); the tries start again from the new place, three times at most, and leave other failed routes alone; no press beside a drawn prompt of something else; the title text Vision gave in live111, and the same without one label, with an OK or Cancel, with two Give Ups, or upside down refused.
## Live check
Waits beside a reward (`runtime/analysis/222/near.py`): none of 20 s or more. Before: 10 in live107, live109, live110 and live111 together.
## Report
- Reviews of the rework (`5981b15f`; Codex and Antigravity: merge after fixes). Taken, by the lead, tested and not reviewed again: a press near a character with its prompt drawn (its dialogue counted as taking the reward and could keep the tries going for ever), a limit on the restarts, only the reward's own failed routes forgotten, Give Up read twice, stronger tests. Not taken: the first walk of a new round still tries straight walks where the map finds no route (up to 25 s, four times at most; each step keeps the lava and trap guards); the limit of 240 s can be passed by one walk.
- The first version blamed a stuck interact key and released all keys after a press without effect. Both reviewers (of `aa07635f`) asked for changes, and the traces show the cause above, so that part is gone. Their finding on the menu (refuse a dialog, ask for the order) is taken in.
- A second wrong idea, that the game refused the reward because an enemy was left, is also ruled out for these rooms: by the code no press is made during that walk, and the first one afterwards worked. In `C_Combat11` none was made within reach.
