# 147: The Tartarus boss costs most of the hero's health (A_Boss02, live089)
Status: DONE (offline; needs a live check)
Owner: Claude (Opus 5.5, implementation subagent)

## Goal
The Tartarus boss fight in A_Boss02 is won but costs about 160-215 HP (four live089 fights: 196, 158, 216, 215), so the hero reaches Asphodel weak. Break the damage down, fix the biggest one or two avoidable sources from drawn cues and game-data timings, and keep the hero's damage output.

## Context
- The brief named the boss as Tisiphone. **A_Boss02 is Alecto (`Harpy2`) in every log here.** Tisiphone (`Harpy3`) is A_Boss03 (live084 37 HP, live086 98, live088 29, live089 83). The four live089 fights the brief cites, and its acceptance criterion (no changed decisions outside A_Boss02), are the Alecto fights, so this task works on Alecto.
- Logs: `runtime/logs/live084` to `live089`, runs `runs/*-live08N`. AGENTS.md rule 5: policy input is only what a player sees. The damage ledger, shot ledger and enemy HP are used only for analysis labels.
- Earlier Alecto work: handoffs 064, 069, 076, 097, 100 (saw orbit), 105, 116 (saw window to 6 s, radial fallback).

## Scope
`agent/policy/heuristic.py`, `tests/test_alecto.py`, new `tests/offline_alecto_fan_replay.py`, this file. No mod change. The game was not touched (live090 was running).

## Acceptance criteria
Open-loop replay over live084-089 with 0 changed decisions outside A_Boss02, changes inside, swings old vs new; tests; full suite and pyflakes clean.

## Report

Branch `fix/147-tisiphone` from `ac3ae42` as briefed. `origin/main` is now `578159a`, one log-only commit ahead.

### Breakdown

HP is the ledger's `hpLost`, each hit counted once per visit. Scratch scripts are in the session scratchpad, not committed. The only Alecto fights in live084-089 are live084, live088 (not in `episodes.jsonl`, see handoff 144) and live089 (four).

| Fight | HP | Saw (rage + normal) | Rage lunge beams | Thug | Rage blast | Other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live084 | 186 | 116 | 14 | 38 | 4 | 14 |
| live088 | 121 | 49 | 28 | 0 | 18 | 26 |
| live089 #1 | 196 | 111 | 32 | 32 | 8 | 13 |
| live089 #2 | 158 | 106 | 16 | 8 | 20 | 8 |
| live089 #3 | 216 | 106 | 20 | 40 | 12 | 38 |
| live089 #4 | 215 | 174 | 24 | 8 | 0 | 9 |
| **Total** | **1,092** | **662** | **134** | **126** | **62** | **108** |

"Other" is lunge 27, chase lightning 27, rage whip 23, whip arc 21, spikes 10. live089's four fights add up to 785, of which saws are 497 (63%).

**Saws (`HarpyWhipShot`, `HarpyWhipShotRage`): biggest, not fixable from what obs carries.**
- Drawn cue: `AlectoWhipShotCharge` (1.0 s, 0.65 s enraged). After the throw the saw is drawn on screen (seen in the live089 clip, `room_0108.mp4` at 83-90 s), but the mod cannot read projectile positions (`docs/game_state_reference.md` section 3: no projectile list, no id from `OnWeaponFired`). The policy only knows the throw happened.
- The hits come in bursts: 48 bursts of 1-6 hits 0.2 s apart (the projectile's `Fuse = 0.2`, `MultiDetonate`). The rage saw has `DamageRadius = 175` (125 normal), homes at 400 units/s and lives 12 s (`EnemyProjectiles.sjson` `HarpyWhipShot` / `HarpyWhipShotRage`). Up to three throws in a row (`MaxConsecutiveUses = 3`).
- The hero was **walking** in 557 of the 662 saw HP (the last input in the 0.6 s before each burst; path speed mostly 400-540 units/s, mostly 300-550 units from her). That is the 100/116 orbit at work, and it still gets caught. Idle 49, unmatched 49, dash 7.
- Dead reckoning was tried again from the shot ledger (launch point and facing, or aim at the hero; turn rates 20-2000 degrees/s; both y conventions). No model separates hits from non-hits: the best gives 53% of hits vs 35% of control frames within 200 units (100 degrees/s, aimed). Near-instant homing puts the model saw within 250 units in 98% of hits, but also in 92% of control frames. The ledger also misses throws: some hits come 14-22 s after the last logged launch, longer than the 12 s fuse.
- What would fix it: a read-only, visible-only export of the drawn saw (the `FuryAlectoThrow` graphic) if the engine exposes it, for example through `GetIdsByType` or an attached animation id. That cannot be checked without running the game, so it is not attempted here. Recommended as a separate, live-verified task.

**Rage lunge beams (`HarpyLungeRageBeamAlecto`): second, fixable, done.**
- Game data: `HarpyLungeAlecto` (`WeaponData.lua`) has `RageDumbFireWeapons = { "HarpyLungeRageBeamAlecto" }`, `FireTicks = 3`, `AITrackTargetDuringCharge = false`. `HarpyLungeRageBeamAlecto` inherits `HarpyWhipRageBeam` (`EnemyWeapons.sjson`): five `HarpyBeamAlecto` bolts, `ProjectileAngleOffset = 30`, `Spread = 0`, 800 units/s, range 2000.
- Shot ledger (live089): each enraged lunge launches 0.44-0.59 s after the drawn `Fury2LungeCharge` pose (normal lunges 0.62-0.87 s; live084, 088, 089). Beam volleys leave her start point and points 300-306 and 603-621 units along her facing, about 0.1 s apart, all at her pose-time facing.
- When it happens: only enraged lunges. At or below a quarter of her bar her last stage runs `EnrageHarpyPermanent` (`EnemyData.lua` Harpy2 `AIStages`, `AIEndHealthThreshold = 0.25`). The game draws that as "Permanently Enraged" text and her red colour grade. In live084, 088 and 089, all 28 lunges at `hpFrac <= 0.25` were enraged. Above it 13 of 57 were, and the pose alone does not tell those apart.
- Ledger hits: 34 hits, 134 HP. 18 hits (71 HP) came at `hpFrac <= 0.25`. Before the fix the policy guarded only the lunge body (`_meg_lunge_zone`), not the fans.

Thug (`PunchingBagUnit`, 126) and rage blast (62) are next. The thug is ordinary melee. The blast has the 097 gap logic.

### Change

`agent/policy/heuristic.py`, `_alecto_threats` plus a new `_alecto_fan_lanes`:
- When her `Fury2LungeCharge` pose is drawn and her visible bar `hpFrac` is at or below 0.25, the policy adds 15 lanes: five headings at -60 to +60 degrees about her pose facing, from her position and from 303 and 606 units along her facing. They use the existing rage-spoke margin of 45 and reach 2000. These are threats from the pose, and urgent from two decisions before the earliest enraged release (0.7 × 0.65 s minus the pose age), as the lunge lane already is.
- The lanes outlast the pose. They are held until the release, plus 0.3 s for the three volleys, plus the flight time to the hero's distance from the farthest point (at most 2000/800 s). The longest hold is therefore 0.455 + 0.3 + 2.5 s from the pose start. They are cleared on a room or boss change.
- The existing ranged evasion picks the action. It usually keeps the hero in a gap between spokes, or walks along one, instead of stepping into a spoke.
- Inputs: the drawn pose, its age, her position, facing and bar fraction, and the hero's position. Nothing from `info`.

### Replay (open loop, `tests/offline_alecto_fan_replay.py`)

Fury rooms of live084, 085b, 086, 087, 088 and 089, main (`ac3ae42`) vs the fix. Command below. Stall inference off, then on:

| Measure | Stalls off | Stalls on |
| --- | ---: | ---: |
| A_Boss01 (Megaera) decisions changed | 0 of 3,642 | 0 of 3,642 |
| A_Boss03 (Tisiphone) decisions changed | 0 of 4,786 | 0 of 4,786 |
| A_Boss02 decisions changed | 470 of 6,569 | 462 of 6,569 |
| of which at her `hpFrac <= 0.25` | 470 | 462 |
| A_Boss02 attack presses, main → fix | 359 → 358 | 359 → 358 |
| Longest no-attack stretch, worst A_Boss02 fight, main → fix | 269 → 270 decisions (31.8 → 32.0 s) | 269 → 270 |
| Fan-exposed decisions (projected step ends on a rebuilt bolt's path), main → fix | 49 → 33 | 49 → 40 |
| Recorded hero, same metric | 54 | 54 |
| Ledger rage-beam hits with a changed decision in the second before | 19 of 27 | 19 of 27 |

Per fight, the attack presses are unchanged except live089 #3 (100 → 99). The longest no-attack stretch grows by at most 2 decisions (0.2 s), in live084 (124 → 126) and live089 #1 (269 → 270).

The fan-exposure metric rebuilds bolts from the ledger's volley points (645 bolts) and scores one 0.1 s decision against them. The ledger counted 27 hits here, against 34 in the breakdown above, because this pass counts only frames matched to a recorded input.

Diagnostics (stalls off): 34 exposed decisions at `hpFrac <= 0.25` under main, 18 under the fix. 21 of them changed to clear, 5 changed from clear to exposed, 13 were changed but still exposed, and 3 were unchanged. The other 15 exposed decisions in the fix are above 0.25, where the fix does not act.

The changed actions were mostly walk to another heading (215), walk to hold (82: holding a gap between spokes), hold to walk (70), and walk or hold to dash (45).

Control: up to 150 matched decisions of every other room visit in the full live084-089 logs, each from a fresh policy pair (`--control`). Result: 0 changed of 35,336 decisions in 257 visits. That replay ran with stall inference off. Outside A_Boss02 the new code returns before doing anything.

### Tests

`tests/test_alecto.py` has five new tests (66 pass):
- Three recorded-frame regressions from live089 frames 12147, 12215 and 29096. Main walked from a gap into a spoke. The test checks the step against fans rebuilt independently from the game data.
- The fan exists at `hpFrac` 0.25 and not at 0.26.
- The fan outlasts the pose, keeps its end time, and expires.

With main's heuristic swapped in temporarily, all 5 fail: the three regressions on behaviour, the other two on the missing state.

### Commands

From the worktree. `S` is a scratch folder holding `heuristic_main.py` (`git show ac3ae42:agent/policy/heuristic.py`) and `ex/<run>.jsonl` (`grep -F '"name": "A_Boss0'` of each bridge log). `REPO` is the main checkout. Everything runs under `nice -n 19` with `/opt/miniconda3/envs/hades/bin/python`.

```sh
(cd tests && PYTHONPATH=.. python -B offline_alecto_fan_replay.py "$S/heuristic_main.py" "$REPO" "$S/ex")
(cd tests && PYTHONPATH=.. python -B offline_alecto_fan_replay.py "$S/heuristic_main.py" "$REPO" --control)
HADES_TEST_RUNTIME="$REPO/runtime" python -m pytest -q tests
python -m pyflakes scripts agent tests/offline_alecto_fan_replay.py tests/test_alecto.py
git diff --check
```

Full suite: 2069 passed, 23 skipped. pyflakes and `git diff --check`: clean.

### Open

- Open loop only. Whether holding a gap or side-stepping actually avoids the beams, and the real cost in damage output, needs a live Alecto fight that reaches a quarter of her bar.
- Above a quarter, 13 of 57 lunges were enraged (temporary rage after a build). Those fans are not guarded, because the drawn rage state (the colour grade and "Enraged" text) is not in obs. 15 of the 33 exposed decisions left are there. A visible-only export of "enraged" (both states are drawn) would let the same lanes cover them.
- Saws remain the biggest loss (662 of 1,092 HP). See above: they need a position export, checked live.
- The fan geometry assumes the fan is centred on her facing, like Meg's `HarpyBeam`. The ledger records only the shooter's facing, not each bolt's angle. Recorded hits sat at -43 to +47 degrees from the volley points, which fits a centred fan but does not prove it.

### Round 2 (review of 0ea0008: Grok approve, Codex request changes)

Changes in `agent/policy/heuristic.py`, one per finding:
1. Cancelled lunge (Codex P2). Once her pose ends (or another pose replaces it) before a fan's earliest release, that pending fan is dropped, the same way the lunge lane is. A fan that has already been released keeps flying.
2. Muzzle offset (Codex P2). `HarpyWhipRageBeam` has `BarrelLength` 150 (`EnemyWeapons.sjson`). The policy's lanes now start 150 units out along each heading (`_RangedZone` `near`), and the replay starts each rebuilt bolt there too.
3. Overlapping lunges (Grok, low). `_alecto_fans` is now a list with one entry per lunge, each dropped at its own end. A pose start within 0.3 s of the last one counts as the same charge, and it refreshes that fan only before the release.
4. Independent test geometry (Grok, low). The tests take the volley points recorded in the live089 shot ledger for each test lunge, not the policy's 303-unit step. The headings come from the game values (five bolts, `ProjectileAngleOffset` 30, `BarrelLength` 150). Centring the fan on her facing is still an assumption: it is the engine convention fitted for Meg's `HarpyBeam` in live032. The ledger stores only the shooter's facing, so it cannot confirm the centring.
   - Frame 12215 was dropped from the regressions. Measured against its recorded volley points, the hero already starts 44.8 units from a spoke, inside the margin, before any decision. Frame 29361 replaces it.

Replay (same commands, rebuilt bolts now start at the muzzle):

| Measure | Stalls off | Stalls on |
| --- | ---: | ---: |
| Megaera / Tisiphone decisions changed | 0 / 0 | 0 / 0 |
| A_Boss02 decisions changed (all at `hpFrac <= 0.25`) | 474 of 6,569 | 465 of 6,569 |
| Fan-exposed decisions, main → fix (recorded hero 58) | 62 → 30 | 62 → 31 |
| Attack presses, main → fix | 359 → 358 | 359 → 358 |
| Longest no-attack stretch, worst fight | 269 → 270 decisions (31.8 → 32.0 s) | same |
| Control, other rooms | 0 of 35,336 decisions (257 visits) | |

Tests: `tests/test_alecto.py` 68 passed. Two tests are new: a cancelled lunge drops its pending fan, and a second lunge keeps the first fan in flight.
- On main, 7 fail: the 3 regressions on behaviour, the others on missing state.
- On 0ea0008, the 4 state tests fail only because `_alecto_fan` became `_alecto_fans`. The 3 regressions pass there too, so the cancel and overlap fixes are covered by state checks, not by a recorded fight.

Full suite: 2071 passed, 23 skipped. pyflakes and `git diff --check`: clean.
