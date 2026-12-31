# 393: Company in the House: a gift and a talk on each visit
Status: DONE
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

### Causes and recorded evidence

- The old gift selector stopped when its three known keepsakes were owned. The live144 first Hall still offered Nyx a one-Nectar gift. At 04:15:13.081 UTC, her row at (5478.5, 4706.1) was in the picture and showed both the active gift and talk prompts.
- Both old Nyx attempts took her coordinates from the unfiltered character list and walked directly from the north end of the Hall. They reported `target_unreachable` at 04:14:46.946 and 04:14:56.966 UTC. The first sampled positions stalled around (4140, 2910), and the second around (4202, 2800). The route via the Achilles landing, west passage and centre avoids those direct approaches. The recorded exit walk later came into prompt range.
- In live143, the Contractor's attempt from (2965.2, 3368.2) was still at (3844.7, 3305.0) just before `prompt_unavailable` at 03:13:38.492 UTC. The archived live143 code used the straight approach. The live144 archive already contains the 388 waypoint fix. That visit reached the Contractor menu and returned `no_affordable_order` at 04:15:08.463 UTC. Kept that Contractor handler and reused its Hall routing for the social stop.
- The first 30 MB of live144 yielded 1,042 Hall frames. The inset and camera evidence admitted Nyx in 134 frames, Hypnos in 66, Persephone in 46 and Cerberus in 6. Hades, Dusa, Megaera and Thanatos had rows but were outside the inset on those frames. The new stop starts from characters inside the inset and remembers their last visible places only for this visit. It needs a fresh, active drawn prompt before either press.

### Implementation and game-script facts

- One optional stop per ordinary Hall visit, after the Contractor and Broker checks. The gift and talk share an absolute deadline of at most 60 seconds with a controller input gate. Each gets its own `house.jsonl` row. The runner bypasses the stop while the ending or a known bedroom errand is active. Nyx and Achilles retain talk priority when relevant to the visible Mirror and rack surveys. The social stop never uses the rack. The separate courtyard gift also observes the 20-Nectar reserve.
- The keepsake names come from `GiftData.lua:119-145,173-286,326-338`. Achilles, Orpheus, Persephone, Nyx, Hypnos, Megaera, Thanatos, Dusa and Cerberus take up to six Nectar before Ambrosia. Skelly has the same six-Nectar sequence in the courtyard. Hades has five Nectar levels, a lock after the first, and gives his keepsake at the second. Prioritising missing keepsakes among sighted candidates gives new equipment options before gifts for later affinity levels. A fresh Nectar line and drawn balance authorize a spend. A missing line at an active prompt is remembered for the session until the game draws a new offer, and a completed introduction can reopen the search.
- `GiftScripts.lua:28-110,133-168` gates gifts on input readiness, current scene and eligibility. A prior interaction is normally required. A flashback, partner or queued story event, procession, previous gift in the current run or relationship limit can also block a gift. The macro reads the drawn line without reconstructing those conditions. Acceptance spends the resource before the scene, then plays text and may show a keepsake presentation. The macro verifies the exact HUD deduction and gives the scene time to settle.
- Ordinary text and choices share the Dialog overlay. `Narrative.lua:612-715` registers the rendered buttons and waits for a selection. The bridge supplies those live buttons in the Hall. The lowest option declines Dusa's refund or the invitations in the Megaera and Thanatos scenes, and is one of Orpheus's three song requests (`NPCData.lua:25371-25405,30527-30565`, `DeathLoopData.lua:3283-3735,3807 onward`). The macro validates the drawn button again before clicking. The mod adds no global table.

### Verification and open points

- Through the shared lock, ran `-m pytest -q -p no:cacheprovider tests/test_house_company.py tests/test_house.py tests/test_house_route.py tests/test_house_mirror_stalls.py tests/test_courtyard_loop.py tests/test_styx_route.py tests/test_hades_bedroom.py tests/test_contractor.py tests/test_broker.py tests/test_bridge_mod.py`. **515 passed.** Coverage includes acceptance, refusal, missing and Ambrosia prompts, the reserve, off-screen and departed characters, deadline expiry, a dialogue that stays open, a drawn choice, the bedroom errand and the ending.
- Ran Pyflakes on all changed Python files through the lock. Production files and the new tests were clean. Comparison against `0cf96992` found five pre-existing diagnostics in two existing test files and zero new diagnostics. `git diff --check` passed.
- The existing game was left running. The live143 and live144 marks above are historical evidence. The new gift, choice, timing and walk paths still need a live check, particularly when the game is slow to restore input after the keepsake presentation. The optional stop yields at its deadline. Any native dialogue still open goes back to the runner's ordinary overlay recovery and watchdog, since the game does not expose a general dialogue dismiss control.
- The bedroom lock is discovered only when the exit fails. The first Hall visit can still take the social stop before that discovery. The runner bypasses it once the errand is known and on the return through the Hall.

### Reviews
Both of `b091a68a`, both "merge after fixes"; the fixes are the lead's: tested, not re-reviewed.
1. **Codex** (control flow): a loading frame at the start raised `KeyError`; a choice without reported buttons ended the session through the watchdog; the offer could change between the last look and the press. Fixed (a click that cannot be sent for 10 s hands the dialogue to the usual clicks; offer and talk prompt are read again at the press). Left: on the first visit with a shut bedroom door the stop still comes before the errand.
2. **Claude** (the game's scripts, visibility): from the lookouts Achilles, Hades and Cerberus could never be in the picture, so the talk with Achilles that 315 needs was lost. Fixed: lookouts at the landing and west of the desk, checked against recorded frames, and the character whose talk matters is looked for first. A missing gift line lasts for a run only, so it now rules somebody out after three visits in a row, not after one. Somebody whose prompt never shows at his place is dropped for the visit (`ThanatosExit` and `NyxExit` fade a character without removing the row). No gift before the rack has been read. **Thanatos and Dusa are left out** until the ways to them have been walked.
3. Correction to the report: the choices with Megaera and Thanatos come in Zagreus' bedroom (`DeathLoopData.lua:2964-4563`), not in the Hall, and need Ambrosia gifts first. There the runner's old rule applies.
