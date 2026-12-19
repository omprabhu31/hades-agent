# 157: Why no dart dash came before the Bone Hydra's main-head hits
Status: DONE offline, live check open
Owner: Claude (implementation sub-agent)

## Goal

Find what stopped a dart dash before each of the 41 main-head dart hits (287 raw HP) in the eight recorded fights of handoff 155, and fix what is safely fixable.

## Context

- Base `308a01a`, branch `fix/157-hydra-dash-availability`. Read 155 and 155b first.
- All eight fights had been looked at before. **Nothing here is a held-out test.** live082b/083b (four older fights, from before the dart dash existed) are a second look only.
- Replay is open loop: it fixes the hero's recorded path. It shows what the policy would press, not that a dodge works.

## Scope

`agent/policy/heuristic.py` (B_Boss01 only), `tests/test_hydra.py`, this file. Flight model, door, shop and Megagorgon code untouched; the 155b patches were not applied.

## Result in short

- The largest cause (24 of 41 hits) is that no alarm came in time. That is the estimator and slow decisions, not dash availability.
- The largest clear fault is the dash cooldown. It counts decisions, and a routed walk stretches a decision to 0.2 to 0.3 s, so the policy refused dashes that had already recharged. It accounts for 6 hits (42 HP). **Fixed, B_Boss01 only.**
- No hit was preceded by a dash spent on an approach. Every earlier dash that blocked an alarm for the dart that hit was itself a dart dash.

## Correction: the hero has two dash charges (lead, 2026-12-19)

The text below assumes one charge. It is wrong about that: the agent bought Greater Reflex (`StaminaMetaUpgrade`, `ClipSize` +1) on 27 November 2026, and the logs show dashes 0.10 to 0.49 s apart. After such a pair, presses fail until about 0.83 s after the first. So:

- The three hits below called "dash really recharging", and live087 2632.58, probably had a charge to spend. The policy would not have used it: it plans with one.
- The unfired press at 0.87 s in live087 was probably not a recharge problem.
- The 0.85 s of the change is cautious rather than necessary. The change itself is unaffected.
- Planning with both charges is the larger opportunity, in every room. Spending both could leave a slam uncovered, so it needs its own design (handoff 158).

## Attribution

An alarm is the policy's own test: the nearest tracked dart is within 0.3 s. Each hit has one cause, from the decisions 0.1 to 0.7 s before it. An alarm counts towards a hit if its dart was due within 0.2 s of it. If several apply, the order is: cooldown miscounted, earlier branch, guard, recharging. Lines refer to `agent/policy/heuristic.py` at the base commit.

| Cause | Hits | HP |
|---|---:|---:|
| No alarm: the estimate came within 0.3 s less than 0.1 s before the hit, or not at all | 14 | 98 |
| No alarm: a decision of 0.18 to 0.32 s stepped over the alarm window | 9 | 63 |
| No alarm: the dart that hit was no longer tracked | 1 | 7 |
| **Alarm, dash recharged by the game clock, policy still counting (4795)** | **6** | **42** |
| Alarm, no safe heading (`_hydra_dart_dash` guards, 4793) | 4 | 28 |
| Alarm, dash really recharging after an earlier dart dash | 3 | 21 |
| Alarm, `_evade_ranged` returned first for a Roar lane (7145) | 2 | 14 |
| Point-blank: hit as the dart appeared, nothing to track | 2 | 14 |
| **Total** | **41** | **287** |

- **Menu, stone, knockback:** none of the 41.
- **Guards, 4 hits.** One (live089, 2087.70) had lava on all four headings. In live084 2715.57, live087 2617.04 and live089 2051.62 every heading failed the shared zone check or lava, most of them both. These protect him, so they stay.
- **Earlier branch, 2 hits** (live085b 1735.16, live093 2343.90). The hero was inside a drawn Roar lane both times. Left alone.
- **One "estimate too late" hit** (live093 2259.43) was launched only 0.12 s before it landed, so it is nearly point-blank.
- **What dashes were for.** Of 236 recorded dashes in the eight fights: 100 slam, Roar or other zone, 88 dart, 30 close hit (7775), 17 lava or other, 1 not reproduced by the replay.

### Recorded inputs against the replay

- With room geometry loaded, the replay gives the recorded button in 99% or more of decisions in all eight fights, and 235 of 236 recorded dashes. Each run's own code gives the same counts as the present policy.
- They disagree on 9 replayed dashes that were not pressed and 1 pressed dash that was not replayed. None of the 9 is within 0.7 s before a main-head hit.
- 5 of 235 matched dash presses show no dash in the ledger. One came 0.87 s after the previous dash, 0.04 s before the hit at 2632.58 in live087. I can't tell whether the hit or the recharge stopped it.

### Correction to 155b

The room geometry lives in the git-ignored `runtime/`, so code in a worktree or an extracted run archive silently replays without a lava map. My first replay did, and invented dart dashes that live play had refused because of lava. 155b's whole-policy replay shows no sign of setting the path, so its "covers 2 of 13 and 5 of 28" is probably affected. With the map, the present policy returns a dart dash 0.1 to 0.7 s before **3 of 41** hits, not 7. 155b's main conclusion rests on ledger dashes, but its alarms came from the same kind of replay and I did not recheck them.

## Change

In B_Boss01 the dash also counts as ready 0.85 s of game time after the decision that pressed it (`_HYDRA_DASH_RECHARGE`). The eight-decision count still applies if it ends sooner, and other rooms are unchanged.

- Why 0.85: the charge returns 0.74 s after the dash fires. Decision to fire took under 0.06 s in 95% of 283 dashes. Over eight decisions the policy's frame clock ran ahead by under 0.05 s in 99% of cases (0.07 s at most).
- It uses only elapsed game time and the agent's own presses.
- Slam, Roar and lava dashes in that room get the dash back sooner too.

### Replay, present policy against the change

| | Eight fights, present | Changed | live082b/083b, present | Changed |
|---|---:|---:|---:|---:|
| Decisions changed | - | 34 of 9,590 | - | 17 of 3,077 |
| Dart dashes | 88 | 98 | 31 | 33 |
| Main hits with a dart dash 0.1 to 0.7 s before | 3 of 41 | 10 of 41 | 13 of 54 | 14 of 54 |
| Main hits with a dart dash 0.05 to 0.35 s before | 0 of 41 | 5 of 41 | 8 of 54 | 9 of 54 |
| Slam, Roar or other zone dashes | 101 | 101 | 38 | 38 |
| Swings | 1,111 | 1,111 | 263 | 263 |

- The change presses a dart dash in time for 5 of the 6 miscounted hits. The sixth (live087 2632.58) was 0.76 s after the last dash, inside the margin.
- All 149 non-dart dashes in the eight fights are still pressed within 0.15 s. In the older fights one lava dash comes 0.3 s earlier; the other 60 stay.
- 18 dart dashes are new in the eight fights. Some later ones move or drop out, because a new dash uses the charge. That is a real cost: a dash for one dart can leave the next one uncovered.
- The row from 0.05 to 0.35 s (0 to 5 of 41) is the fairer one: the dash protects for 0.24 s, and two of the seven new dashes in the wider row come 0.62 and 0.69 s before the hit.
- "Miscounted" links a hit to the alarm whose dart was due within 0.2 s. It does not prove that the same dart hit, or that the press would have fired.
- **This is not a measured saving.** 42 HP is what the six hits cost, not a forecast.

## Live keep/revert limits (proposals)

Baseline, six fights with main-head darts: 41 hits from 202 launches (20%), 20.2 raw HP/min from main-head darts (5.7 to 34.1 by fight), 10.9 to 15.8 dashes/min, 57.6 to 86.6 sword fires/min.

- **Keep** for further evaluation if, over at least three fights and 100 main-head launches, hits are at most 15% of launches, total raw HP per minute does not rise, and sword fires per minute stay within 5% of comparable fights.
- **Revert** if a dash pressed 0.85 s or more after the last one, but before eight decisions, leads into lava, a slam or a Roar twice; if a slam, Roar or lava escape finds no dash because a dart dash went before it, twice; or if more than 5% of dash presses do not fire (baseline 5 of 235). Count presses the clock allowed separately, and compare fights by Hydra phase.
- 100 launches cannot separate 15% from 20% reliably. Treat a pass as provisional.

## Open

- **Slow decisions, 9 hits.** A routed walk beside lava holds the step for 0.1 s and then waits for two more frames. Dashing earlier for a dart due during such a step, or skipping the timed walk, might help. I did not try either: the first relies on how long dash immunity lasts, the second trades away lava protection.
- **Late estimates, 14 hits.** This is the flight model, which was out of scope.
- Other rooms still count the recharge in decisions. The Claude review counted decisions that wanted a dash at least 0.85 s after the last and were refused: in live086, live087 and live093 together 12 in B_Boss01, 16 in seven other Asphodel rooms and 1 in C_Boss01. Damage followed within 0.5 s in 5 of the 16. Handoff 158 covers this.

## Per-hit table

Times are game seconds; alarm times are relative to the hit. "Miscounted" means the dash had recharged.

| Run / fight | Hit at | HP | Cause | Alarms 0.1 to 0.7 s before |
|---|---:|---:|---|---|
| live084 / 51013 | 2690.08 | 7 | point-blank | - |
| live084 / 51013 | 2715.57 | 7 | guard | -0.23 guard; -0.12 guard |
| live084 / 51013 | 2730.55 | 7 | no alarm: estimate reaches 0.3 s too late | -0.62 miscounted (0.88 s after other dash); -0.51 miscounted (0.99 s after other dash) |
| live084 / 51013 | 2806.03 | 7 | recharging | -0.68 dart dash pressed; -0.58 recharging (0.08 s after dart dash); -0.18 recharging (0.47 s after dart dash) |
| live084 / 51013 | 2806.43 | 7 | no alarm: slow step jumps the window | -0.58 recharging (0.47 s after dart dash) |
| live084 / 51013 | 2806.79 | 7 | no alarm: slow step jumps the window | - |
| live084 / 51013 | 2833.99 | 7 | no alarm: slow step jumps the window | - |
| live084 / 51013 | 2834.51 | 7 | miscounted | -0.17 miscounted (1.37 s after dart dash) |
| live085b / 31057 | 1735.16 | 7 | earlier branch | -0.20 earlier |
| live085b / 31057 | 1763.53 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live086 / 21277 | 1142.34 | 7 | no alarm: slow step jumps the window | - |
| live086 / 21277 | 1144.58 | 7 | miscounted | -0.29 miscounted (1.29 s after dart dash) |
| live086 / 21277 | 1206.40 | 7 | no alarm: slow step jumps the window | - |
| live087 / 48048 | 2526.38 | 7 | point-blank | - |
| live087 / 48048 | 2553.56 | 7 | no alarm: slow step jumps the window | -0.70 dart dash pressed |
| live087 / 48048 | 2554.03 | 7 | miscounted | -0.57 recharging (0.59 s after dart dash); -0.13 miscounted (1.02 s after dart dash) |
| live087 / 48048 | 2569.18 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live087 / 48048 | 2616.35 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live087 / 48048 | 2617.04 | 7 | guard | -0.70 guard; -0.20 guard |
| live087 / 48048 | 2630.74 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live087 / 48048 | 2632.58 | 7 | miscounted | -0.38 recharging (0.53 s after dart dash); -0.28 recharging (0.64 s after dart dash); -0.15 miscounted (0.76 s after dart dash) |
| live087 / 48048 | 2633.61 | 7 | no alarm: hitting dart not tracked | - |
| live087 / 48048 | 2648.45 | 7 | miscounted | -0.48 recharging (0.59 s after dart dash); -0.21 miscounted (0.86 s after dart dash) |
| live089 / 37442 | 1989.94 | 7 | no alarm: estimate reaches 0.3 s too late | -0.69 recharging (0.09 s after dart dash); -0.46 recharging (0.33 s after dart dash); -0.35 recharging (0.44 s after dart dash) |
| live089 / 37442 | 1991.20 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live089 / 37442 | 2001.61 | 7 | no alarm: estimate reaches 0.3 s too late | -0.69 dart dash pressed; -0.32 recharging (0.36 s after dart dash) |
| live089 / 37442 | 2002.23 | 7 | miscounted | -0.23 miscounted (1.07 s after dart dash) |
| live089 / 37442 | 2016.93 | 7 | no alarm: slow step jumps the window | -0.69 miscounted (0.89 s after dart dash); -0.57 miscounted (1.01 s after dart dash) |
| live089 / 37442 | 2017.65 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live089 / 37442 | 2018.28 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live089 / 37442 | 2051.62 | 7 | guard | -0.21 guard |
| live089 / 37442 | 2055.54 | 7 | recharging | -0.17 recharging (0.64 s after dart dash) |
| live089 / 37442 | 2062.43 | 7 | no alarm: slow step jumps the window | - |
| live089 / 37442 | 2079.56 | 7 | no alarm: slow step jumps the window | -0.69 recharging (0.09 s after dart dash) |
| live089 / 37442 | 2087.70 | 7 | guard | -0.65 guard; -0.44 guard; -0.22 guard |
| live089 / 37442 | 2088.81 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live093 / 42820 | 2259.43 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live093 / 42820 | 2292.02 | 7 | recharging | -0.20 recharging (0.63 s after dart dash) |
| live093 / 42820 | 2324.20 | 7 | no alarm: estimate reaches 0.3 s too late | - |
| live093 / 42820 | 2324.73 | 7 | no alarm: estimate reaches 0.3 s too late | -0.62 earlier; -0.51 guard |
| live093 / 42820 | 2343.90 | 7 | earlier branch | -0.18 earlier |

## Checks

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2,230 passed, 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent`: clean.
- Five new tests in `tests/test_hydra.py`, all through `policy.act`. On the base policy four fail. The fifth, which checks that the dash is not pressed too early, passes on both.
- Scripts and outputs: ignored `runtime/analysis/157` (`dtrace.py` replay, `attr.py` and `sub.py` causes, `compare.py` before and after, `base_rates.py`, `guards.py`, `zones.py`). Ledger data was used for scoring only. No game session was run.

## Reviews (2026-12-19)

Codex and a fresh Claude session, both "approve with changes", on aeb934f. Both reproduced 3 to 10 and 0 to 5 of 41, and found no fault in the timestamp, its resets or the `recovering` readers. Taken by the lead: the correction above, the narrower claims, the added revert rule, the comments, and tests for the 0.85 s boundary and the reset. The policy's behaviour is the same as in aeb934f.
