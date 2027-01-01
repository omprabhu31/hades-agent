# 427: more than one gift and one talk a visit to the Great Hall
Status: DONE, live check open
Owner: Claude (lead)
## Goal
Long-term scope (docs/plan.md, Stage B: relationships). On one visit he gives Nectar to, and talks with, more characters after the first gift and the first talk (at most six).
## Why
One gift and one talk a visit was the lead's own limit of 393, set while the walk was unproven. Since then (live145 to live160) 28 of 32 first tries gave a Nectar, the other four found no gift line, all 33 talks went through, and no stop failed. He has two or three visits a session and some 117 Nectar, more every session. The game itself allows one gift a character a run.
## Change
- `agent/macro/house_company.py`: `_Visit.another()` goes to somebody he has not been to with both, gives (if the drawn prompt offers Nectar, above the reserve of 20) and talks in one go, as `meet` does for Dusa. `HallCompany.visit` calls it up to `MORE_COMPANY` = 6 times (characters reached, whatever they have for him) within `MORE_SECONDS` = 90 of its own, no new one with under 35 s left, and over 30 s before the session's end. No gifts before the keepsake rack has been read. It ends at a scene that stays open, or when nobody is left. Somebody whose gift line appears only after the talk gets it then. Same characters as before (Thanatos still left out), same lookouts, each used once a visit, and last of all Dusa's place behind the tables.
- `house.jsonl`: one row `also` for each, with target, gift, talk.
- `scripts/run_agent.py`: the stop starts the stall clock anew when it ends, also after an interruption. It has limits of its own, now up to 165 s, and with the contractor and the chef before it could have come to the 240 s of a stall, which gives up and ends the batch.
## Checks
`tests/test_house_company.py` (the old tests look at the first two alone), `tests/test_courtyard_loop.py` (a long stop is no stall; fails without the change). Planted faults: `runtime/analysis/427/mutate.sh`.
## Live check
Rows `also`: at least two `gifted` on a visit, every stop over within 165 s, no `dialogue_open`. Revert if a batch stalls or ends there.
## Reviews
Codex and Claude (fresh sessions, commit d7676d04), both "merge after fixes". Taken in by the lead, tested, not reviewed again: no gifts before the rack is read, the limits in time, people without anything new count, the stall clock in a `finally`, Dusa's place, the gift after a talk, the missing tests. Left as it is: a completed talk clears the count of missing gift lines, so somebody without one is asked again on the next visit (cost: a walk).
