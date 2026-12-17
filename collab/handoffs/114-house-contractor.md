# 114: Buy run-relevant House Contractor work
Status: DONE (merged; live check pending)
Owner: Codex
## Goal
The agent spends its idle gems on House Contractor items that make an escape attempt easier, as a normal player would, between runs and without supervision.
## Context
- The training save has about 290 escape attempts and, read by the lead off a screenshot's resource column, about 1,055 gems and 219 keys (icons inferred, not confirmed). Nothing has ever been bought from the Contractor.
- Costs, requirements and value: `docs/knowledge/meta_progression.md` section 2.5. Wanted, subject to your own check of the installed scripts: fountain chambers (Tartarus, Asphodel, Elysium), the regional keepsake rack, the Fated List only because it gates the fountain upgrades, both fountain upgrades. Nothing that raises difficulty, no decorations.
- Model to follow: the Mirror (`Sections.mirror` in `mod/AgentBridge.lua`, `agent/macro/mirror.py`, `agent/macro/house_route.py`, `agent/macro/house.py`, the House part of `scripts/run_agent.py`). Read what those do about stalls, STOP, unexpected screens, retries and confirming each purchase from the refreshed menu.
- Check that run_agent already copes with what the purchases add: fountain rooms as door choices and their use (`BlockExitUntilUsed`), the post-boss keepsake rack. Say what it does today for each and fix only what would stall a run.
## Scope
`mod/AgentBridge.lua`, `agent/macro/`, `agent/bridge/` if needed, the House part of `scripts/run_agent.py`, tests, this handoff. Not `agent/macro/mirror.py` (changed in 113) nor `agent/policy/`. Task 115 edits gifts and keepsakes in `agent/macro/house.py` and `house_route.py` in parallel: keep your changes there small.
## Acceptance criteria
- Any new hidden-value risk is listed field by field with the script line that draws it.
- A failed or unreachable Contractor never blocks starting a run; it is tried at most once per House visit.
- Unit tests for choice, confirmation, unaffordable, locked, frozen stream, STOP and an unexpected screen; mod tests pass; pyflakes clean.
- State what must be checked in the first live visit, and how the lead can tell from the log that it worked.

## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report
Fill in a Report section in this handoff (changes, verification with commands and results, open issues) and return its summary plus branch and head commit as your final message.

### Changes

- The Great Hall route reserves one Contractor attempt per House visit before sending input. The macro walks to the desk and presses Interact only with its sole visible prompt. A missing desk, failed approach, refused purchase or stalled menu ends the attempt. STOP and stream interruptions propagate to the runner without sending cleanup input. If the menu resurfaces after an interrupted attempt, the runner closes it and resumes the House route.
- The macro scans Work Orders a page at a time and buys only the seven approved jobs with a visible affordable Gems price. The installed definitions match the costs and gates in section 2.5 of `docs/knowledge/meta_progression.md` for those jobs (`ConditionalItemData.lua:177-192,271-293,296-306,323-336,434-445,573-596`). A click or disappearing row alone proves nothing. The vanilla purchase closes the menu, plays its reveal and reopens it (`GhostAdminScreen.lua:536-574`). The macro waits for the fresh menu and pages down to the same title marked Purchased before recording the transaction or making another purchase.
- Reprieve chambers carry ordinary room rewards and run the non-combat HealthRestore encounter (`RoomDataTartarus.lua:1506-1526`, `RoomDataAsphodel.lua:990-1006`, `RoomDataElysium.lua:1160-1174`, `EncounterData.lua:4897-4905`). Their entrance doors go through the normal lit-door chooser using the drawn reward. The existing out-of-combat runner collects the reward and approaches the ready fountain before attempting the exit, including at full HP. The vanilla use handler clears the exit blocker (`ObstacleData.lua:679-735`, `Interactables.lua:861-875`). The regional rack is optional (`RoomDataTartarus.lua:644-652`, `RoomDataAsphodel.lua:549-557`, `RoomDataElysium.lua:774-782`). The runner still routes past it and now dismisses an accidentally opened AwardMenu with its native Cancel binding (`AwardMenuScripts.lua:155-158`).

### Observation audit

| Field | Visible source and guard |
| --- | --- |
| `house.contractor.id/x/y` | Live desk sprite in the loaded Great Hall, registered by `AssignObstacles` (`DeathLoop.lua:177-179`, `RoomManager.lua:5499-5511`, `RunManager.lua:2439-2454`). The desk and its interaction are declared at `DeathLoopData.lua:2524-2533`. The ID identifies the visible object across frames. |
| `house.contractor.promptTarget` | The desk must own the sole live use prompt. `UIScripts.lua:2203-2241` creates and draws the prompt; lines 2248-2253 remove its anchor. |
| `contractor.workOrders`, `workOrdersTab.id/x/y` | The selected tab corresponds to the highlighted label (`GhostAdminScreen.lua:14-22,359-369,655`). The tab button is exported only when the player is on another category. |
| `contractor.close.id/x/y` | Live close button drawn at `GhostAdminScreen.lua:393-396`. Its component ID distinguishes the refreshed screen after the purchase animation. |
| `contractor.up/down.id/x/y` | Live page arrows drawn only while enabled by the native renderer (`GhostAdminScreen.lua:410-419,770-783`). |
| `contractor.rows[].id/x/y/name` | A live tracked button and its live title component, within the rendered page only (`GhostAdminScreen.lua:77-84,100-125,198-203,237-252,729-768`). |
| `contractor.rows[].cost/currency/affordable` | The number, resource icon and affordability colour drawn on a live offer (`GhostAdminScreen.lua:102-139`). Affordability uses the same read-only `HasResource` predicate as the displayed colour. No Gems balance is exported. |
| `contractor.rows[].purchased` | Permanent Work Orders use a disabled row with the Purchased label (`GhostAdminScreen.lua:193-234,254-267`). Confirmation reads the refreshed row, with no inventory query. |

Locked jobs and off-page rows contribute no observation. The Lua hook tracks the native screen after its visibility update and leaves all gameplay and UI actions to the existing game functions. The buyer reads `policy_obs()` throughout.

### Verification and first live visit

- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_contractor.py tests/test_bridge_mod.py tests/test_macro_walk_detours.py` returned 315 passed. This covers menu choice, unaffordable and absent locked jobs, post-purchase paging, an unconfirmed click, STOP, a frozen stream, an unexpected overlay, desk reachability, the Lua view and regional AwardMenu dismissal.
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. The full suite is deferred to the lead between live batches as specified. The live game, saves and mod installation were untouched.
- On the first approved live visit, check the desk approach and sole prompt from the normal House route. Confirm the title and price in the visible Work Orders page, the purchase reveal and refreshed Purchased row, and the return to the bedroom or courtyard. Check the run's `house.jsonl` for a single Contractor result for the visit, with purchase names and observed costs, and compare with the terminal's `contractor` line. A `purchase_unconfirmed` result calls for checking the visible menu and bridge frames before assuming any spend. During the first encountered reprieve and post-boss corridor, verify that the fountain is used and the next door opens. If the regional rack opens, verify that it closes and the route continues. Live desk pathing, mouse targets and purchase presentation timing remain unverified.

### Live check, live081 (lead)
First visit failed with `prompt_unavailable`: the 10 s walk ended short of the desk (hall entry at (1915, 5293), desk at (4971, 4142), hero at (4944, 4449) about a second after the timeout). The walk now gets 25 s. Buying is still unverified live.
