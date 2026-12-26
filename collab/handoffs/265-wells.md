# 265: buy at the Wells of Charon
Status: DONE (Antigravity and Grok: merge after fixes, done; live check open)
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

### Implementation

- The bridge exports the locked or unlocked Well graphic after the object is in the calibrated picture or draws its Use prompt. The macro presses only when the Well owns the sole live prompt. The open Store exports live buttons, prices and currencies, affordability colours, sold-out slots and the close button. It reads Life Essence healing from the rendered tooltip amount and a spent Defiance from a drawn empty life pip. No new global or game file changes.
- The runner considers one Well per room visit, after pickups and fountains and just before a lit exit. It allows at most 650 world units of approach and 500 extra units via the selected door, unless the Well already owns the prompt. The approach gets 2.5 seconds of the 11-second input budget. At the existing shop planning pace of 250 units/s, 500 extra units correspond to 2 seconds of direct travel. Actual detour times need a live measurement. The runner preserves a full door-attempt allowance before starting the Well.
- On a fresh Store frame the macro buys a missing Defiance, Life Essence when all of its healing will fit, then door healing or life on kills when at least 10% HP is missing. It then considers attack, Cast and, with the relevant runner flag, special damage, plus the situational first-hit, armour and backstab tonics. It passes on health costs, random purchases, Call charge and other items outside that list. It skips copies of an active tonic.
- Stock correction. `TemporaryBonusDamageTrait` is a 40-Obol, three-encounter +50% damage tonic, but `StoreData.RoomShop.Traits` does not include it. The normal 40-Obol Jerky gives +30% physical weapon damage for six encounters. The 30-Obol Bangle gives +50% on the first hit against full health for six encounters. Cast damage is a separate 20-Obol purchase. The current default heuristic enables Call in the runner, contrary to the brief. Call charge stays outside the initial Well buying list. Sources are the installed `StoreData.lua`, `TraitData.lua`, `ConsumableData.lua` and the runner's `HeuristicConfig`.

### Obols

Keep **200** for Charon during Tartarus, Asphodel and Elysium (150 for a boon plus 50 for a meal). Keep **250** from the Elysium post-boss room onwards (150 plus a 100-Obol Pom in Styx, both bought on live116/2). A 200-Obol refill can use the reserve at zero remaining Defiances when the Store shows an empty pip. A visible, affordable offer is still required. Opening is skipped below the reserve plus 20 at ordinary prices, except for the zero-pip refill. A 200-Obol Hammer and a 300-Obol Styx Pom were observed, so the reserve may leave those purchases out of reach.

The four logs recorded 45 Charon debits. There were eleven at 50 (meals), six at 100 (Poms), ten at 125 (world wares), sixteen at 150 (boons), one at 200 (Hammer) and one at 300 (Styx Pom). The table covers every recorded post-boss visit. A, B and C stand for the respective `*_PostBoss01` rooms. The purse and Defiance count are from the final observation in the post-boss room. The next shop means the next room in the same attempt with Charon stock in the logs, including the Styx hub. `--` marks no later shop with recorded stock.

The ranges apply the new rule to one Well at a time, using the logged final HP and pips and possible standard-price offers. The projected shop arrival uses the recorded intervening income and spending. The upper end allows for an unreachable Well or no approved stock. The logs contain no Well rows, so their offers, prevailing tonic effects and purchase outcomes are uncertain. The streaming extractor and projection are in `runtime/analysis/265/` of the primary checkout.

| Live/attempt | Post-boss | Obols there | Pips left | Projected Obols leaving Well | Next Charon shop | Observed arrival (projected) |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| 113/1 | A | 248 | 3 | 203–248 | B_PreBoss01 | 380 (335–380) |
| 113/1 | B | 95 | 1 | 95–95 | -- | -- |
| 113/2 | A | 380 | 1 | 255–380 | B_Shop01 | 424 (299–424) |
| 113/3 | A | 111 | 3 | 111–111 | B_PreBoss01 | 401 (401–401) |
| 113/3 | B | 251 | 0 | 51–251 | -- | -- |
| 113/4 | A | 41 | 3 | 41–41 | B_PreBoss01 | 194 (194–194) |
| 113/4 | B | 44 | 3 | 44–44 | -- | -- |
| 114/1 | A | 161 | 3 | 161–161 | B_Shop01 | 212 (212–212) |
| 114/1 | B | 181 | 3 | 181–181 | C_PreBoss01 | 565 (565–565) |
| 114/1 | C | 365 | 0 | 165–365 | D_Hub | 365 (165–365) |
| 114/2 | A | 261 | 3 | 200–261 | B_PreBoss01 | 617 (556–617) |
| 114/3 | A | 60 | 3 | 60–60 | B_Shop01 | 204 (204–204) |
| 114/3 | B | 112 | 1 | 112–112 | C_Shop01 | 252 (252–252) |
| 115/1 | A | 261 | 3 | 201–261 | B_Shop01 | 455 (395–455) |
| 115/1 | B | 199 | 3 | 199–199 | C_Shop01 | 264 (264–264) |
| 115/2 | A | 152 | 3 | 152–152 | B_PreBoss01 | 373 (373–373) |
| 115/2 | B | 173 | 2 | 173–173 | C_Shop01 | 242 (242–242) |
| 115/3 | A | 273 | 3 | 203–273 | -- | -- |
| 115/3 | B | 484 | 3 | 314–484 | -- | -- |
| 115/4 | A | 355 | 3 | 230–355 | -- | -- |
| 116/1 | A | 114 | 3 | 114–114 | -- | -- |
| 116/1 | B | 287 | 2 | 202–287 | -- | -- |
| 116/2 | A | 371 | 3 | 246–371 | B_Shop01 | 412 (287–412) |
| 116/2 | B | 154 | 3 | 154–154 | D_Hub | 471 (471–471) |
| 116/2 | C | 471 | 2 | 251–471 | D_Hub | 471 (251–471) |
| 116/3 | A | 257 | 3 | 202–257 | -- | -- |

### Verification and live gate

- `python -m pytest -q tests/test_well.py tests/test_bridge_mod.py` passed 231 tests in the `hades` environment. The runner scenarios leave the room after a miss, a Store that never opens, a failed purchase, a frozen stream, a foreign overlay and a Store that closes only through fallback recovery. The bridge tests exercise locked, greyed, sold-out, off-screen and pre-open states.
- `python -m pyflakes scripts agent` and `git diff --check` passed.
- In the next approved normal-speed session, check one ordinary Well and one after a boss. Compare the Well and Store observations with the room clip. Confirm the reward and fountain precede the Well, the chosen row goes sold out, the exact price leaves the purse, any heal or pip appears, the screen closes and the next door is taken. Compare `wells.jsonl` with the clip and the next Charon arrival purse.
- Revert before the next session if one Well costs a room reward, stops a run, causes an unintended purchase or spends below its reserve outside the zero-pip refill exception. Recheck the walk rule before enabling further trials if three consecutive eligible approaches spend their walk budgets without opening the Store. Live timing, prompt alignment and purchase effects remain unverified.

### Reviews
Antigravity and Grok, both: merge after fixes. The lead fixed these; the fixes were tested, not reviewed again.

- Closing could send Escape twice in a row, and the second could open the pause menu (Antigravity). The macro now sends one Escape, then only clicks the Store's own button, and the runner waits its usual 0.5 s before an Escape of its own.
- The click compared the whole row, so a button that moved by a rounding step lost the purchase; now its place may differ by 12, and a refused click is tried again within the time (Grok).
- A purchase counts once its button is gone, also if the empty slot isn't read yet (Grok).
- A fountain he pressed in vain no longer rules out the Well; the runner tries the fountain first anyway (Grok).
- Left as they are: no allowance for the Loyalty Card's discount, an interrupted visit writes no `wells` record, and `TemporaryBonusDamageTrait` stays in the list although Wells don't sell it.
