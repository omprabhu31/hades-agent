# 045: Reach the late Tartarus rooms and Meg with more HP
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Fewer runs die at depth 10-12, or reach Meg, on very low HP. The run should use the healing a human would: door choice, Charon's shop, Centaur Hearts, and boon or hammer choices that keep the hero alive.

## Context
- **Pattern from the live032 deaths** (collab/LOG.md, 2026-11-29): many deaths at depth 10-12 came after the hero entered the room on very low HP. Examples are live032k, m and n, in A_Combat11, 15, 17, 18 and 08B, with 12-43 damage taken. In the Meg fights (handoff 041) the hero often entered low too. Logs: runtime/logs/live032.jsonl and runs/*/episodes.jsonl.
- **Door scoring:** `agent/macro/rules.py` `door_score` already raises RoomRewardHealDrop and MaxHealthDrop when HP is at or below 0.45. `SHOP_BUYER = False`: the macro cannot buy from Charon, so a shop door is worth only its base score. Live 2026-11-27 a run at 31/150 HP with 135 Obols went into Meg without buying anything.
- **Boon and hammer choice:** `agent/macro/rules.py` and `agent/macro/driver.py` `pick_boon`. Mirror choices: `agent/macro/mirror.py`.
- **Rule 5:** door reward icons, HP, money and the shop's displayed items and prices are visible. Unrevealed rewards and RNG are not.
- **Rule 2:** only what a human can do.

## What to do
1. **Measure first.** From the logs, for each death at depth 8 or deeper and each Meg entry, find:
   - HP on entering the room;
   - the door choices offered over the previous rooms, and the one taken;
   - the money held;
   - whether a heal, Centaur Heart or shop door was on offer and skipped.

   Report which change would have mattered most.
2. **Charon's shop.** Find out what the mod exports when the shop is open: items, prices and positions, from `mod/AgentBridge.lua` and the logs. Then implement buying in the macro, in this priority order:
   - healing (food) when low;
   - a Centaur Heart;
   - a boon or a hammer.

   This means walking to the item and pressing the interact key, the same way as other pickups. If buying needs a mod change, stop and report exactly what. Do not edit mod/.
3. **Door choice:** tune `door_score` from the measurements, for example a shop door when low with money once buying works. Justify every number.
4. **Optional:** boon or Mirror choices that add survivability (Athena, Thick Skin, Death Defiance first), only if the measurements support it.

## Scope
- **May edit:** agent/macro/ (rules.py, driver.py, mirror.py, house.py), scripts/run_agent.py (only the room-flow call into shop buying), tests/, docs/knowledge/ (one note on the shop).
- **Must not touch:**
  - mod/ (report if a change is needed);
  - agent/policy/ and agent/env/navigation.py (a parallel task, 041, is editing heuristic.py);
  - agent/input/;
  - collab/STATUS.md and AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.

## Acceptance criteria
- **Measurement table:** the step-1 table, from the logs, with the commands used.
- **Shop buying:** implemented, with closed-loop tests driving a fake shop observation (walk, press, menu, purchase recorded) that fail on the parent. Alternatively, a precise report of the mod change needed.
- **Door scoring:** changes tested, and the existing door tests pass.
- **Offline replay:** of the live032 door decisions, giving the projected choices against main and the HP difference where it can be computed. Label it as a projection.
- **Checks:** pytest and pyflakes are clean.

## Report

- Measured the three named logs and matched the recorded episodes. There were 38 terminal deaths at depth 8 or deeper, 28 at or below 45% entry HP. Seven of 13 Meg entries were at or below 45%. Eighteen of the 39 distinct event histories skipped a shop, and four skipped a Heart. The [measurement table, commands and shop evidence](../../docs/knowledge/charon-shop.md) include every observed event and its preceding door history.
- Adjusted `agent/macro/rules.py` so Hearts beat boosted attack and dash boons in Tartarus between 45% and 55% HP with a normal health pool and Death Defiance available. Sisyphus retains priority through the same range. The offline replay against main (`08722df`) changes one of 313 live032 choices, at 64/125 HP in depth 4 A_Combat24. A standard Heart would add 25 current and max HP upon collection. The alternate room's damage and eventual HP are unknown.
- Shop buying requires a bridge change. The shop wares are world objects, and normal interact buys them. The current bridge exports their positions and some loot names, but it omits consumable identities, the drawn prices and purchase prompts. The shop note specifies a read-only export tied to the drawn labels and item-specific prompts, and how to confirm purchases from fresh visible observations. Buying and its fake-shop acceptance test are pending that export. Shop door weights, boon and Mirror choices were left alone.
- The new closed-loop door test reproduced the parent failure at 64/125 HP. On the parent rules, one case failed and two passed. With ignored geometry and the recorded live032 fixtures available, the full `python -m pytest -q tests` in the `hades` environment returned 830 passed, 1 skipped (missing agent3 log) and 1 xfailed (known B_Wrapping01 boat connectivity). `python -m pyflakes scripts agent`, replay script lint and `git diff --check` passed. The game was not launched or driven.
- Open for the lead: independent review, the bridge export and the subsequent buyer. No live effect has been measured.
