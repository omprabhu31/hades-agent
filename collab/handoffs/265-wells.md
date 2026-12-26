# 265: buy at the Wells of Charon
Status: OPEN
Owner: Codex
## Goal
The Obols he carries past the Wells become health, Death Defiances and damage, without a Well ever costing him a session or a reward.
## Context
- Attempts end with money unspent: live116's four ended with 464, 109, 543 and 268 Obols (`runtime/analysis/263/money.py LIVE`). Charon's own shops (rooms with a `Shop` door) are bought from already; look at how `agent/macro/driver.py` chooses, spends and budgets there.
- A Well (`WellShop`, ObstacleData.lua:2329; `UseWellShop`, Interactables.lua:436; `StartUpStore`, StoreScripts.lua) stands in **every** `A_PostBoss01`, `B_PostBoss01` and `C_PostBoss01` (`ForceWellShop`), and in 30 to 40% of rooms from the third on, at least two or three rooms apart (RoomData*.lua, `WellShopSpawnChance`, `WellShopRequirements`). It opens once the room is clear. In live116 he left those rooms after the bosses with 114, 287, 371, 154, 471 and 257 Obols, with one Defiance spent in two of them.
- Three offers, one of them from the healing list (`RoomShop`, StoreData.lua:3): a vase that heals 21 to 39% of full health at 1 Obol a percent, `LastStandDrop` (a spent Death Defiance back, 200), `TemporaryDoorHealTrait` (10% at each of three doors, 45), life on kills, and others; the rest are tonics (`docs/knowledge/meta_progression.md` 2.7; check it against the scripts, among others +30% attack for 6 encounters at 40, +50% damage for 3 at 40).
- Today the runner closes any `Store` screen with Escape (`CLOSE_SCREENS` in `scripts/run_agent.py`): live 2026-11-28 a Well stayed open for 240 s and the watchdog ended the run. The mod exports neither the Well nor its offers.
- He fights with the sword's attack and dash-strike, casts, and uses the special where the run's flag says so; he has no way to use a Call as of now (check).
## What to build
1. `mod/AgentBridge.lua`, read-only: the Well as a drawn object of the room (place, whether its light shows it open, its prompt), and the open Store's rows as drawn: name, cost, whether it is greyed, the button's place, sold out. Only what a player sees; nothing before the screen is open.
2. A macro in its own file (e.g. `agent/macro/well.py`): walk there when the room is cleared and its rewards are taken, before the door; open, buy by the list, close, confirm by the screen being gone. Bounded in time and tries, one visit a room; every failure ends in going on to the door. It must keep the guards that other macros use (STOP, frozen stream, `_guard_observations`).
3. What to buy, in this order unless the scripts give you a better reason, each only if affordable: the Defiance if one is spent; healing if it is not wasted (he heals at the fountains after bosses first, so mostly in other rooms); door healing; attack and damage tonics when fights are ahead that use them; nothing that hurts or that he cannot use. Say what should be kept for Charon's shop before each boss and why, from the recorded money (all of live113 to live116) and from what those shops sold him.
4. The runner calls it. The walk to a Well far from the way must be worth it: give the rule and its cost in seconds.
## Scope
`mod/AgentBridge.lua`, new `agent/macro/well.py`, the hook in `scripts/run_agent.py`, small helpers in `agent/macro/driver.py` if needed, tests, this handoff. Not `agent/policy/`, `agent/macro/house*.py`, `agent/macro/mirror.py`, STATUS, LOG, README, AGENTS or other handoffs.
## Acceptance criteria
- Tests: the mod's rows (open, greyed, sold out, closed Well, nothing exported early); the choice for every case above; the macro when the press misses, the screen does not open, does not close, a purchase does not register, the stream freezes, another screen opens; the runner still leaves the room in each case.
- A table over live113 to live116: Wells after bosses he passed, money there and at the next Charon shop, and what your rule would have left him.
- Live check and a limit for reverting, written here.
- Your branch's changed test files pass, pyflakes clean on `scripts agent`.
## Report
