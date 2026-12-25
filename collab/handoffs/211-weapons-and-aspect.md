# 211: unlock the weapons, buy the Zagreus aspect of the sword
Status: IN PROGRESS
Owner: Codex (implementation); Claude (lead)

## Goal
The agent spends its idle Chthonic Keys and Titan Blood on the sword's first aspect, and still starts every escape with the sword.

## Context
- The House counters after live108 show 253 Keys, 1,280 Gems, 7,838 Darkness, 132 Nectar, 1 Titan Blood, 1 Diamond. Nothing spends Keys now: every Mirror panel is open.
- `SwordBaseUpgradeTrait` (`TraitData.lua:38263`): attack charge and recovery -3% and walking speed +3% a rank, 5 ranks, 1 Titan Blood each (`WeaponUpgradeData.lua`). Same buttons, no new timing to learn.
- Aspects open with the flag `AspectsUnlocked` (`GameStateFlagData.lua:13`): one Titan Blood ever earned and all six weapons unlocked; the flags are set at the start of a run. Costs in Keys (`WeaponData.lua`): bow 1, shield 3, spear 4, fists 8, rail 8, so 24. Fists come after the first four, the rail after the fists.
- Using a locked pedestal pays the Keys **and equips that weapon** (`Interactables.lua:23-60`, `PickupWeaponKit`). The policy can only play the sword.
- Using the pedestal of the weapon in hand does nothing before aspects are open and opens `WeaponUpgradeScreen` after (`Interactables.lua:7-22`). Skelly appears about 1 to 2 s after a pedestal is used and may start a talk.
- More Titan Blood: the Wretched Broker (Hall) sells 1 for 15 Keys, but only when that trade is the one rotating offer of the run (`BrokerData` in `StoreData.lua`; screen in `MarketScreen.lua`). Note that "200 gems for 1 titan blood" in `docs/knowledge/meta_progression.md` is the wrong way round: that trade sells Titan Blood for Gems.
- Work to build on: branch `fix/115-gifts` (`b66520a8`) exports the drawn `WeaponKit01` pedestals as `house.weaponKits` and closes `WeaponUpgradeScreen`. Never merged and never live. `agent/macro/contractor.py`, `mirror.py`, `house.py`, `house_route.py` and the House part of `scripts/run_agent.py` show the pattern: once a visit, every press confirmed on screen, STOP and a frozen stream checked in every wait.

## Scope
`mod/AgentBridge.lua` (new visible fields only), new macro files under `agent/macro/`, `agent/macro/house_route.py`, the House part of `scripts/run_agent.py`, tests, this handoff, the wrong line in `docs/knowledge/meta_progression.md`. Not `agent/policy/`, `agent/env/navigation.py`, `agent/macro/planner.py`, `collab/STATUS.md`, `collab/LOG.md`, `README.md`.

## Wanted, in three steps, each a commit
1. **Weapons.** In the courtyard, when Keys allow, unlock the next weapon in the game's order, at most as many a visit as is safe, then pick the sword up again. The run may start only when the sword is seen in hand. If that can't be confirmed, keep trying in a bounded way and then say so plainly in the log; decide with reasons what the runner does then, given that starting with another weapon wastes the escape and stopping wastes a live session.
2. **Aspect.** When the aspect screen can open, buy ranks of the Zagreus aspect with the Titan Blood shown, one at a time and each confirmed, never another aspect and never a change of the equipped one.
3. **Broker.** Once a Hall visit, buy Titan Blood for Keys if that trade is on the page, while the aspect is below rank 5. No other trade. Keep the Keys the weapons still need.
If one step proves unsafe without a live look, leave it out and say what has to be seen.

## Acceptance criteria
- New fields hold only what is drawn (counters shown, prompts, prices, the screen's rows). Any new global is in `SaveIgnores`. The mod stays read-only.
- Tests for: order and prices, not enough Keys, a refused purchase, the sword picked up again after each unlock, the sword not confirmed, an unexpected screen, a talk by Skelly, STOP and a frozen stream, the wrong aspect never chosen, only the one trade bought.
- The House route is unchanged when nothing can be bought.
- pyflakes clean; the test files touched pass; a list of what the first live visit must show in `house.jsonl`.

## Report
