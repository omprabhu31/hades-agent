# 045: Reach the late Tartarus rooms and Meg with more HP
Status: DONE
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
- Shop buying requires a bridge change. **Corrected in round 2:** this holds only for the A_Shop rooms, where the macro skips every ware. In A_PreBoss01 it already bought every ware it reached (see below). The shop wares are world objects, and normal interact buys them. The current bridge exports their positions and loot names, but not consumable identities or prices. Shop door weights, boon and Mirror choices were left alone.
- The new closed-loop door test reproduced the parent failure at 64/125 HP. On the parent rules, one case failed and two passed. With ignored geometry and the recorded live032 fixtures available, the full `python -m pytest -q tests` in the `hades` environment returned 830 passed, 1 skipped (missing agent3 log) and 1 xfailed (known B_Wrapping01 boat connectivity). `python -m pyflakes scripts agent`, replay script lint and `git diff --check` passed. The game was not launched or driven.
- Open for the lead: independent review, the bridge export and the subsequent buyer. No live effect has been measured.

### Review fixes (round 2)

Claude (Opus 5.5) took over from Codex, which ran out of usage. Branch `t3/hp-economy-shop-buying`.

1. **The macro already bought in A_PreBoss01.**
   - (a) **Correction.** The `_Shop` skip in `driver.collectable_pickups` did not match `A_PreBoss01`, so the macro walked to and bought every ware there. I corrected the note (Findings, "Pre-boss purchases", "Door projection"), this Report and the comment above `SHOP_BUYER` in `agent/macro/rules.py`. In the measurement table, the Meg rows' Entry Obols are what was left after the pre-boss purchases; the note now says so.
   - **Measurement.** From `runtime/logs/live032.jsonl`: 12 pre-boss visits, 7 with a shop. All 7 spent Obols: 100, 150, three times 175, 200 and 250. The review counted 8; the log shows 7, and the other 5 visits held a blocking door reward and no wares. Frame 533941 (16/150 HP, 220 → 70 → 45 Obols, Meg at 19/150), 92797 (38/150, 244 → 69, Meg at 41/150) and 797977 (31/150, boon 150, then food 31 → 91 HP) match the review.
   - **What the bridge exports for a ware.** `id`, `x`, `y`, `kind` and `blocking: false`. Loot is named (god boon, `StackUpgrade`, `HermesUpgrade`, `WeaponUpgrade`). A consumable has no name, so food cannot be identified. No price is exported.
   - (b) **Rule.** `rules.ware_room`, `ware_wanted` and `ware_order`, plus `driver.is_ware`, `collectable_pickups` and `collect_pickups`. These apply in the pre-boss rooms and `D_Hub`; A_Shop rooms still skip every ware.
     - An unnamed consumable (which may be food or a Heart) is tried at any HP, and before any boon.
     - At or below 45% HP (`SHOP_HOLD_HP`), or when HP is not shown, boons, Hermes, Poms, hammers and other named wares are skipped.
     - With 0 Obols nothing is walked to.
     - Each ware is pressed at most once per visit (`_ware_presses`, reset in `new_visit`, because the pedestal ids repeat every escape), so an unaffordable ware is never looped on.
     - One purchase per call, so the next ware is decided on a fresh frame. Food that lifts HP above 45% re-enables boons.
     - The 45% line is argued from the visits in the note: the three low visits (11-25% HP) each spent 150 on a boon, and all three died to Meg.
   - (c) **Closed-loop tests.** `tests/test_preboss_shop.py` has a fake A_PreBoss01 that keeps prices and contents hidden, with live032 positions and ids. It covers live032's 16/150 and 31/150 cases, low HP with only boons and a hammer, a healthy hero, an unaffordable ware, food at full HP, 0 Obols, and a blocking reward. Against the parent driver (5a48549, with only the new pure rule functions appended so the test module imports), all 7 closed-loop tests fail and the 10 pure-rule tests pass. On this branch all 17 pass.
   - (d) **Projection.** `tests/offline_preboss_shop_projection.py`; the table is in the note. It is labelled a projection: prices and effects come only from purchases the macro made, and wares it never bought are marked (?) and projected as not bought.
     - The rule changes 3 of the 7 shop visits, all at or below 45% HP. They keep +150, +150 and +250 Obols (the last conditional on one unknown consumable).
     - HP is unchanged in every visit. No food was shown to be on offer in the changed visits, and at frame 797977 the leaving state is the same unless the unknown second consumable was a Heart.
     - So the measured effect is Obols kept at low HP, not HP.
2. **Story.** The Tartarus Story +14 used to apply at 45% HP or less; it now applies at 55% or less (`tartarus_buffer`). So between 45% and 55% a Story door scores 100 instead of 86. It beats a boosted attack or dash boon (88) and ties a hammer when the hero has none (100), where the nearer door wins. The note says this. A new parametrised test in `tests/test_macro_rules.py` covers 67-83 of 150 HP: Story against a Zeus boon for an empty Attack slot. Against the main rules (08722df), the 68, 75 and 82 HP cases fail.
3. **Export proposal (task 051), simplified.** `cost` from `CurrentRun.CurrentRoom.Store.SpawnedStoreItems` (StoreScripts.lua:458) for live, unbought wares with Cost > 0; multipliers are applied before the label is drawn (Interactables.lua:963-979). `kind` is the ware's object name. No `usePrompt`. The mystery bag stays unidentified, and health-priced wares are left out. mod/ is not changed.

**Verification** (in this worktree; ignored runtime/geometry was already present):
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 852 passed, 1 skipped, 1 xfailed.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean, plus the two new test files.
- `git diff --check`: clean.
- The projection command is in the note.
- The game was not launched or driven.

**Open**
- No live effect has been measured.
- Food cannot be identified until task 051's export; then `ware_wanted` should use `kind` and `cost`.
- Whether to apply the same rule in A_Shop rooms (and then re-weight Shop doors) is a lead decision.
- Keeping Obols at low HP has no measured HP benefit on these visits; it helps only if they are spent on food later.

### Review fixes (round 3)

A fresh Claude review of f20e406 requested changes. The fixes below are by Claude (Opus 5.5), on the same branch.

- **Lead decision on the HP hold (findings 1-3).** The hold is dropped: `SHOP_HOLD_HP` is removed, and `ware_wanted` now refuses a ware only when the HUD shows 0 Obols. The reviewer's reasoning:
  - The three pre-boss visits the hold changed (frames 92797, 533941 and 557120) all ended in Meg deaths, so the kept Obols were lost.
  - If Meg is survived, the next shop the macro buys in is B_PreBoss01, so a boon bought before Meg is a small but certain gain.
  - D_Hub sells no food (`StoreData.D_WorldShop`) and is the last shop before Hades, so kept Obols there are pure loss.
  - The unnamed mystery bag (125) was bought while a 150 boon was refused.
  - Kept: consumables first (`ware_order`), one press per ware per visit, and the 0-Obol check. Finding 4 agrees with consumables first: food is at least half of the WorldShop group-2 slot, and a non-food consumable there most often costs 25 Obols.
- **Finding 5 (hidden HUD).** The bridge blanks HP and Obols when the HUD auto-hides. `ware_wanted` now treats hidden Obols as still wanted, so `collectable_pickups` keeps the wares on such a frame and the run loop does not move on to the doors. A ware with 0 Obols hidden can still be pressed once, which is bounded by the single press per ware (superseded in round 4: at most two presses).
  - New test: the HUD hides every other frame, starting with the frame the run loop decides on.
- **Finding 6 (press out of range).** One line in the note: a press made outside the ware's use range is never retried in that visit, because the use prompt is not checked before the press.
- **Tests.** `tests/test_preboss_shop.py` now asserts consumables first, then boons at any HP. Changed or new tests:
  - 16/150 HP: the consumable, then the boon, then the Pom refused once.
  - 31/150 HP: both consumables, then the boon refused once.
  - 38/150 HP: the boon, then the hammer refused once.
  - D_Hub at low HP: the Heart, then the boon.
  - The hidden-HUD test above.
  - The pure-rule test.

  Parent results:
  - On f20e406, 5 of 19 fail: the 16/150 and 38/150 cases, D_Hub, hidden HUD and the pure-rule test.
  - On 5a48549, with the new pure functions appended so the module imports, 9 of 19 fail, including every closed-loop test except the blocking-reward one.
  - On this branch, all 19 pass.
- **Projection** (`tests/offline_preboss_shop_projection.py`, unchanged script, rerun): under the round-3 rule all 7 shop visits project to the same leaving HP and Obols as recorded, conditional on wares never bought. In five of them only the order changes, with the consumable before the boon or Pom. The table and the note are updated. The projected change on these 12 visits is the purchase order only.

**Verification** (in this worktree):
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 854 passed, 1 skipped, 1 xfailed.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.
- The game was not launched or driven.

**Open**
- No live effect has been measured.
- Food cannot be identified until task 051's export.
- Whether to apply the rule in A_Shop rooms (and then re-weight Shop doors) is a lead decision.
- A press outside use range is not retried (finding 6, documented, not changed; superseded in round 4: retried once).

### Review fixes (round 4, lead, 2026-12-03)

Codex review of 089a689: CHANGES REQUESTED.
- P2 fixed: a missed press used up the ware (a dropped first press on food left the hero at 20/150 HP where the parent bought it). The driver now allows `MAX_WARE_PRESSES = 2` per ware per visit, so one missed press is retried; a refused ware costs one repeated refusal. New test `test_a_missed_press_on_food_is_retried` (fails on 089a689); the once-per-visit tests now expect two presses. Telling a miss from a refusal properly needs the use prompt or price from 051.
- P3 kept as a follow-up: the press cap resets per visit, so a refused ware in D_Hub could be pressed again after leaving and returning. The runner stops on arrival at D_Hub today.
- P3 fixed: charon-shop.md now carries the "(?) not bought" condition into the prose (frame 557120: a 25-Obol consumable first leaves 240, enough for the boon but not then the Pom).
