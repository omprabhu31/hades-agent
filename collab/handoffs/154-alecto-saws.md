# 154: Alecto's thrown saws
Status: review fixes done (offline; needs a re-check by the reviewers and a live trial)
Owner: Claude (Opus 5.5, implementation subagent)

## Goal
Cut the HP that Alecto's thrown saws cost (A_Boss02, `Harpy2`) without losing damage output, or show that no policy change does.

## Context
100, 105, 116 (the fixed orbit for 6 s after the drawn throw) and 147 (beam fans). Scratch scripts and outputs: `runtime/analysis/154` (git-ignored).

## Scope
`agent/policy/alecto_saws.py` (new), Alecto's saw code in `agent/policy/heuristic.py`, `tests/test_alecto_saws.py` (new), this file. No mod, save or gameplay change. The game was not launched.

## Report

### Decision
Keep the change, for a live trial. From her drawn throw it estimates where each saw may be, and steers on the expected hits instead of circling for a fixed 6 s. The estimate ranks risk; it does **not** locate a saw.

After the review fixes, on the eight held-out fights in simulation, the change in saw HP runs **from -32 [-56, -8] to -6 [-21, +13] a fight**, depending on how noisy the simulated saws are (main: 159 to 171). Only the first case is clear of zero, and there the simulated noise equals the policy's own settings. Landed swings rise by 6-8% in every case, clear of zero. **No live saving is claimed.**

### Recorded cost (held-out fights, damage ledger amounts)

| Fight | Saw HP / all HP | Saw hits | Saws thrown |
| --- | ---: | ---: | ---: |
| live084 | 117 / 187 | 17 | 11 |
| live088 | 49 / 135 | 7 | 1 |
| live089 a | 112 / 197 | 16 | 8 |
| live089 b | 112 / 164 | 16 | 5 |
| live089 c | 112 / 222 | 16 | 5 |
| live089 d | 175 / 216 | 25 | 10 |
| live093 | 245 / 293 | 35 | 11 |
| live094 | 125 / 198 | 23 | 6 |
| **Total** | **1,047 / 1,612** | 155 | 57 |

live088 and a saw-free live077 fight are in the logs but not in `episodes.jsonl`. For live084-089 saws total 677 here against 662 in 147; the difference was not traced.

### Step 1: path model
Data: fit on live071-074 (9 fights), untuned check on live075-083 (18), settings frozen, then live084-094 (8).

- **Launch from obs:** the saw pose, then `firedAgo` restarting. It finds 54 of 57 held-out launches, with her position and facing exact and time errors up to 0.36 s.
- **Flight:** 400 units/s, homing from launch at 35 degrees/s, 12 s life, ellipse 1.3 by 0.7 of the radius (125, or 175 enraged), hits 0.2 s apart. It turns straight back at the four arena walls and two pillars. The reversal rests on one lone saw read by hand from a live073 clip; hits alone do not separate it from a mirror bounce. Modelled positions after a bounce are 100-250 units off.
- **Contact along the recorded hero path** (zero lead time, so not a forecast), recall / precision: fit .61/.34, check .48/.30, held out .43/.33. Held-out fights: 084 .41/.12, 088 1.0/.86, 089 a-d .06/.05, .25/.36, .31/.23, .28/.44, 093 .57/.63, 094 .65/.30.

Forecast at decision time, held-out fights, saw hit within 0.1 s of the lead time. The hero's future path is extrapolated, never read:

| Predictor | 0.3 s AP / AUC | 0.3 s recall / precision | 0.6 s AP / AUC | 0.6 s recall / precision |
| --- | ---: | ---: | ---: | ---: |
| Path model | .168 / .871 | .33 / .23 | .155 / .842 | .24 / .19 |
| Near her after a charge | .079 / .741 | .51 / .09 | .091 / .748 | .57 / .10 |
| Saw flies straight at him | .092 / .724 | .21 / .14 | .080 / .723 | .23 / .12 |
| Time since the last saw hit | .127 / .799 | not computed | .087 / .746 | not computed |

- Against the time since the last hit, the model is **not** clearly ahead at 0.3 s (the reviewer's 95% intervals: AP -.003 to .076, AUC -.005 to .124). It is at 0.6 s (AP .022 to .109), and at both lead times when there was no hit in the last 0.5 s (AP .067 to .189 and .058 to .174).
- The AP lead at 0.3 s is clear of zero against the first two baselines (bootstrap over fights: .015 to .121 and .032 to .097). At 0.6 s it is clear against the straight saw (.029 to .116) but **not** against "near her" (-.014 to .129).
- Inside the 6 s window, adding the model to a mix of all naive cues lifts AUC from .697 to .797 at 0.3 s and from .643 to .725 at 0.6 s. That scope was chosen after seeing the data. One fight (live089 c) gets worse.
- It is over-confident: a predicted .71 came true .22 of the time.

I read this as passing the gate for ranking risk, and failing it for dodging a located saw.

### Step 2: the change
- `SawCloud` keeps 48 guesses per saw. A visible HP drop of a saw's size favours guesses near him; standing unhurt counts against guesses on top of him. The seed is fixed, so decisions repeat.
- **Visible information:** a throw starts a cloud only if her pose, release and facing were all read within 910 by 450 units of the hero. That is this room's view at zoom 0.9 (1,067 by 600) less 150 units for camera lag, the box `agent/env/lightning.py` already uses. The gate drops 3 of 54 registered held-out launches, and 7 of 78 on the live075-083 fights. Guesses that later leave the box spread 1.6 times faster; that factor is a judgement, not a fit.
- `_alecto_saw_steer` compares the saw hits expected within 0.6 s. The chooser's action stands if it is below .15, or if no clear walk beats it by .5 (a swing) or .15 (anything else). Otherwise he takes the clear walk with the lowest expected hits. Every walk, his own included, is scored along the part the terrain allows (all 0.6 s, about two thirds of it, or one decision's step), then standing.
- Rage hold, close escape, beam fans, lightning, lunges and other moving dodges keep priority. Without an aligned room map the old orbit runs unchanged.
- **Throws without a cloud** (launch missed or off screen, map lapsed, death, or over 1 s of silence) keep the old orbit for 6 s from the pose. On the recorded held-out fights that is 273 of 9,394 decisions.
- Failed headings are remembered as long as the cloud lives, and dropped once he has moved on. Leaving the room or a new boss clears everything.
- A dash out of a saw was not tried, so nothing relies on dash immunity.

### Closed-loop simulation
The real policy runs through `UnstickPolicy.act` on her recorded path and attack timing, with the hero moved by its own actions and saws re-aimed at him.

**Shared by simulator and policy:** homing law, speed, life, ellipse, walls and the reversal. So it cannot show that these are right. **Not modelled:** her reacting to the simulated hero, lout hits, spikes, death, or a fight ending sooner.

origin/main in the simulator against the recordings, per fight:

| | Saw HP | Sword fires | Landed | Longest gap | Dashes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tuning fights, recorded | 88 | 48 | 42 | 17.3 s | 41 |
| Tuning fights, simulated | 86 | 56 | 47 | 16.8 s | 41 |
| Held-out, recorded | 131 | 60 | 50 | 18.1 s | 52 |
| Held-out, simulated | 168 | 67 | 55 | 21.8 s | 50 |

The simulator overstates held-out saw HP by about 29%. Fight length is fixed by the recording, so compare HP per landed swing. The estimator's skill there (AUC .776, AP .426, base rate .149) is close to its skill on recordings (.797, .360, .112).

### Regression check after the review fixes
Main is `ae0e0e7` (with 158). Same eight held-out fights, 24 new seeds each, paired bootstrap over fights. These fights have been used before, so this is a **regression check, not a fresh validation**. Nothing was tuned on them.

| Simulated saws | Saw HP, main to branch | Change | Landed swings | Saw HP per swing |
| --- | ---: | ---: | ---: | ---: |
| Baseline: noise equal to the policy's own settings | 171 to 139 | -32 [-56, -8] | +4.5 [2.5, 6.4] | 3.15 to 2.36 |
| Noisier | 159 to 154 | -6 [-21, **+13**] | +3.9 [2.0, 5.8] | 2.91 to 2.63 |
| Noisiest | 159 to 146 | -13 [-25, **+2**] | +3.5 [1.6, 5.6] | 2.91 to 2.52 |
| Mirror off walls | 176 to 161 | -15 [-31, **+0.1**] | +4.1 [2.1, 6.1] | 3.22 to 2.75 |
| Every launch missed | 171 to 168 | -4 [-28, +18] | +0.6 [-1.0, 1.9] | 3.15 to 3.05 |

The baseline gain survives honest walk scoring. With noisier saws it shrank (the first version gave -20 and -12), and is not clear of zero. Missed launches now match main; before the fix they had no saw protection.

Other measures per fight:

| | Baseline saws, main to branch | Noisier saws, main to branch |
| --- | ---: | ---: |
| All simulated HP | 203 to 173, -30 [-55, -5] | 189 to 186, -4 [-21, +17] |
| Longest time without a landed swing | 22.4 to 18.3 s, -4.1 [-6.8, -1.5] | 22.3 to 18.9 s, -3.4 [-5.0, -1.6] |
| Heading reversals (135 degrees or more) a minute | 57 to 49, -8 [-11, -5] | 57 to 49, -8 [-11, -5] |
| Bolt hits | 3.7 to 4.0, +0.2 [-0.2, +0.6] | 3.6 to 3.8, +0.2 [-0.3, +0.7] |
| Lunge hits | 0.66 to 0.82, **+0.16 [+0.04, +0.29]** | 0.60 to 0.74, +0.14 [-0.06, +0.35] |
| Lightning hits | 0.97 to 0.83, -0.1 [-0.4, +0.1] | 0.85 to 0.77, -0.1 [-0.3, +0.1] |
| Whip arc hits | 0.14 to 0.15 | 0.15 to 0.14 |
| Dashes | 50 to 52, +1.8 [+0.5, +3.2] | 50 to 51, +1.4 [+0.1, +3.0] |

Saw HP per fight, baseline saws: 084 237 to 206, 088 14 to 14, 089 a 204 to 200, b 203 to 129, c 125 to 87, d 230 to 152, 093 240 to 184, 094 116 to 139.

### Saw behaviours the policy does not assume
Change in saw HP per fight, main to branch. The reviewer ran the first version (`4aca038`) against `2dd6806`; the second column is this version with 8 new seeds.

| Saws that | First version (reviewer) | After the fixes |
| --- | ---: | ---: |
| do not home | -20 [-39, -2] | -21 [-32, -9] |
| turn 90 degrees/s | -50 [-95, -9] | -39 [-65, -18] |
| turn 180 degrees/s | -41 [-86, +15] | -31 [-73, +15] |
| live 6 s | -27 [-55, -2] | -32 [-58, -5] |
| live 20 s | -54 [-102, -20] | -27 [-56, -1] |
| pass through walls | -25 [-37, -12] | -15 [-32, -0.4] |
| fly at 250 units/s | -46 [-103, -1] | -26 [-44, -8] |
| fly at 600 units/s | -13 [-29, +4] | -7 [-25, +11] |
| home only when he is in front | -45 [-69, -20] | -13 [-39, +16] |
| home on her | -6 [-12, +1] | -4 [-15, +3] |
| wander | -13 [-24, -2] | -1 [-12, +9] |
| **leave 90 degrees off her drawn facing** | **+26 [+10, +41]** | -1 [-25, +20] |
| leave 180 degrees off her facing | -29 [-43, -15] | -0.1 [-16, +15] |

The one clear loss is no longer seen, but with a wide interval. The savings are smaller than before in 10 of the 13 cases. Landed swings rise in all of them, by 2.2 to 4.7 a fight. Most differences between the columns are within noise.

**Where the gain comes from.** On the tuning fights, dropping the orbit without steering left saw HP unchanged (95 to 95). That does not hold on the held-out fights: there it costs +15 [+3, +27] a fight (reviewer's run). So the saving comes from the estimate, and the extra swings mostly from dropping the orbit, at a price wherever the estimate is missing. That is why uncovered throws keep the orbit.

### What got worse
- Lunge hits rise by about 0.16 a fight with baseline saws. He spends more time close to her (median 317 against 326 units).
- live094 loses 23 more saw HP with baseline saws; live089 a loses 47 more with noisier ones.
- Decisions are slower (below).

### Checks
- `HADES_TEST_RUNTIME=... nice -n 19 python -m pytest -q tests` after merging origin/main `ae0e0e7`: 2,290 passed, 23 skipped. `python -m pyflakes scripts agent` and `git diff --check`: clean.
- `tests/test_alecto_saws.py` covers each review item, through `policy.act` where practical. 17 mutations of the new code are all caught, including hit weighting, resampling, the mirrored facing and the full-step terrain check.
- Open-loop replay (`tests/offline_alecto_fan_replay.py`, live084-089): 0 changes in 3,642 Megaera decisions, 4,786 Tisiphone decisions and 35,336 decisions over 257 other room visits. In A_Boss02, 714 of 6,569 change (717 with stall inference on), attack presses go from 358 to 372, and decisions exposed to beam fans stay at 30 (31).
- Time per `policy.act`, live084 and live093, three passes each: median 0.27-0.36 ms against 0.19-0.24, 99th percentile 5-13 ms against 2-7, worst 27 ms against 37. A decision is about 100 ms.

### Not changed, for the lead
The old orbit still starts from her saw pose wherever she is, even outside the view box, as on main. Gating that would change main's behaviour, so it is left for a separate decision.

### First live fights
Recorded baseline: 18.4 saw HP per throw, 21.7 landed swings a minute. Judge at fixed points, not after every fight:
- **After 5 fights, provisional pass:** saw HP per throw 16 or less, and 21 or more landed swings a minute over those 5 fights.
- **After 10 fights, confirmed:** the same two limits over all 10.
- **Revert at either point:** saw HP per throw 22 or more (with at least 20 throws), or fewer than 18 landed swings a minute over the last 5 fights.
- **Revert at once:** two fights lost mainly to saws. One lost fight is not a trigger.
- **Log each fight:** throws drawn, launches missed or gated, lightning hits and lunge hits.

Resampling recorded fights, a policy that changes nothing passes at 5 fights 5-17% of the time and is confirmed at 10 in 3-11%. (Under the first limits the reviewer found 13-25%.) A policy with a quarter less saw HP is confirmed 84-94% of the time, one with 15% less only 50-57%. An unchanged policy is reverted in 10-20%. The lost-fight rule is not in these figures.

### Only a live run can show
- Whether real saws are as predictable as the simulated ones, and whether reversal at walls is general.
- How she reacts to a hero who swings sooner after a throw, and what louts then cost.
- Whether walks end where the simulator puts them.

What would settle the path: more lone-saw positions read from clips, or a read-only mod export of the drawn saw's position when it is on screen (147 suggests where to look). That needs the lead's approval and a live check.
