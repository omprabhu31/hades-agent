# 209: spend the idle Darkness and Gems
Status: DONE (merged; live purchase still to be seen)
Owner: Claude

## Goal
Buy the permanent upgrades that help a little and that the agent has long been able to afford.

## Context
- After live108 the Mirror had 7,838 Darkness idle. Everything in `_LATER_RANKS` is bought; the two rows left are Fated Authority (rerolls, no action for them) and Privileged Status (50, then 500).
- Privileged Status raises damage to an enemy with two or more status curses (`MetaUpgradeData.lua`, `VulnerabilityEffectBonusMetaUpgrade`). It works by itself; no plan is needed.
- The Contractor still offers `BreakableValue1` (30 Gems, then 60 and 120: about one urn in 20, more in Styx, pays 5, 10 or 15 Obols) and `ChallengeSwitches1` (10 Gems, Infernal Troves).

## Change
- `agent/macro/mirror.py`: Privileged Status, 2 ranks, last in `_LATER_RANKS`.
- `agent/macro/contractor.py`: `_SPARE_GEMS`, bought only when the page shows none of the `_PRIORITY` jobs unpurchased, so it never delays a fountain.
- The troves stay out: opening one starts a timed fight he has no plan for.

## Acceptance criteria
- `tests/test_contractor.py`, `tests/test_mirror.py` and the suite pass; pyflakes is clean.
- Live: the next session's `house.jsonl` shows the purchases.

## Report
- Codex and Antigravity both said merge at `0db2dedc`. The guard looks at one page only; both checked that every `_PRIORITY` job costs 40 Gems or less, so it sorts onto the first page before the urns can be bought.
- The lead then corrected the urn odds in the comment and here (not re-reviewed). Not tested: buying tiers 1 to 3 in a row through `buy_work_orders`.
- Suite: 3,680 passed, 10 skipped, 1 xfailed; pyflakes clean.
