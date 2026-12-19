# 154: Alecto's thrown saws
Status: DONE (offline; needs review by another provider and a live check)
Owner: Claude (Opus 5.5, implementation subagent)

## Goal
Cut the HP that Alecto's thrown saws cost (A_Boss02, `Harpy2`) without losing damage output, or show that no policy change does.

## Context
100, 105, 116 (the fixed orbit for 6 s after the drawn throw) and 147 (beam fans). Scratch scripts and outputs: `runtime/analysis/154` (git-ignored).

## Scope
`agent/policy/alecto_saws.py` (new), Alecto's saw code in `agent/policy/heuristic.py`, `tests/test_alecto_saws.py` (new), this file. No mod, save or gameplay change. The game was not launched.

## Report

### Decision
Change the policy. From her drawn throw it now estimates where each saw may be, and steers on the expected hits instead of circling for a fixed 6 s. The estimate ranks risk; it does **not** locate a saw. On held-out fights in simulation, saw HP falls by about 20% and landed swings rise by about 9%. With noisier simulated saws the saw saving is no longer clear of zero; the extra swings are. **No live saving is claimed.**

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

- The AP lead at 0.3 s is clear of zero against both (bootstrap over fights: .015 to .121 and .032 to .097). At 0.6 s it is clear against the straight saw (.029 to .116) but **not** against "near her" (-.014 to .129).
- Inside the 6 s window, adding the model to a mix of all naive cues lifts AUC from .697 to .797 at 0.3 s and from .643 to .725 at 0.6 s. That scope was chosen after seeing the data. One fight (live089 c) gets worse.
- It is over-confident: a predicted .71 came true .22 of the time.

I read this as passing the gate for ranking risk, and failing it for dodging a located saw.

### Step 2: the change
- `SawCloud` keeps 48 guesses per saw. A visible HP drop of a saw's size favours guesses near him; standing unhurt counts against guesses on top of him. The seed is fixed, so decisions repeat.
- **Off camera:** nothing is tracked as seen. Guesses outside 910 by 450 units of the hero spread 1.6 times faster. That factor is a judgement, not a fit.
- `_alecto_saw_steer` compares the saw hits expected within 0.6 s. The chooser's action stands if it is below .15, or if no clear walk beats it by .5 (a swing) or .15 (anything else). Otherwise he takes the clear walk with the lowest expected hits.
- Rage hold, close escape, beam fans, lightning, lunges and other moving dodges keep priority. Without an aligned room map the old orbit runs unchanged.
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

Settings were chosen on the tuning fights, where the surface was flat. Held-out results use 6 fresh seeds per fight; intervals are 95%, paired bootstrap over the 8 fights:

| Simulated case | Saw HP, main to branch | Change | Landed swings | Saw HP per swing |
| --- | ---: | ---: | ---: | ---: |
| Baseline saws | 168 to 135 | -33 [-61, -7] | +5.1 [2.3, 8.2] | 3.05 to 2.24 |
| Noisier saws | 167 to 148 | -20 [-50, **+13**] | +5.0 [3.2, 6.8] | 3.07 to 2.48 |
| Noisiest saws | 146 to 134 | -12 [-38, **+14**] | +5.0 [2.7, 7.1] | 2.68 to 2.25 |
| Saws mirror off walls | 181 to 155 | -27 [-46, -8] | +6.4 [3.7, 9.5] | 3.38 to 2.58 |
| Estimated launch 20 degrees off | 168 to 143 | -25 [-44, -5] | +3.5 [1.3, 5.7] | 3.05 to 2.44 |
| Estimated launch 45 degrees off | 168 to 137 | -32 [-55, -9] | +4.3 [1.6, 6.6] | 3.05 to 2.29 |
| Estimated launch 0.3 s late | 168 to 129 | -40 [-62, -16] | +3.5 [1.4, 5.8] | 3.05 to 2.19 |
| Every launch missed | 168 to 181 | **+13 [-11, +34]** | +8.0 [5.7, 9.9] | 3.05 to 2.86 |

The wrong-launch cases do about as well as the right one. So the gain does not depend on an accurate launch, and differences between these rows are noise.

Other measures, baseline saws, per held-out fight:

| | main | branch | Change |
| --- | ---: | ---: | ---: |
| All simulated HP | 201 | 168 | -33 [-62, -3] |
| Longest gap between landed swings | 21.8 s | 16.6 s | -5.2 [-8.8, -2.2] |
| Bolt hits | 3.7 | 3.6 | -0.1 [-0.8, +0.5] |
| Lunge hits | 0.8 | 0.7 | -0.1 [-0.3, +0.2] |
| Whip arc hits | 0.1 | 0.2 | +0.1 [0.0, +0.1] |
| Lightning hits | 0.9 | 1.0 | +0.1 [-0.2, +0.4] |
| Dashes | 49.7 | 52.0 | +2.3 [+0.2, +4.7] |

Saw HP per held-out fight, main to branch: 084 220 to 148, 088 15 to 19, 089 a 174 to 201, b 153 to 164, c 150 to 79, d 218 to 196, 093 239 to 158, 094 176 to 116.

On the tuning fights, dropping the orbit without steering left saw HP unchanged (95 to 95) while steering cut it to 60. The saving therefore comes from the estimate, and the extra swings mostly from dropping the orbit.

**One change after the first held-out run.** Review of the diff found that a moving cast was scored as a walk, although casts root him. That was a bug, not a tuning step, and no setting moved. The held-out runs, replays and tests were repeated and every figure above is from the final code, except the tuning-fight comparison in the last paragraph. The first run gave the same baseline result (-33), but +13 [-11, +39] for the noisiest saws, which shows how noisy that row is.

### What got worse
- Three of eight held-out fights lose more saw HP: live088 +4, live089 a +27, live089 b +11.
- A throw whose launch is missed gets no saw protection. 3 of 57 held-out launches were.
- Lightning hits rise by 0.3 a fight [0.1, 0.5] with the noisier saws.
- He spends more time close to her (median distance 317 against 325 units).

### Checks
- `HADES_TEST_RUNTIME=... nice -n 19 python -m pytest -q tests`: 2,163 passed, 23 skipped. `python -m pyflakes scripts agent` and `git diff --check`: clean.
- `tests/test_alecto_saws.py` (11 tests) against origin/main's `heuristic.py`: 5 fail. Two fail on behaviour through `policy.act` (it does not swing while the saw flies away; it stands and swings into a returning one) and one on the saw walk keeping a rooting cast. The other two fail only because main has no cloud to inspect.
- Open-loop replay (`tests/offline_alecto_fan_replay.py`, live084-089): 0 changes in 3,642 Megaera decisions, 4,786 Tisiphone decisions and 35,336 decisions over 257 other room visits. In A_Boss02, 754 of 6,569 change (757 with stall inference on), attack presses go from 358 to 373, and decisions exposed to beam fans stay at 30 (31).
- Branch is from `93513b6`. Merging origin/main `8c1e8b2` conflicts on one import line in `heuristic.py`; keep both imports. With both kept, the merged tree passes: 2,243 tests, 23 skipped, pyflakes clean. The simulation was not repeated on it.
- `policy.act` on live084's fight: median 0.34 ms against 0.22, 99th percentile about 10 ms against 2.

### First live fights
Recorded baseline: 18.4 saw HP per throw, 2.6 saw HP per landed swing, 21.7 landed swings a minute. These thresholds are judgement calls; single fights vary widely.
- **Keep** after at least 5 fights and 30 throws if saw HP per throw is 16 or less and landed swings stay at 21 a minute or more.
- **Revert** if saw HP per throw is 22 or more after 20 throws, if landed swings fall below 18 a minute, or if a fight is lost mainly to saws.
- In between, keep collecting.

### Only a live run can show
- Whether real saws are as predictable as the simulated ones, and whether reversal at walls is general.
- How she reacts to a hero who swings sooner after a throw, and what louts then cost.
- Whether walks end where the simulator puts them.

What would settle the path: more lone-saw positions read from clips, or a read-only mod export of the drawn saw's position when it is on screen (147 suggests where to look). That needs the lead's approval and a live check.
