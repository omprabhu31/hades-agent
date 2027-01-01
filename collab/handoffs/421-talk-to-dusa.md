# 421: talk to Dusa
Status: IN REVIEW
Owner: Claude (lead)

## Why
Part of the long-term goal (`docs/plan.md`, Stage B: characters and their keepsakes). Dusa was left out of the talk and gift errands because nobody had walked to where she stands. In live158 he did, by 417's points: at (3781, 5289) her prompt was drawn, with a line to talk and none for a gift (she takes Nectar only once they have met: `DusaFirstMeeting`, `GiftableOffSource`).

## What
- `agent/macro/house_company.py`: Dusa is no longer left out. One more lookout, the tables (4120, 5120), from where she is in the picture. `_walk` uses the lounge's points, each within 30 units, whenever he or the goal is in the lounge (new `lounge_way` in `agent/macro/fishing.py`), since the Hall's net ends at its door. 14 s for such a walk in place of 9, 75 s for the whole stop in place of 60.
- `scripts/run_agent.py`: the one talk of a visit goes to her first while her keepsake (`LifeOnUrnTrait`) is not owned, after Nyx (the Mirror's second sides) and Achilles (the Codex). The gift follows by the rule already there: an unowned keepsake first, on a visit when the line is drawn.
- The way back is the runner's `leave_lounge` (417, 420).

Her row is used only while she is in the picture, as for everybody (`_rows`).

## Checks
`tests/test_house_company.py`, `test_fishing.py`, `test_house_route.py`: 89 passed; pyflakes clean; nine planted faults (`runtime/analysis/421/mutate.py`), all caught. The line in `run_agent.py` has no test of its own.

## Live check
`talk` rows of `house.jsonl`: target `NPC_Dusa_01`, `talked`; then a `gift` to her on a later visit, and `lounge` `left` each time. Look at any visit in which the stop takes more than 60 s or ends `time_limit`. Revert if he stays in the lounge or a batch stalls there.
