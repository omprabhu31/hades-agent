# 415: collect finished prophecies from the Fated List
Status: DONE, reviewed by a fresh Codex and a fresh Claude session (both: merge after fixes); live check open
Owner: Codex
## Goal
Between attempts the agent opens the Fated List of Minor Prophecies in his bedroom and collects the reward of every prophecy that is shown as fulfilled, as a player would (Stage B of `docs/plan.md`).
## Context
- The list was bought from the contractor on 17 December (live082, `house.jsonl`); nothing has ever opened it. After some 460 attempts many prophecies should be fulfilled. Rewards in `QuestData.lua`: Gems 25, Ambrosia 15, Diamonds 7, Titan Blood 6, Keys 3, Nectar 1, Darkness 1.
- Game scripts (read only, in the game's `Contents/Resources/Content/Scripts/`): `DeathLoopData.lua` about line 4110 (obstacle 421158 in the bedroom, the Mirror's room: InteractDistance 200, `UseQuestLog`; the icon `StatusIconWantsToTalkImportant` over it while a prophecy is fulfilled and not collected, or the list was never opened); `QuestLogScreen.lua` (fulfilled entries come first, in gold and flashing, `OnPressedFunctionName = "CashOutQuest"`; then open ones in light grey; then collected ones in black; pages by ScrollUp/ScrollDown; close button; a collected entry stays where it is and turns black; the order changes only when the list is opened again); `ScreenData.QuestLog` for the page size and places (find where it is defined).
- Models to follow: `agent/macro/mirror.py` (same room, walk, prompt, menu, close), `agent/macro/contractor.py` (pages, purchase confirmed on a refreshed page), `Sections.contractor` in `mod/AgentBridge.lua` and its tests, and `scripts/run_agent.py` about lines 1060 to 1260 (visit order, `visits`, `_house_log`).
- The mod's rule: `obs` holds only what a person sees on the screen. So: the scroll's place, its prompt, whether the icon over it is drawn; in the open menu only the rows of the page shown, each with id, name, place and how it is drawn (`ready`, `open`, `collected`), the two arrows only when drawn and the close button. Not the reward of a row that is not hovered, no progress, no numbers of hidden rows. Nothing that writes to the game's state; a global table, if one is unavoidable, goes in `SaveIgnores`.
## Behaviour wanted
- Once a House visit, after the Mirror, only if the icon over the scroll is drawn (or the list was never opened); otherwise no walk. If nothing is drawn or the section is missing, the visit goes on as today.
- Click each `ready` row once, wait until it is drawn as collected, go on, turn the page if its last rows are `ready`; then close and make sure the menu is shut. Every wait has a limit, and the whole visit a deadline well inside the runner's 240 s watchdog. An unexpected screen, a lost prompt or an unconfirmed click ends it with a status; the menu is closed if it is open, and the run goes on. It never blocks the way to the run door and does not repeat in the same visit after a failure.
- A row in `house.jsonl`: status, names collected, seconds.
## Scope
May edit: `mod/AgentBridge.lua` (one new section and what it needs), a new `agent/macro/fated_list.py`, `scripts/run_agent.py` (the call only), new tests, this file's Report. Nothing else. `mod/` only in this worktree; the game is running with the installed copy.
## Acceptance
- Tests of the macro with a fake bridge (several rows, two pages, unconfirmed click, unexpected screen, prompt never comes, icon not drawn, close fails) and of the section in the way the mod's other sections are tested (offline Lua tests if the repo has them; if not, say so).
- The related tests and pyflakes clean. Report: what changed, what was run, what cannot be known before the live check (for example how near he can get to the scroll).
## Report

- `mod/AgentBridge.lua` reports the scroll and its use prompt and notice in the bedroom. In the open list it reports the currently drawn titles, row states and controls. A collected title is confirmed from the game's text colour change. The first-look trigger uses the same notice the game draws for an unclaimed reward.
- `agent/macro/fated_list.py` approaches the scroll, checks the prompt before interacting, clicks each ready row once and carries on to the next page only when the last visible row was ready. It reserves time for closing within a 35 s visit budget and checks the active screen to confirm closure. The runner places it after the Mirror, records the attempt before input and writes the status, confirmed names and elapsed seconds to `house.jsonl`. If the list survives an interruption, the runner can retry Cancel without repeating collection.
- `tests/test_fated_list.py` and the new Lua bridge test in `tests/test_bridge_mod.py` cover paging, confirmation, missing prompt and notice, an unexpected screen, the deadline and close recovery. The bridge test also checks that a live but off-page control is withheld, and that saved quest status alone cannot mark a row collected.

Verification through the shared 353 lock wrapper, with stdin closed and a 20 s CPU limit per command:

```text
-m pytest -q -p no:cacheprovider tests/test_fated_list.py tests/test_contractor.py tests/test_mirror.py tests/test_house_mirror_stalls.py tests/test_house_route.py
82 passed
-m pytest -q -p no:cacheprovider tests/test_bridge_mod.py -k 'fated_list or contractor_exports or mirror_menu or portrait_comes'
4 passed, 252 deselected
-m pytest -q -p no:cacheprovider tests/test_interruption_pause.py -k 'house_dialogue or hud_hidden_for_good or talks_to_nyx'
4 passed, 90 deselected
-m pyflakes scripts agent tests/test_fated_list.py
passed
git diff --check
passed
```

The first two focused Lua runs exposed missing or misordered camera setup in the new fixture. The corrected fixture passed. An expanded pyflakes run including all of `tests/test_bridge_mod.py` flagged a pre-existing f-string without placeholders at line 1596, also present in the branch baseline. The full suite is for the lead.

The live check still needs to establish whether the notice is in view after the Mirror, how close the hero can get to the scroll, when the prompt is drawn and whether native click positions and redraw timings work through collection, closing and leaving the bedroom. If the native close controls both remain ineffective, the game still holds the hero in the menu and the runner's watchdog applies. No disagreement with the brief.

### The two reviews and the lead's fixes (tested, not re-reviewed)
- Runner untested (Claude): a test of the order (Mirror, one try, exit), of closing a list left open and of the log row of an interrupted visit. Four planted faults (no close, no record of the try, no call, before the Mirror) each fail it.
- A list open without a recorded try was pressed "use" at instead of closed (both): any lone list is now closed. Not taken: alternating the close button and Cancel in the runner as well, since the visit already tries both and the Mirror's menu is treated the same way.
- With its prompt drawn but the scroll outside the picture, its place was in `obs` (Codex): now only the prompt is.
- An interrupted visit left no row (Codex): it is logged as `interrupted` with the names confirmed until then.
- The Lua fixture set `KeepOpen` before the titles were drawn (Codex): the order is now the game's.
- Left as they are: one unconfirmed click ends the visit, the rest waits for the next one; no count of ready rows left.

By the reviewers' reckoning from old logs the scroll and its notice are in the picture after the Mirror, and a row takes 0.35 to 0.45 s.
## Live check
`fated_list` rows of `house.jsonl` in the first session: the visit starts, the prompt comes, names are collected, the menu closes; the clip of the first visit. The resources in the HUD must go up by what the game says. Look at `scroll_unreachable`, `prompt_unavailable`, `collection_unconfirmed` and any visit over 35 s; switch the call off if it holds up or ends a run.
