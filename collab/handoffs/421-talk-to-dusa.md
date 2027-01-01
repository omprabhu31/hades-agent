# 421: talk to Dusa
Status: DONE (reviewed by a fresh Codex and a fresh Claude session; live check open)
Owner: Claude (lead)

## Why
Part of the long-term goal (`docs/plan.md`, Stage B: characters and their keepsakes). Dusa was left out of the talk and gift errands because nobody had walked to where she stands. In live158 he did, by 417's points: at (3781, 5289) her prompt was drawn, with a line to talk and none for a gift (she takes Nectar only once they have met: `DusaFirstMeeting`, `GiftableOffSource`).

## What
- `agent/macro/house_company.py`: Dusa is no longer left out. `meet`: on a visit that puts her first he looks for her from the tables (4120, 5120), Nyx's side, the west and the landing, 30 s at most (the game moves her about once they have met), then gives and talks in one go; what she does not take goes to the others by the old rules. `_walk` uses the lounge's points, each within 30 units, whenever he or the goal is in the lounge (new `lounge_way` in `agent/macro/fishing.py`), since the Hall's net ends at its door. 14 s for such a walk in place of 9, 75 s for the whole stop in place of 60.
- `scripts/run_agent.py`: she comes first, on at most two visits a session, while her keepsake (`LifeOnUrnTrait`) is not owned, after Nyx (the Mirror's second sides) and Achilles (the Codex).
- The way back is the runner's `leave_lounge` (417, 420).

Her row is used only while she is in the picture, as for everybody (`_rows`).

## Reviews
On 0e71d9c1, both: merge after fixes.
- Codex: a walk through the lounge went on after a dialogue opened; from the kitchen's side he walked into Dusa for 14 s; she could take every talk of a session. Fixed with 420's own leg function and the limit of two visits.
- Claude: once met she stands elsewhere, and the gift went to Hypnos (simulated); on the first visit he walked to her twice. Fixed by `meet`. A prompt of hers that never appears costs at most two visits a session now.
- Not taken (Claude, there before): a lookout counts as used when the walk to it ends early. Not known: her date scene (third gift) fades for 7.8 s; the dialogue code could end too early there.
The fixes are tested, not reviewed again. In the reviewer's simulation of whole visits (`421/visit_sim.py`, 9 s a scene) she gets gift and talk at each of three places, the stop takes 38 to 47 s; 51 to 62 s on the visit when they first meet.

## Checks
`tests/test_house_company.py`, `test_fishing.py`, `test_house_route.py`: 99 passed; pyflakes clean; 17 planted faults (`runtime/analysis/421/mutate.py`), 16 caught; the other only changes a status word of a line that was there before. The line in `run_agent.py` has no test of its own.

## Live check
`talk` rows of `house.jsonl`: target `NPC_Dusa_01`, `talked`; then a `gift` to her on a later visit, and `lounge` `left` each time. Look at any visit in which the stop takes more than 60 s or ends `time_limit`. Revert if he stays in the lounge or a batch stalls there.
