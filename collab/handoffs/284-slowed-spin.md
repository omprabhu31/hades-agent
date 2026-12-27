# 284: a slowed Shade's spin comes later
Status: DONE (merged; live check open)
Owner: Claude (lead)

## Goal
Dodge the elite shield Shade's spin (258) also when the Shade is slowed.

## Finding
live120's first attempt died in C_Combat11 (depth 29). Four of the six spins there hit (74 HP), after 3 of 32 near him in live117 to live119. He held a
boon of Demeter, whose Chill slows an enemy's clock. `runtime/analysis/284/chain.py`, punches seen from the start of their pose:

| | pose until the punch | punch until the spin |
|---|---|---|
| live114 to live119, 96 punches | 0.54 to 0.58 s in 89, 1.23 s or more in 7 | 0.24 to 0.28 s, once 0.44 (after a pose of 2.03) |
| live120, slowed (3) | 0.83 | 0.38, 0.39, 0.39 |
| live120, not slowed (3) | 0.55, 0.56, 0.56 | 0.27, 0.25, 0.29 |

258 looks for the spin 0.26 s after the punch, and takes no launch after 0.34 s for it. So he dashed too early, and the prediction was over
before the blows came (0.14 and 0.29 s after the slowed launch, not 0.10 and 0.20).

## Change
`agent/policy/heuristic.py`, `_shield_spin_zones`: the drawn length of the punch's wind-up over the usual 0.55 s, between 1.15 and 1.6, stretches the
lunge, the wait for the spin and its blows. When he sees the spin launched, its delay takes over: later than usual means slowed since the
punch, on time means not slowed. Only what is drawn is used (hard rule 5): the pose, its length, the launch in view.

Other enemies' wind-ups can be stretched too (live120: elite Wave-Makers up to 1.43 s instead of 0.80, Tisiphone's beam 0.66 instead of 0.51). Not touched here.

## Tests
`tests/test_shield_spin.py`: a slowed Shade (1, 1.25, 1.45), two decision steps, three places: no blow hits him; main fails 7 of these 18.

## Reviews
Codex and Grok (Cursor), both "merge after fixes" for `e087b062`. Fixed by the lead, tested, not reviewed again:

- **Slowed only after the punch** (Codex 2): a spin launched up to 0.42 s after the punch counts, whatever the wind-up said. All launches of live114 to live120 fit:
  0.24 to 0.29 s, slowed 0.38 to 0.39, and from 0.44 s on it is another lunge (`runtime/analysis/284/late.py`).
- **The slowed punch taken for the spin after a gap of 0.3 s between decisions** (Codex 1, Grok 4): with a boon of Demeter in the tray such a launch is the punch.
- **Tests** (Codex 4): late launch, the gap, the lunge and both blows; five mutations of the change each fail a test.

Not taken:

- The dash on a slowed punch comes at 0.45 s of the pose, too early for it (Grok 1). In Grok's own fight model slowed punches hit 0.00 to 0.19 times a fight and the spin's blows stay few, because the dash already takes him out of reach. He cannot see
  the Chill before the pose has lasted longer than usual.
- A pose of 0.63 to 0.88 s with an ordinary spin after it (Codex 3): none in 102 punches; Chill that ends within these 0.3 s is rare.
- A longer wait between pose and launch (Grok 2), and keeping the pose's pace against an early spin (Grok 3): the launch stays in the observation for seconds, and all sampled delays were exact to 0.02 s.

Grok's model with the fixes (32 seeds; blows a spin, main to branch; `runtime/analysis/284-review-grok/sim.py`): one Shade 0.75 to 0.20 and 0.78 to 0.17 at 1.25 times, 1.57 to 0.27 and 1.97 to 0.14 at 1.5; two Shades
0.77 to 0.19, 0.59 to 0.26, 0.96 to 0.10 and 1.24 to 0.26. Not slowed: the same as main.

## Live check
With 258's: spins with him near that hit (`runtime/analysis/258/spins.py`), those under a Demeter boon counted apart. Ten slowed ones: pass at 2 or fewer; revert
if the unslowed ones get worse than 0.15.
