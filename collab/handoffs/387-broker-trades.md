# 387: Titan Blood from the Wretched Broker
Status: IN PROGRESS
Owner: Codex (trades), Claude (lead: why the Broker is never seen, live probe)
## Goal
The sword's Zagreus aspect reaches rank 5 (it is at 3) with resources that lie idle: each rank makes his swings and his walk 3% faster for good. The user allows every permanent upgrade a normal player can earn.
## Context
- 211 built a trade of 15 Keys for 1 Titan Blood (`agent/macro/broker.py`), but only for the one limited offer that changes from run to run. **It has never run:** no `broker` row in any `house.jsonl` since live100, and `house.broker` is in none of the 2,640 frames of the Great Hall in live141, though the Contractor's desk is in 2,495 of them. No section error is logged. The Broker's stall is obstacle 423390 (`DeathLoopData.lua:2591`), set up after four completed runs. The lead looks into this; `info.brokerProbe` is his.
- Shown in the Hall in live141: 333 Keys, 182 Nectar, 13,186 Darkness; no Titan Blood at rank 3.
- **Trades that are always on offer** (`StoreData.lua:173-213`, `Priority = true`; `MarketScreen.lua:13-53`): 10 Nectar for 1 Diamond (`SuperGems`), 2 Diamonds for 1 Ambrosia (`SuperGiftPoints`, after Theseus), 1 Ambrosia for 1 Titan Blood (`SuperLockKeys`, after Theseus). So 20 Nectar make one Titan Blood. A purchase can be repeated if the row stays; check in `MarketScreen.lua` what happens to a row after a purchase, for priority and limited offers.
## Scope
May edit: `agent/macro/broker.py`, `agent/macro/house_trade.py`, the Broker's lines in `scripts/run_agent.py`, `Sections.broker` and the House counters in `mod/AgentBridge.lua` (read-only, only what is drawn), `tests/test_broker.py`, `tests/test_bridge_mod.py`, this handoff. Not: policy, `AGENTS.md`, STATUS, LOG, README, other checkouts.
## Wanted
1. In one visit to the Broker, buy as much Titan Blood as the aspect still needs (5 less the rank less the Blood shown): first the Keys offer if it is on the page, then Ambrosia, then Diamonds into Ambrosia, then Nectar into Diamonds.
2. Keep back 60 Nectar (keepsakes, gifts) and the Keys that weapons still need (as now). No other trade, never a sale of Titan Blood, Gems or Darkness.
3. Each purchase is confirmed by the counters shown and the page before the next one. Any doubt ends the visit: menu closed, the run goes on. No repeat of an unconfirmed purchase in the same visit. A limit on the whole visit's time.
4. Counters: read only what the Market's screen or the HUD draws. If Diamonds or Ambrosia are not shown until he has some or until a trade, handle that (absent is unknown, not 0), and say what a player would see.
5. The sword's rank is learned in the courtyard, so at the first visit of a session it is unknown and the Broker is passed by; from the second visit on it is known. Make sure that Blood bought in the Hall is spent in the courtyard in the same visit.
6. `house.jsonl` gets every trade with the counters before and after.
## Acceptance criteria
- Tests: the chain from Nectar; the Keys offer first; only what is needed; the reserve of 60; an unconfirmed purchase; a row that vanishes; an absent counter; a wrong screen; STOP and a frozen stream; rank unknown or 5: no visit. Mod test for the priority rows and the counters.
- `tests/test_broker.py tests/test_bridge_mod.py tests/test_sword_aspect.py tests/test_weapons.py` pass; pyflakes clean.
## Report
