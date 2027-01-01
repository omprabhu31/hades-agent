# 415: collect finished prophecies from the Fated List
Status: IN PROGRESS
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
