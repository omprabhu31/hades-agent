# 051: Export Charon's ware kinds and drawn prices, then buy with them
Status: IN PROGRESS
Owner: Codex (GPT-6.2 Sol, medium)

## Goal

The macro buys Charon's wares (pre-boss rooms, D_Hub and the A_Shop/X_Shop rooms) knowing what each ware is and what it costs, as a human reading the drawn icon and price label does. It buys food when hurt, skips wares it cannot afford, and never presses a ware the HUD Obols cannot cover.

## Context

- Read `AGENTS.md` (rules 4, 5, 8), `docs/knowledge/charon-shop.md` (measurement, the "Bridge export proposal (task 051)" section) and `collab/handoffs/045-hp-economy.md` (rounds 1-4, especially the follow-ups).
- 045 (merged) buys in the pre-boss room with consumables first, at most `MAX_WARE_PRESSES = 2` presses per ware per visit, and refuses only when the HUD shows 0 Obols. Without prices it cannot tell a refusal from a missed press, cannot tell food from other consumables, and the A_Shop rooms still skip every ware (`SHOP_BUYER` False, Shop door weights unchanged).
- 050 (merged) is the latest change to `mod/AgentBridge.lua`; follow its patterns: hooks observe only, any wrapped game function is called once with unchanged arguments and its returns and errors preserved, state lives under `AgentBridge` (in `SaveIgnores`), sections run under `pcall`.
- Proposal: `kind` as the ware's object name where it matches the drawn icon (e.g. `RoomRewardHealDrop`, `RoomRewardMaxHealthDrop`, `StackUpgrade`, `WeaponUpgrade`); the mystery bag (`BlindBoxLoot`) stays unidentified; `cost` from `CurrentRun.CurrentRoom.Store.SpawnedStoreItems` (`StoreScripts.lua:458`) for live, unbought wares with `Cost > 0`, which is the drawn price after multipliers (`Interactables.lua:963-979`). Verify both claims in the game scripts before relying on them.

## Rule 5 (visible information only)

Export only what the screen shows: the icon kind and the price label as drawn. Check in the scripts when the price label is drawn (always, or only near the ware) and export `cost` only under the same condition. Leave out wares priced in health (`HealthCost`) unless their drawn label is exported the same way, the bag's contents, stock not yet spawned and any hidden roll. When unsure, treat a value as hidden and say so in the report.

## Scope

May edit: `mod/AgentBridge.lua`, `tests/test_bridge_mod.py`, `agent/macro/rules.py`, `agent/macro/driver.py`, `tests/test_preboss_shop.py` and new tests, `docs/knowledge/charon-shop.md`, this handoff's Report section.
Must not touch: `agent/policy/heuristic.py` (041 is in progress there), obs layout v4, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, saves, the game, the installed mod. Do not launch the game.

## Acceptance criteria

- Bridge: ware rows in `obs.pickups` (or the existing ware rows) carry `kind` and `cost` per the rule-5 analysis, with Lua fixture tests (bought ware disappears, health-priced and bag wares handled, price multiplier case, label-visibility condition if any). Rules 4 and 8 argued in the report.
- Macro: uses `kind` and `cost` with the HUD Obols: food first when below max HP, no press on a ware costing more than the HUD Obols, a refusal counted only when affordable; the 045 retry stays for a missed press. Decide with evidence whether to enable buying in A_Shop/X_Shop rooms and the Shop door weight; if enabled, closed-loop tests in the fake shop. Keep the per-visit cap or fix the D_Hub re-entry follow-up.
- Offline projection on `runtime/logs/live032.jsonl` (prices known where the log records them), reported honestly.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` both clean. New behaviour tests fail on the parent.
- No home paths, secrets or personal details in committed files; short cited script excerpts only. British English, no em-dashes. Commit on the branch only, staged by path, trailer `Co-Authored-By` for your tool if it adds one.
- A live check plan (what to verify in the next session) in `docs/knowledge/charon-shop.md`.

## Report

- Added drawn ware kinds and final Obol prices to the existing pickup rows. The macro buys food below full HP, then Hearts, then run upgrades and other wares. It checks the ware and HUD balance again after walking and keeps the two-press cap for affordable attempts. Buying is enabled in regular shops, with closed-loop fake A_Shop, C_Shop, pre-boss and D_Hub coverage. Shop door weights retain their base values pending live purchase evidence. Obs layout v4 is unchanged.
- **Rule 4.** The existing `observe` wrapper calls each game function once with the original arguments. It preserves nil returns and propagates the original error. The new observers read the post-call label data and clean up bridge state. They do not call game drawing or purchase functions or write to game objects. The Lua fixture exercises argument identity, return arity and error identity.
- **Rule 5.** `StoreScripts.lua:418-458` supplies the spawned ids. The creation branch of `StoreScripts.lua:463-493` draws the positive price at spawn without checking use range. `UIScripts.lua:804-806` only recolours that label later. `Interactables.lua:963-979` and `RoomManager.lua:2882-2891` apply price multipliers first. `RoomManager.lua:29` imports the price function before the bridge import appended by the installer. Consumables use the base graphic where store variants share one (`ConsumableData.lua:900-966`). The bridge omits health-priced, unlabelled and purchased wares, exports the bag's price with a generic kind and ignores unspawned stock. `Interactables.lua:732-735` marks bought loot before the menu, and `Interactables.lua:1146-1152` destroys bought consumables. The bridge observes virtual world label creation. Camera clipping and occlusion still need checking in game.
- **Rule 8.** The label ledger is `AgentBridge.WareLabels`, reset on map load. `mod/AgentBridge.lua:19` registers `AgentBridge` in `SaveIgnores`. The observers add no global tables.
- **Projection.** Reused the visit and purchase attribution in `tests/offline_preboss_shop_projection.py` and applied the new rules to the known wares. In live032, 7 of 12 pre-boss visits had stock. The 13 attributable charges cover 13 of 21 slots. Food moves first in 2 visits and the projected leaving HP, max HP and Obols match the recording for all 7, conditional on the 8 unknown slots. The 17 regular shop visits show 51 slots and no prices, so their purchase and HP outcomes remain unknown. See the per-visit table in [the shop note](../../docs/knowledge/charon-shop.md).
- **Verification.** `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` returned 859 passed, 10 skipped and 1 xfailed. The focused bridge and macro tests returned 78 passed. The same test files against archived parent `6376029` returned 13 expected failures and 65 passes. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- **Live check and open issues.** The shop note lists the next checks for icon and price visibility, camera edges, HUD fades, purchase targeting, price multipliers and stock retirement. The standard runner stops on arrival at D_Hub, so live Styx purchasing and the press-cap reset on re-entry remain open. With an older bridge, ambiguous non-blocking shop rows are skipped because there is no displayed price in their observations. The game was not launched, the mod was not installed and saves were not touched.
