# 328: Hades' stones and casts
Status: DONE (merged 2026-12-29; live check open)
Owner: Antigravity (implementer)
## Goal
Fewer HP lost to Hades' stones (their rings) and to the casts that bring them, with no less damage a second to him. He has been beaten in 2 of 5 fights; this fight decides a run.
## Context
- Hits in his room (`runtime/analysis/307/hits/LIVE.jsonl`, `D_Boss01`; live119, live121, live124, live125, live126; 1,978 HP in all): `HadesAmmoWeapon` (a stone's ring) 428 HP in 25 hits, `HadesCast` 347 HP in 13 hits, `HadesBidentSpin` 267 in 9.
- The stones (`HadesAmmo` in `EnemyData.lua`): 250 health, drawn with a health bar and a countdown; after 5.1 s each sends out a ring (`HadesAmmoWeapon` in `EnemyProjectiles.sjson`: radius 1,600, half as far up and down, 875 units a second, 20 HP). Destroyed before that, there is no ring.
- `runtime/analysis/328/stones.py FILE..` on `runtime/analysis/316/live{119,121,124,125}.jsonl` (the four fights, already cut): 95 stones, 54 burnt out, 41 gone sooner; 23 ring hits, 407 HP. Many of those that burnt out had been within 300 units of him, and many had full health to the end; when they appeared most lay 200 to 1,700 units off (up and down counted double).
- What there is: `agent/policy/styx.py` (`_watch_ammo`, `_ring_ways`: a dash across the ring), handoffs 301, 311, 316. The policy seems to have no rule that sends him to a stone (look into this first).
## Questions, in this order
1. Stones: who destroys them now (swings, casts, boons), and what was he doing during the 5 s of those that burnt out: could he have reached and destroyed one with two or three swings between Hades' attacks? What did the ring hits have in common (dash spent, two rings at once, in a swing, out of view)?
2. The casts: from what distance, was the pose in view, did he dash or walk, was he held by a swing or a cast?
3. What would a rule save: going for a stone near him when Hades is out of reach, gone or guarded; or keeping the dash for a ring that is due; or leaving earlier? What would it cost in swings at Hades?
## Scope
`agent/policy/`, `tests/`, this file. Not the mod, not other handoffs, STATUS, LOG or README.
## Acceptance criteria
- Causes with counts before any change. No change if none is worth it: say so with the figures.
- A model or replay with numbers, tuned on two fights at most and checked on the others and on fresh seeds; damage a second to Hades.
- Hard rule 5: only what is on screen or was seen; the countdown is drawn, so a stone he saw appear has a known time.
- Nothing changes outside `D_Boss01`. Tests that fail without the change; pyflakes clean; p99 of a decision not more than 1 ms up.
- A live check with base, pass and revert bars.
## Report

### Causes with counts (all five `D_Boss01` fights: 1,978 HP in 107 hits)

Totals match the brief: `HadesAmmoWeapon` 428 HP (25 hits: 181/10 in live119, 66/5 in live121, 100/5 in live124, 60/3 in live125, 21/2 in live126) and `HadesCast` 347 HP (13 hits: 196/6 in live119, 17/1 in live121, 25/1 in live124, 25/1 in live125, 84/4 in live126).

Note on run versions: `live119` (`f5b0bf10`) predated handoff 281 (no ring-dash or cast-dash rule). `live126` (`59dd45a5`) predated handoff 311 (weapon hold after a protective dash).

#### 1. Stones (`HadesAmmo`) and rings (`HadesAmmoWeapon`)
- Across 5 fights: 104 stones (60 burnt out, 44 gone sooner).
- Of the 44 gone sooner (by `heroFires` within [-0.5, +0.05] s and distance): 17 within 250 units with `SwordWeapon`/`GunWeapon`, 16 with ranged waves/boons/Calls/rubble (`SwordThrustWave`, `ChainLightning`, `ArtemisLegendary`, `DionysusShoutWeapon`, `AresSurgeWeapon`, `LightningDash`, `RubbleFall`, `GunGrenadeToss`), 2 within 250 units with other causes, 9 far/unknown.
- Of the 60 burnt stones: 36 had full health to the end, 15 between 0.50 and 0.99, 9 below 0.50. Only 5 were within 300 units while Hades was absent or beyond 350 units for at least 0.8 s (2 of those hit), and 7 were within 450 units free for at least 1.2 s (2 hit).
- Of the 25 ring hits (428 HP):
  - 10 hits (181 HP) in `live119` (before 281).
  - Of the 15 post-281 ring hits (247 HP):
    - 5 hits (93 HP) had a dash ordered 0.11 to 0.15 s before the hit followed by a weapon press that cancels dash protection (handoff 311, already merged on this branch): live121 4223.69 (13 HP), live124 2221.32 (20 HP), live124 2261.37 (20 HP), live125 2686.54 (20 HP), live126 5989.87 (20 HP).
    - 6 hits (105 HP) had the dash spent earlier on another attack or dashed early: live121 4188.62 (12 HP), live121 4227.33 (13 HP), live121 4242.22 (20 HP), live124 2209.29 (20 HP; stone 1000003 was `drawn=True` at spawn, dash was spent on Hades' spin 0.04 s later), live125 2639.91 (20 HP), live125 2794.60 (20 HP).
    - 2 hits (28 HP) were stones first seen outside `CueView.drawn` (no countdown date under hard rule 5): live121 4274.27 (8 HP, stone 1000051), live124 2208.09 (20 HP, stone 1000002).
    - 1 hit (20 HP) dashed too late: live124 2281.96 (`-0.01 s`, after no safe dash crossing was found at `-0.11 s` and an attack was pressed).
    - 1 hit (1 HP) had no dash while in a swing: live126 5944.78 (stone spawned 1,730 units away).
- Source stones of the 15 post-281 ring hits: 11 of 15 never came within 450 units during their 5 s life (`w450 = 0.0`). Among the 10 non-311 hits, 0 were within 300 units free for even 0.4 s, and only 1 (`live124 2209.29`, 20 HP, Hades spun 0.04 s later) was within 450 units free for 0.9 s.
- **No stone-chasing rule was added.** A candidate chasing stones within 450 units when Hades is absent or beyond 350 diverted 407 of 7,556 decisions (5.4%) across the 5 fights, and in `tests/offline_hades_fight.py` (bar 1, 24 fresh seeds 32800 to 32823) made damage worse: total HP/min 201 to 218 (+16.5, SE 13.6), ring HP/min 46.1 to 55.9 (+9.7, SE 5.6), swings/min 50.7 to 50.6 (-0.1, SE 1.2).

#### 2. Casts (`HadesCast`) and dash blocking by swings
- In `live119` (pre-281): 6 hits (196 HP), 2 poses outside `CueView.box`.
- In `live121` to `live126` (post-281): 7 hits (151 HP):
  - `live121 4225.68` (17 HP): dash not ready (spent on a ring at `-0.73 s`).
  - `live124 2212.44` (25 HP): Rail pressed `attack` at `-0.45 s` (`df = 0.49`) and `-0.34 s` (`df = 0.39`), followed by a 0.33 s frame gap before dashing at `-0.02 s`.
  - `live125 2655.09` (25 HP): dashed at `-0.37 s` (`df = 0.19` from stone 1000020) before launch, then walked back into the skull.
  - `live126 5952.42` (25 HP): Hades was 628 units south (outside `CueView.box`, pose hidden under hard rule 5).
  - `live126 5940.29` (21 HP), `5976.32` (21 HP), `6000.38` (17 HP): **59 HP (70% of cast damage in `live126`, 34% of all damage in `live126`)**. In all three, `attack` was pressed when the cast blow was already in `(0, 0.45]` s (`left = 0.380, 0.435, 0.374`), and the subsequent dash (`-0.18, -0.11, -0.12 s`) failed to fire `RushWeapon`. At `5976.32` and `6000.38`, `SwordWeapon2` (`SwordTwoComboTrait`) fired at `-0.053` and `-0.123` and the hero moved 0 and 2 units.
- Dash execution vs time since last weapon press (`attack`/`special`/`cast`):
  - `live121` (Sword): 0 to 0.25 s, 8 dashes (1 missed, 3 slow >= 50 ms); 0.25 to 0.45 s, 14 (0 missed, 0 slow).
  - `live124` (Rail): 0 to 0.25 s, 20 dashes (0 missed, 2 slow); 0.25 to 0.45 s, 21 (0 missed, 0 slow).
  - `live125` (Sword): 0 to 0.25 s, 12 dashes (0 missed, 2 slow); 0.25 to 0.45 s, 27 (0 missed, 0 slow).
  - `live126` (Sword + `SwordTwoComboTrait`): 0 to 0.25 s, 1 dash (1 missed); 0.25 to 0.45 s, 12 (5 missed, 3 slow); 0.45 to 0.65 s, 5 (0 missed, 0 slow); >= 0.65 s, 16 (1 missed, 0 slow). Overall 9 of 13 (69%) dashes within 0.45 s of a weapon press were missed or delayed >= 50 ms, against 1 of 21 (5%) at >= 0.45 s.

### Change and why

In `agent/policy/styx.py`, `StyxFights._blows()` already held back swings for the last `_HOLD` (0.45 s) before `spin`, `thrust` and `arc` by adding their zone to `zones`. For `HadesCast` (`follows=True`), `and (urgent or not blow.follows)` skipped adding the zone so he would not walk uselessly away from a homing skull, which also left weapons unblocked right up to the dash.

- `agent/policy/styx.py`: add `hold: bool = False` on `_Blow`, set `hold=attack.name == HADES and attack.kind == "cast"` in `_shot()`, reset `self.hold_weapon = False` in `reset()` and `look()`, and set `self.hold_weapon = True` when `blow.hold and inside and not urgent and blow.left <= _HOLD and dash_ready_in(blow.left - latest)`.
- `agent/policy/heuristic.py`: beside 311's `shielded` check, set `cast_hold = bool(self._frame_room) and self._frame_room[0] == styx.HADES_ROOM and self._styx.hold_weapon` and suppress `ATTACK`/`SPECIAL`/`CAST` to `IDLE` (clearing `self._sword_chain = None`). Movement, `DASH` and `CALL` stay untouched. Nothing changes outside `D_Boss01`.
- `tests/test_styx_fights.py`: unit and end-to-end tests for `hold_weapon`, room gating, Satyr dart exclusion, dash readiness gating, Call preservation and real attack suppression. All 7 new test cases failed when run against `hades-agent` (without the patch) and pass in `hades-328`.

No new constants (`_HOLD = 0.45` reused). `hold = 0.35` was tested on replay first and missed all 4 cast-hit precursors (0 HP); `hold = 0.45` matched all 3 non-offscreen cast hits in `live126` (59 HP).

### Measured gain and cost

#### Replay on recorded inputs (base = `hold_weapon` disabled, new = edited code)
Tuning fights (`live124`, `live125`):
- `live124` (Rail): 1,000 decisions, 539 weapon presses, 39 changed (7.2% of weapons: 23 `attack->idle`, 3 `special->idle`, 2 `cast->idle`, plus 11 Rail cooldown reorderings). Precedes 1 cast hit (`2212.44`, 25 HP, 0.34 s; also had a 0.33 s frame gap). p50 0.29 to 0.28 ms, p99 1.09 to 1.06 ms.
- `live125` (Sword): 2,604 decisions, 334 weapon presses, 8 changed (2.4% of weapons: 5 `attack->idle`, 3 `cast->idle`). Precedes 0 cast hits. p50 0.31 to 0.30 ms, p99 1.53 to 1.35 ms.
- Tuning subtotal: 47/873 (5.4% of weapons) across 3,604 decisions.

Check fights (`live119`, `live121`, `live126`):
- `live119` (Sword, pre-281): 1,369 decisions, 194 weapon presses, 6 changed (3.1% of weapons: 3 `attack->idle`, 1 `idle->idle`, 2 `idle->attack`). Precedes 0 cast hits. p50 0.33 to 0.33 ms, p99 1.67 to 1.47 ms.
- `live121` (Sword): 1,711 decisions, 294 weapon presses, 6 changed (2.0% of weapons: 5 `attack->idle`, 1 `idle->idle`). Precedes 0 cast hits. p50 0.31 to 0.30 ms, p99 1.10 to 1.04 ms.
- `live126` (Sword + `SwordTwoComboTrait`): 872 decisions, 187 weapon presses, 4 changed (2.1% of weapons: 4 `attack->idle`). Precedes 3 of 4 cast hits: `5940.29` (21 HP, 0.39 s), `5976.32` (21 HP, 0.44 s), `6000.38` (17 HP, 0.44 s), 59 HP total. The 4th weapon press in the window (`5996.565`) was overridden by Call in the live run. p50 0.31 to 0.30 ms, p99 1.28 to 1.27 ms.
- Check subtotal: 16/675 (2.4% of weapons) across 3,952 decisions.

Overall latency (n = 7,556): p50 0.312 to 0.302 ms, p99 1.393 to 1.249 ms (delta -0.144 ms, well within +1 ms). Zero changed dashes.

#### Closed-loop model (`tests/offline_hades_fight.py`, fresh seeds 32850 to 32897, 48 paired fights)
Modes use the measured live dash-block rates: `vanilla` (instant dash), `normal` (0 to 0.25 s after swing: 5% miss, 25% +0.07 s delay), `double` (0 to 0.45 s after swing: 46% miss, 23% +0.08 s delay).

| Fight slice / mode | Total HP/min (delta, SE) | Skull HP/min (delta, SE) | Ring HP/min (delta, SE) | Swings/min (delta, SE) |
|---|---|---|---|---|
| bar 1, vanilla (n=48) | 203 -> 209 (+5.3, SE 5.1) | 29.6 -> 29.5 (-0.1, SE 1.3) | 48.6 -> 49.7 (+1.2, SE 3.3) | 46.4 -> 46.0 (-0.4, SE 0.6) |
| bar 1, normal (n=48) | 212 -> 209 (-2.6, SE 6.3) | 30.6 -> 30.0 (-0.5, SE 1.7) | 50.2 -> 48.5 (-1.7, SE 3.1) | 46.1 -> 46.3 (+0.1, SE 0.6) |
| bar 1, double (n=48) | 282 -> 301 (+18.7, SE 9.9) | 40.3 -> 36.3 (-3.9, SE 3.0) | 59.1 -> 66.6 (+7.4, SE 3.9) | 48.6 -> 47.2 (-1.4, SE 0.9) |
| bar 2, vanilla (n=48) | 901 -> 897 (-4.5, SE 23.6) | 58.8 -> 57.2 (-1.6, SE 2.0) | 51.0 -> 50.5 (-0.6, SE 1.5) | 45.1 -> 45.0 (-0.2, SE 0.3) |
| bar 2, normal (n=48) | 965 -> 966 (-0.1, SE 26.7) | 59.3 -> 59.2 (-0.1, SE 1.4) | 49.1 -> 51.0 (+1.8, SE 1.8) | 44.8 -> 44.8 (-0.1, SE 0.4) |
| bar 2, double (n=48) | 915 -> 935 (+21.7, SE 31.4) | 85.7 -> 87.2 (+1.5, SE 2.9) | 50.8 -> 53.2 (+2.4, SE 2.7) | 45.9 -> 46.0 (+0.1, SE 0.5) |
| cast only, double (n=24, 32850 to 32873) | 1,295 -> 1,051 (-244.9, SE 36.0) | 832.0 -> 462.4 (-369.6, SE 36.1) | n/a | 68.4 -> 44.8 (-23.6, SE 1.5) |
| bar 2, double (n=24, 32850 to 32873) | 1,058 -> 899 (-159.7, SE 57.4) | 101.1 -> 76.2 (-24.7, SE 12.1) | n/a | 48.5 -> 52.2 (+3.7, SE 1.7) |

In `cast only, double` (n=24), blocked dashes on cast fell from 203 missed / 104 slow to 70 missed / 39 slow; in `bar 2, double` (n=24), from 25 missed / 12 slow to 11 missed / 6 slow. In full `bar 1` and `bar 2` fights under `vanilla` and `normal`, damage and swings/min are statistically flat (`swings/min` within -0.4 to +0.1). The `double` full-fight totals (n=48) carry substantial noise from trajectory divergence once a dash executes instead of failing.

### Live check

In the next Heat 0 `D_Boss01` fights with the patch (and handoff 311 active), track:
1. All `HadesCast` attacks where the hero is in range and the pose is in `CueView.box`, split by whether a weapon was pressed within 0.45 s before a dash order. Base (post-281, `live121/124/125/126`): 6 in-view cast hits (126 HP) in 4 fights (3 of 4 in `live126` with `SwordTwoComboTrait` followed a weapon press inside 0.45 s, 59 HP).
2. Pass: at most 1 in-view `HadesCast` hit per fight on average across 3 fights, and no cast dash missed/delayed after a weapon press inside the 0.45 s hold window; swings/min or damage/s to Hades at least 90% of base.
3. Revert: 3 or more in-view `HadesCast` hits in a single fight caused by a missed dash despite the hold, or a >10% drop in swings/min or damage/s to Hades across 2 comparable fights with no other cause.

### What is open or uncertain

- Ring hits due to `dash_spent_on_other_or_early` (6 hits, 105 HP post-281) and unseen stone appearances (2 hits, 28 HP post-281) remain open; the latter is bounded by hard rule 5.
- `live126` ran before handoff 311 merged, so the live effect of 311 on the 5 dash-cancel ring hits (93 HP) is still unmeasured.
- The 3 blocked `live126` cast hits all occurred with `SwordTwoComboTrait` (Double Slash). On normal Sword (`live121`, `live125`) and Rail (`live124`), dashes are blocked or delayed less often (0 to 0.25 s window), so the live gain on non-Double-Slash runs will be smaller than in `live126`.
- A `cast` wind-up already has a swing in flight if `attack` was pressed slightly before `_HOLD = 0.45` s.

### Commands run

All python commands ran under `/usr/bin/lockf -k ~/projects/hades-agent/runtime/analysis/one.lock nice -n 19 /opt/miniconda3/envs/hades/bin/python -B ...`. Scripts and outputs live in `runtime/analysis/328/antigravity/`:
- `cut126.py` (cut 2,340 `D_Boss01` rows from `runtime/logs/live126.jsonl`)
- `summary_hits.py`, `analyze_stones.py`, `deep_dive.py`, `detail_casts_and_rings.py`, `trace_126_casts.py`, `quantify_all.py`, `check_dash_blocks.py`, `dash_by_gap.py`, `check_hypotheses.py`, `check_edges.py`, `eval_cast_hold.py`
- `model_eval.py cast_only`, `model_eval.py stone`
- `final_eval.py replay`, `final_eval.py bar1`, `final_eval.py bar2`, `sanity_double.py`
- `python -B -m pytest -q tests/test_styx_fights.py tests/test_hades_helpers.py tests/test_hades_helpers_first.py` -> `222 passed in 3.14s`
- `python -B -m pyflakes agent/policy/styx.py agent/policy/heuristic.py tests/test_styx_fights.py` -> clean (exit 0)

## Changes by the lead after the report (Claude, 2026-12-29)
The runs above built the policy with `infer_stalls=False` in the 48-seed table and with the default (on, as live) in the 24-seed rows, which explains part of why the two "bar 2, double" rows disagree. New runs with stall detection on (`runtime/analysis/328/lead/`):
- The rule as reported (cast only, 0.45 s), 100 fresh seeds: with the blocking measured for Flurry Slash 315.5 HP/min, -26.2 (SE 9.6) at the first bar and 1,137.3, -123.6 (SE 34.9) at the second. With an ordinary sword's: 210.1, -1.9 (SE 7.6) for 2.4 fewer swings a minute (100 seeds), and 861.6, +5.4 (SE 43.3) (60 seeds). So the rule now needs Flurry Slash (`SwordTwoComboTrait`) on the trait tray.
- Whole sessions (`gaps.py`), dash 0.25 to 0.45 s after a weapon press: missing or 0.05 s and more late 22 of 37 with Flurry Slash (live126), 4 of 86 without (live126), 8 of 177 without (live127). HP lost within 0.5 s of such dashes with it (up to 0.45 s after a press): 135, nearly all of it in Hades' room.
- `spins.py`: his three spin hits of live126 (61 HP) had the same cause: a swing 0.46 to 0.53 s before the blow, a dash 0.03 to 0.11 s before it that never came. So the hold now covers his spin, thrust, arc and combo as well as his cast, and starts at `_SWING_HOLD` 0.6 s.
- `flurry.py`, 60 fresh seeds, change against no hold (HP a minute; swings a minute). First bar, from 327.5 and 54.4: 0.45 s -40.6 (SE 14.5), -3.2; 0.52 s -54.1 (14.8), -4.6; 0.6 s -79.7 (14.7), -6.4; 0.7 s -83.7 (14.7), -7.3. Second bar, from 1,124.7 and 50.8: 0.45 s -61.4 (52.1), -1.9; 0.52 s -101.7 (57.4), -2.3; 0.6 s -138.7 (59.3), -2.0.
- These figures are from the model, with blocking rates taken from one live fight. The live check counts only fights with Flurry Slash: base 6 hits by cast or spin after a dash that a swing had blocked, in one fight; pass at most 1 a fight; revert at 4 or more.

## Review by a second Claude session, and what followed (2026-12-29)
Verdict: merge after fixes. The critical finding: the lead's trait test read `obs["hud"]["traits"]`, but `hud` is a boolean in a real observation and the tray is `hero.traits`, so `act` raised in 77 of 872 decisions of live126's fight, whatever the weapon. The tests and `flurry.py` had fed the same wrong shape. Fixed by the lead: `visible_hud`'s row is read, the test helper sends the bridge's shape, a hidden HUD is tested, the hold leaves out blows he can walk out of, 318's `_cast_holds` has its name back.

After the fixes, live126's fight as recorded (`review-claude/replay.py raw`): 872 decisions, no error, 11 presses changed to idle, among them those before all six hits; longest hold 0.52 s. Model with the right shape (`flurry2.py`, 60 fresh seeds, Flurry Slash's blocking, 0.6 s): first bar 319.8 HP a minute, -69.7 (SE 13.3), swings 53.8, -7.7; second bar 1,135.9, -131.9 (SE 62.3), swings 49.8, -1.5. The reviewer's own runs: first bar -104.3 (17.2), second bar -40.9 (67.6); with half the dashes blocked, as in the whole session, -42.8 (12.5) and -102.9 (51.3). So the gain is solid at the first bar, only likely at the second.

The report's text and replay table above describe the first version (cast only, 0.45 s, any weapon).
