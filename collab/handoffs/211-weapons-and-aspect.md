# 211: unlock the weapons, buy the Zagreus aspect of the sword
Status: DONE (merged; not yet live)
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

### Changes

- The courtyard buys at most one weapon per visit, in bow, shield, spear, fists and rail order. Each press requires the sole drawn pedestal prompt, the expected price and a visible Key balance. An unlock is confirmed by the exact Key decrement, the unlocked pedestal and that weapon in hand. The macro then restores the sword. If the automatic restore fails, the runner keeps trying for 90 s, round obstacles as well, and stops in the courtyard if a fresh frame still cannot confirm the sword. A non-sword escape would consume a run with a weapon the policy does not play.
- The courtyard opens the sword aspect menu from its drawn Titan Blood icon. Only the Zagreus upgrade arrow can be clicked. The macro confirms each rank with the displayed rank, Blood balance and unchanged equipped icon. A hover preview contributes only its displayed owned rank. Buying the first rank also equips the Zagreus aspect (WeaponUpgradeScripts.lua:514-526), so it is left alone while another aspect is equipped.
- The Broker checks the rendered limited offer once per Hall visit once the sword rank has been surveyed. It buys only one Titan Blood for 15 Keys, preserving the full price of any still-locked or unobserved weapon pedestal. It also skips the trade when shown Blood already covers the remaining ranks. Confirmation requires the offer to leave the page, 15 fewer Keys and one more Blood. The reverse trade is documented as spending Blood to receive Gems.
- All new HUD counts are gated on the live resource anchors. The bridge observes rendered prices, menu controls and graphics, and leaves hidden eligibility flags, unopened Market inventory and hidden aspect levels out of observations. Observer state lives in the existing SaveIgnores-listed AgentBridge table or in local Lua state.

### Offline verification

- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests/test_weapons.py tests/test_sword_aspect.py tests/test_broker.py tests/test_bridge_mod.py` passed all 227 tests. An earlier run exposed a test fixture that constructed the frozen-stream exception without its age. The corrected fixture now exercises the real exception.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --check` passed.
- Game script inspection confirmed the sequence in the brief. RunManager.lua:256 and GameStateFlagData.lua:3-20 set the fists, rail and aspect flags at escape start, so the corresponding pedestal or icon can first appear on the following courtyard visit.

### First eligible live visits

- In `house.jsonl`, find `weapons.status=unlocked` with the expected weapon, cost and exact Key delta. Its nested `restore` should confirm `SwordWeapon` (or a subsequent recovery event should confirm it). Each departure should have `escape_press.weapon=SwordWeapon`. If restoration fails, look for the bounded recovery records and `weapons.status=escape_blocked` with no subsequent escape press.
- On the first courtyard visit with the aspect icon, check `sword_aspect` for the initial survey or a confirmed purchase with a rank increment of one, a Blood decrement of one and the same equipped index. The screen should close and the route should continue.
- When the eligible Hall page shows the limited offer, check `broker.status=purchased`, the offer of one Titan Blood for 15 Keys, the reserve and the two counter changes. A page without that offer should record `offer_absent` and close. A refused or interrupted press should never cause a second purchase attempt that visit.

The live checks remain open. In particular, confirm the sole-use prompt at each pedestal and on the Broker's customer side, the post-unlock timing around Skelly, and the HUD counter refresh after buying the first Blood from a zero balance. When the pre-trade Blood counter is absent, confirmation requires the post-trade counter to show exactly one Blood.

### Reviews and the lead's fixes
Antigravity and a Claude session reviewed `7a2320f2`; both asked for changes. Neither found a way out without the sword or a wrong purchase. Taken, tested, not re-reviewed:
- Getting back to the sword: a blocked straight line is walked round, and the limit is 90 s instead of two tries, since a talk or a blocked walk used up a try without a press.
- The first rank equips the Zagreus aspect (the report had said it doesn't). It isn't bought while another aspect is in use.
- 8 s instead of 5 for the aspect screen, whose first opening has a scene of about 3.6 s.
- `tests/test_courtyard_loop.py` runs the real loop: nothing to buy leaves the route as it was, one unlock a visit, no escape without the sword (also after the clip is cut), and the stop after 90 s.

Also to be seen live: the way from the Broker to the bedroom door (the Hall's waypoints were taken from the other side), and the line from the new pedestals back to the sword. Left: closing the aspect screen has no limit of its own (the 240 s watchdog has), and the mod tests lack some label shapes.
