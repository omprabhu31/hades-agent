# 393: Company in the House: a gift and a talk on each visit
Status: IN PROGRESS
Owner: Codex
## Goal
On each visit to the Great Hall between attempts he gives one Nectar to a character who takes it, and hears out one who has something to say. This is Stage B of `docs/plan.md` (conversations and gifts), and earns keepsakes that may help later.
## Context
- He holds 186 Nectar, and nothing else uses it: the sword's aspect is at its last rank. `gift_nectar` (`agent/macro/house.py`) knows only Achilles, Skelly and Cerberus, and says `no_eligible_target` on every visit now.
- `obs.house.characters` (mod, `Sections.houseGifts`) has for each character in the House: place, `usePrompt`, `talkPrompt`, `giftPrompt` as drawn. Seen in live144's first Hall: Hades, Cerberus, Nyx (with a gift prompt), Hypnos, Dusa, Megaera, Thanatos, Persephone; Skelly in the courtyard. Check which of these rows a player could see: a character outside the picture must not be used, except at a place where he has seen them on this visit or where they always stand.
- `agent/macro/house_route.py`: `walk_hall`, `hall_way` and the Hall's waypoints (388). In live144 the talk with Nyx failed as `target_unreachable`, twice, at the first visit; in live143 the contractor step ended once in `prompt_unavailable`. Find out why from the logs, and fix the cause if it is in the walk.
- `scripts/run_agent.py`: the House part and `HouseVisits`; `HOUSE_WALK_S`; the errands of 388 and the ending's rules of 389 must keep working.
- The game's scripts (read only): `GiftData.lua`, `GiftScripts.lua`, `NPCData.lua`, `DeathLoopData.lua`. Which characters take Nectar, how many before Ambrosia is asked for, what blocks a gift, what a gift's scene does, and whether any talk ends in a choice.
## Wanted
1. At most one gift and one talk a visit to the Hall, with a hard time limit for both together (60 s as a start), and nothing that can end or stall the session: any failure means going on with the usual way to the courtyard. Not on a visit with an errand or the ending.
2. The order of gifts: characters whose keepsake he doesn't own yet first (say why in the report), then the others. Never Ambrosia. Keep 20 Nectar. Remember in the session who refused, by what was drawn.
3. The keepsake he wears doesn't change.
4. One row for each in `house.jsonl`.
## Rules
Visible information only: no story records, flags or relationship counts as input; the gift line of the drawn prompt, the bubble over a head and the Nectar count on the screen are fine. The mod stays read-only; change it only if something drawn is missing, and list any new global in SaveIgnores.
## Scope
`agent/macro/house.py`, `agent/macro/house_route.py`, `scripts/run_agent.py`, a new module if it helps, tests, this handoff; the mod only as above.
## Acceptance
Tests for each path: gift taken, gift refused, no prompt, character gone, time limit, a dialogue that does not close, a choice in a dialogue, errand and ending visits. The existing House, courtyard and styx-route tests pass.
## Report
