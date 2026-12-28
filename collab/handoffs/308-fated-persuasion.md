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

Initial implementation and replay at `7874145c`. The findings and revised figures follow below.

- The Mirror now finishes the existing plan through Family Favourite rank 2, then switches Fated Authority to Fated Persuasion. It buys up to four ranks at the drawn prices. It reserves enough time and one action to buy after the swap. If the newly visible side reveals a saved rank whose next cost exceeds the Darkness balance, it restores Authority and records both confirmed switches.
- The boon rule spends one die if the best eligible card is below band 40 or every unlocked card is refused by the ranking, up to four presses per escape. It keeps any unlocked Divine Dash or attack for an empty or unconfirmed attack slot. It uses the nine god menus, including Hermes. Hermes goes through the same button in `UpgradeChoice.lua:487-532`. Hammers are disabled there, and the policy excludes other menus explicitly. `MetaUpgradeData.lua:915-921` sets the same-menu cost to 1, then 2, then 3. The rule keeps those extra dice for different offers. Keys can provide extra dice (`ConsumableData.lua`, `LockKeyDropRunProgress`), so the four-press cap is enforced independently and resets in the House.
- The press checks a fresh frame before using the button's drawn coordinates. It waits up to 2.5 s after the click for the cards to redraw. A price change alone confirms the press at the deadline, allowing time for late cards. A press with no observed effect falls through to the visible offer. One press per menu also covers refused picks and interruptions. The runner keeps the existing pick record fields and adds an optional `reroll` with before and after offers, outcome and `dice_left`. The button label only shows price and affordability, both preserved with the offers. `dice_left` is null because the exact balance is unavailable on this button.
- Replay of live114 through live121 and live123 joined `boons.jsonl` to bridge `boonMenu` observations by session, room, depth, subject and picked card. It used the latest matching observation from 0.25 to 2 seconds before the pick record. All 211 god offers matched and the recomputed band agreed with the pick log in every case. There were 80 offers below band 40. On the recorded paths with four starting dice and no extra dice, the rule would have spent 71 dice across 29 attempts, with 45 unused. Mean spend was 2.45 and mean unused was 1.55. Attempts making 0, 1, 2, 3 and 4 presses numbered 5, 2, 7, 5 and 10 respectively. This replay holds subsequent offers and builds fixed. The local script and output are in `runtime/analysis/308/offers.py` and `offers_preclick.txt`.
- To estimate improvement, the replay rescored offers from other attempts for the same god using the target's visible tray, hero and biome. Of 1,668 pairs for the 71 selected opportunities, 417 (25.0%) had a higher band and 416 (24.9%) reached band 40. Restricting to the same biome gave 211/575 (36.7%) higher and 210/575 (36.5%) reaching band 40. In the same-biome comparison, higher-band counts were Aphrodite 10/76, Ares 36/155, Artemis 6/23, Athena 16/26, Demeter 2/13, Dionysus 29/65, Hermes 64/70, Poseidon 5/28 and Zeus 43/119. The pairs reuse offers and different builds can change card availability. These frequencies support trying weak offers and limiting repeat spend. They are a proxy for improvement, with substantial variation by god, and need live reroll data for validation.
- Verification used the handoff's `lockf`, `nice -n 19` and `hades` interpreter. The first focused run found seven test failures because a test offer used a 56-band cast. The first full run found 25 failures in House and courtyard tests whose test doubles lacked the new reset hook. After those corrections, the six focused test files passed all 605 tests. The final `python -m pytest -q --tb=short -o cache_dir=runtime/analysis/308/pytest-cache tests` run passed 5,702 tests, with 13 skipped and one expected failure. `python -m pyflakes scripts agent` and `git diff --check` were clean.
- The live game and saves were left alone. The attached button's position, the visual timing at actual game speed, the Mirror purchases and the rate of improvement have yet to be confirmed in a live run. An interrupted click counts towards the press budget conservatively, including before mouse-down. A reroll animation that remains without any visible card after the timeout can reach the runner's existing no-eligible-card recovery.

## Reviews

Both reviews covered `7874145c`.

**Antigravity, merge after fixes.**

- *A transient pause or missing menu could stop the attempt, and an empty offer at timeout could do the same.* The runner returns to its main loop in both cases. The redraw wait allows up to 10 s for an empty offer. The timing comment now includes the 0.3 s fade and 0.8 s wait.
- *A saved Persuasion rank could cause a round trip to Authority every visit.* Persuasion stays selected when a saved rank already provides dice. An unaffordable rank-zero side still turns back.
- *An unsent click latched the menu, and an interruption before mouse-down could consume a press.* A known unsent click now frees both the menu latch and press slot. An interrupted click still counts conservatively, including an interruption before mouse-down.
- *A pause after clicking a card could clear the reroll latch.* The runner waits for an observed closure. A pause, absent frame or active boon overlay without cards does not count as closure.
- *An interrupted press produces a JSONL row without a corresponding stdout pick line.* The JSONL row is retained with `choice: null` and the reroll outcome. Future analysis that pairs the streams needs to account for these rows. The historical replay predates this logging.

**Claude, merge after fixes.**

- *The rule could discard a Duo or Legendary, and rerolling Aphrodite's dash for an empty slot usually made the offer worse in the replay.* Unlocked Duo and Legendary cards are kept, with Poseidon's Huge Catch as the exception. Aphrodite's dash is kept while no occupied dash slot is visible. The suggested late-Elysium `BossDamageTrait` exception was left out because it had no replay comparison.
- *An empty redraw could end the run, and the first card click could land before the redraw settled.* The runner defers an empty redraw. After confirmation, it waits 0.4 s and reads the menu again. A fresh-frame check before mouse-down prevents a further redraw during cursor movement from counting as a refused card.
- *An unaffordable next rank could give up already-owned dice.* Persuasion stays selected with any saved rank.
- *Eight injected faults escaped the tests.* Added regression coverage for the House reset, interrupted log records, the ready check, restoring the budget of an unsent press, earlier picks, redraws without a button, locked Mirror rows, and a slot known only from a drawn exchange.
- *Keys can grant dice above the four Mirror ranks.* The cap is six presses per escape. The button's visible affordability and the limit of one press per menu still apply.

### Revised replay

All 211 offers still match over the same 29 attempts. The revised rule leaves 76 eligible offers. Starting with four dice and excluding key gains, it selects 69 presses and leaves 47 dice unused, or 2.38 used and 1.62 unused per attempt. The counts for 0, 1, 2, 3 and 4 presses are 5, 2, 8, 5 and 9 attempts. With six dice available from the start as a sensitivity check, it selects 76 presses with 98 unused, or 2.62 used and 3.38 unused per attempt.

Of 1,637 comparisons against another offer from the same god, 429 (26.2%) scored higher and 423 (25.8%) reached band 40. Among 558 same-god, same-biome comparisons, 205 (36.7%) scored higher and 204 (36.6%) reached band 40. The same-biome improvement counts are Aphrodite 7/70, Ares 36/155, Artemis 5/16, Athena 16/26, Demeter 2/13, Dionysus 29/65, Hermes 64/70, Poseidon 5/28 and Zeus 41/115. These are comparisons with recorded offers under fixed historical builds. The actual rate requires live rerolls. Local replay files are `runtime/analysis/308/offers_reviewed.py` and `offers_reviewed.txt`.

### Review-fix verification

The final locked `python -m pytest -q --tb=short -o cache_dir=runtime/analysis/308/pytest-cache tests` run passed 5,720 tests, with 13 skipped and one expected failure. The locked `python -m pyflakes scripts agent` and `git diff --check` passed. The new tests include a redraw arriving after a price-only confirmation and a temporarily locked offer after the redraw deadline. The game and saves were left alone. The real button click, redraw timing and improvement rate remain unverified in play.
