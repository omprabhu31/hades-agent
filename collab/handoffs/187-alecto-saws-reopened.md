# 187: Alecto's thrown saws, reopened with real saw ends
Status: MERGED, live check open
Owner: Claude (lead)

## Goal
Fewer hits from Alecto's thrown saws (`HarpyWhipShot`, `HarpyWhipShotRage`), her costliest attack: 133 of 211 HP and 271 of 358 HP in live102's two fights.

## Context
- 154 was closed because its path model did not reproduce the recorded saws. Condition for reopening: the model must first recover the recorded hits on the recorded hero path.
- Since live096 the probe logs each saw's launch and end (position, heading, time). Offline only; the policy never sees them. 37 saws with both ends (lead, 2026-12-23) show:
  - 400 units/s and a turn of 35 degrees/s are right: a 0.6 s saw ends within 1 unit and 1 degree.
  - Saws fly over the two pillars. Only the four outer walls turn them.
  - They do not turn straight back at a wall, as 154 assumed. They leave roughly along the wall's normal (blend 0.85 from "straight back" to the normal) and home again after about 0.25 s.
  - They turn when their own body (90 by 45) reaches the wall, scaled by about 1.25.
- Settings were chosen on those 37 saws, frozen, then scored once on 154's 35 older fights (live071 to live094, 468 saw hits), on the recorded hero path with the logged launch:

| Model | Hits explained | Precision |
| --- | ---: | ---: |
| 154 | 0.55 | 0.37 |
| new | 0.72 | 0.44 |
| new, hits shifted by 2 or 3 s (control) | 0.17 | 0.09 |

  On live084 to live094 alone (153 hits): 0.52 to 0.73, precision 0.41 to 0.46.
- Limits: after two bounces the end is still often 150 units off or more; two neighbouring settings do as well as the frozen one; explaining hits on a known path is not a forecast, and no saving in HP is claimed.

## Proposed change
Put the new flight into 154's `SawCloud` (branch `fix/154-alecto-saws`), which steers by expected hits from throws seen on screen. First repeat 154's forecast test (0.3 and 0.6 s ahead) and its simulation with saws that follow the new physics. Both reviews' open faults (view certificate at camera clamps, missed releases) still need an answer.

## Scope
`agent/policy/alecto_saws.py`, Alecto's saw code in `heuristic.py`, `tests/`, this file. Visible throws only; no probe data in the policy.

## Acceptance criteria
- Forecast at 0.3 and 0.6 s clearly better than 154's (interval over fights clear of zero).
- Closed-loop saw HP a fight down, interval clear of zero, also with noisier saws than the policy assumes.
- Full suite and pyflakes clean; two reviews.

## Report

### Change
154's branch is merged into current main, with:
1. **Flight** (`alecto_saws.py`): only the four outer walls turn a saw, when its body (90 by 45, times 1.25) reaches them. It leaves 85% of the way from straight back to the wall's normal and homes again after 0.25 s. 154's own noise settings are kept.
2. **On screen or not** (154's first open fault): her pose, release and facing count only inside `CueView`'s box, which knows where the camera stops at an arena edge. 154 used a fixed box round the hero.
3. **Missed releases** (second open fault): a throw whose pose has ended without a release read is covered by the old orbit at once, not after 0.35 s.

The steering is 154's, unchanged. Scripts: `runtime/analysis/187` (git-ignored).

### How good the flight is
- **Before the first wall it is close to exact.** Live096 to live102, 46 launches: well inside the hit area (inner half) 40 of 48 modelled contacts are real hits, just outside it (1.0 to 1.15) 17 of 86. The hit area is right.
- **After a wall it is not.** Between the first and second wall contact, on 154's older fights from live075 on, recall is about 0.3 to 0.4 and precision about 0.35. Of 12 rules for leaving a wall (straight back, mirror, normal, towards the hero, mixtures) tested there, blends towards the normal did best on both sets of fights, none well.
- **Real saws are steadier than the cloud assumes:** the 37 logged ends are 229 units (median) from the model for lives of 9 to 12 s, against 458 for the cloud's own noise.

### Forecast (visible throws only, hero's future extrapolated)
A saw hit within 0.1 s of the lead time, on 154's 26 older fights from live075 on, which neither the flight nor the noise was fitted to. Interval: 95% over fights, against 154.

| | 154 | 187 | Difference |
| --- | ---: | ---: | ---: |
| 0.3 s, AP | .212 | .244 | +.009 to +.058 |
| 0.3 s, AUC | .883 | .898 | +.007 to +.026 |
| 0.6 s, AP | .167 | .184 | -.009 to +.043 |
| 0.6 s, AUC | .867 | .878 | +.001 to +.023 |

So the criterion is met at 0.3 s, and at 0.6 s for AUC only. On the 9 oldest fights, which 154 was fitted to, 187 is no better (AUC slightly worse). Lower noise, tuned on other fights, did worse here and was dropped.

### Closed loop
154's simulator (real policy, recorded boss, simulated hero and saws), with saws that bounce as above. "Realistic" noise lies near the 37 logged ends; "noisier" and "noisiest" are wider. 26 fights, 2 seeds each, main (`79462fb`) against the branch, 95% over fights.

| Simulated saws | Saw HP a fight | Change | Landed swings |
| --- | ---: | ---: | ---: |
| realistic | 111 to 90 | -21 [-37, -5] | +3.9 [2.8, 5.1] |
| noisier | 120 to 85 | -35 [-55, -17] | +3.7 [2.5, 5.0] |
| noisiest | 121 to 111 | -11 [-30, +8] | +3.6 [2.6, 4.5] |
| mirror at walls | 118 to 98 | -21 [-35, -7] | +3.4 [2.5, 4.4] |
| straight back at walls | 108 to 95 | -13 [-31, +3] | +3.2 [2.3, 4.2] |
| every release missed | 111 to 121 | +10 [-5, +25] | +1.3 [0.4, 2.2] |

- All HP lost moves with saw HP (realistic: -21 [-38, -4]). Lunge, bolt and lightning hits do not change clearly.
- The gain is uneven: with realistic saws -49 [-82, -14] on the 8 fights from live084 on, but -8 [-22, +7] on the 18 before, where 154's steering was tuned.
- On the first set, 154's own cloud gave -21 [-51, +18] (2 seeds, realistic).
- **Shared by simulator and policy:** the flight, the walls and the hit area. She does not react to the simulated hero. No live saving is claimed.

### Replay of live096 to live102
- A_Boss02: 750 of 8,612 decisions change, swings 513 to 520. Megaera (6,562) and Tisiphone (17,492): none.
- 41 of 47 real throws start a cloud; the others keep the orbit.
- Time a decision in her room: median 0.4 to 0.6 ms (main 0.3 to 0.5), longest 30 ms.

### Tests
`tests/test_alecto_saws.py`: 40 pass, 6 of them new or changed for this. Full suite: 3,316 passed, 10 skipped, 1 xfailed; pyflakes clean.

### Review
Antigravity (on fab5dc5): approve with changes; both of 154's open faults closed, visible information only.
- Fixed: a throw whose pose was already running when she came into view had its length misread, so a normal saw could pass for an enraged one. It now keeps the orbit. No decision changes in the replay of live096 to live102.
- Tests: 24 of its 52 mutations survived. Eight tests added or tightened (sloping walls, body size, unseen spread, new boss, dash, charge length, long silence, late pose).
- Not changed: a pose that leaves the view for a moment gives both a cloud and the orbit until 6 s after the pose (the safe side).

Claude (second reviewer, on fab5dc5): approve with changes; the evidence is enough for a live trial.
- **Fixed: the live limits.** They rested on an old baseline (below).
- Its own runs with 8 new seeds a fight (realistic saws, against main): saw HP 123 to 86, -37 [-54, -22]; -23 [-37, -9] on the 18 older fights and -70 [-99, -38] on the 8 later ones. So two seeds understated the gain, and the uneven gain is not a warning.
- 13 changes to the simulated saws and boss: none made saws worse. Lunges twice as wide gave +0.3 [0.0, +0.6] lunge hits a fight.
- The simulator is now close to the logs: flown along the recorded path, 0.56 of the recorded hits are matched within 0.15 s, against 0.60 between two simulated runs. It is a little pessimistic (130 saw HP a fight against 103), so quote savings as percentages.
- "Every release missed" is mostly noise: +3 [-7, +13] with 6 new seeds. The rest is a real gap: he does not orbit while her pose is still running. **Not changed, open:** keeping the orbit there gave +0.5 [-3.6, +4.4], but only with every release missed was it tested.
- The forecast gain over 154 is small: the 0.6 s AUC is borderline on a second bootstrap ([-0.001, +0.022]). The noise setting was picked from the same table that reports it.
- The gain over 154's own cloud depends on the wall rule: -17 [-27, -8] with realistic saws, -7 [-21, +6] with noisier ones, none with mirror bounces.

Lead's reading of hard rule 5: the forecast uses her drawn release and what a player sees of the arena, which the user's instruction of 2026-12-22 on computations allows. Its noise is wider than the logged saws', so it claims less than it could.

### Live check
Baseline, the 9 Alecto fights of live096 to live102: 24.0 saw HP a throw (1,130 HP, 47 throws; recounted by the lead) and about 28.5 landed swings a minute (the reviewer's count). 154's older 18.4 and 21.7 no longer hold.
- Judge at 10 fights: pass at 20 HP a throw or less and 26 swings a minute or more.
- Revert at 26 HP a throw or more (at least 20 throws), below 23 swings a minute over 5 fights, or after two fights lost mainly to saws.
- Resampling the 9 fights for HP a throw alone: a true cut of 30% passes in all runs at 10 fights and is never reverted; no change passes in 4%. The swing limits are a judgement, not resampled.
- Log lunge hits as well.

Not played live.
