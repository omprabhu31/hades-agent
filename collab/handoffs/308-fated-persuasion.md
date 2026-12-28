# 308: spend the idle Darkness on Fated Persuasion and reroll weak boon offers
Status: IN PROGRESS
Owner: Codex (implementation); reviewed by two others

## Goal
In each escape attempt he turns up to four weak boon offers into new ones, as a player with the same Mirror would, so that his build is better by the bosses.

## Context
- live123 ended with 13,315 Darkness and nothing planned to buy. The only Mirror row with ranks left is `RerollMetaUpgrade` (Fated Authority, door rerolls, rank 0). Its other side, `RerollPanelMetaUpgrade` (Fated Persuasion), costs 1,000, 2,000, 3,000 and 4,000 for four ranks: one die a rank and attempt, for boon menus among others (`docs/knowledge/boons.md`, "Reroll"; `docs/knowledge/meta_progression.md`, row 12).
- `agent/macro/mirror.py` buys ranks (`_LATER_RANKS`), swaps a row (`_SWAPS`, `_SWAPPED_RANKS`: so far only Family Favourite, tested live in 263) and buys on the second side. `choose_mirror_swap` returns a row only when everything planned on the first side is bought.
- The mod exports the drawn reroll button as `obs.boonMenu.reroll = {cost, usable}` (`mod/AgentBridge.lua`, about line 1049), without its place on the screen. The policy may use only what is drawn: the cost on the button, whether it is usable, the cards, the tray.
- Picks go through `agent/macro/rules.py` (bands) and `agent/macro/driver.py`; each pick is logged in `boons.jsonl` with its band. In nine sessions (live114 to live121 and live123) about a third of the picks were below band 40.
- `boons.md` proposes: reroll when the best card shown is below 40 and the button is usable. Never reroll away `AthenaRushTrait` or an attack for an empty slot. Hammers cannot be rerolled.
- The game's scripts (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/` (`UpgradeChoice.lua`, `UIScripts.lua`, `MetaUpgradeData.lua`, `MetaUpgrades.lua`).

## What to do
1. Mirror: swap the row and buy the four ranks after everything planned now. Never leave the row swapped with no rank affordable. No other row may change sides or lose ranks.
2. Boon menu: a reroll by a real click on the drawn button, or its drawn control key if that is safer; then wait until the new cards are shown before he picks. Each press must be seen to have worked (cards or cost changed); after one press without effect he picks from what is there. A bound on presses a menu and on time, so that a menu can never hold up a run. Sorts of menu that are not a god's boon (hammer, Pom, Chaos, Hermes, sell, shop, story characters) stay as they are, except Hermes if you find it is offered the same way.
3. When to reroll: write the rule from the recorded offers (`runs/*live1[12]?/boons.jsonl`; the menu options are in the bridge logs, `boonMenu`). Early in an attempt an empty attack slot matters most. Give the numbers the rule rests on: how many presses an attempt it makes, how often a fresh offer of the same god is likely to be better (from the recorded offers of that god, never from hidden odds as policy input), and what is left over unused at the end. Consider the price going up with each press in one menu.
4. Log each reroll (offer before, offer after, dice left as drawn) in `boons.jsonl` in a form the existing readers of that file accept.

## Scope
Work only in `~/projects/hades-308` (branch `feat/308-fated-persuasion`). You may edit `agent/macro/*`, `scripts/run_agent.py`, `mod/AgentBridge.lua` (only to export the drawn button's place), tests, and this file's Report. Not `AGENTS.md`, `collab/STATUS.md`, `collab/LOG.md` or `README.md`.

## Hard rules
- Visible information only: no dice count from the run's tables unless the button draws it, no rarity odds, no look at the next offer. The mod stays read-only; every new global goes into `SaveIgnores`.
- A live game is running from the main checkout. Never touch the game, its saves, the main checkout or anything in `runtime/` except a new folder `runtime/analysis/308/`. Never write a shell command that contains the name of the agent's start script, and no `pkill`.
- While the game runs, every python command goes through `/usr/bin/lockf -k ~/projects/hades-agent/runtime/analysis/one.lock nice -n 19 ...`, one at a time.
- No subagents. Public repository: no home paths with a user name, no personal details, no game files. British English, no em-dashes.

## Acceptance criteria
- Tests for the swap and the four purchases (also with too little Darkness, with the row already swapped, and with ranks partly bought), the rule, a press that works, one that does not, one whose cards come late, and a menu without a button. Each new behaviour has a test that fails without it.
- The suite and `python -m pyflakes scripts agent` are clean.
- Commit on the branch, with the trailer `Co-Authored-By: Codex <noreply@openai.com>`.

## Report
