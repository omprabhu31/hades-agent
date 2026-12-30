# 353: the end of Asterius' axe sweep

Status: DONE, merged 30 December 2026
Owner: a Claude session (analysis `runtime/analysis/352/report.md`, then this change)

## Goal

The hero is no longer hit by the end of Asterius' axe sweeps, in C_MiniBoss01 and in C_Boss01.

## Context

- Asterius alone cost 995 HP in 11 visits (live121 to live133), 733 of it by his pairs of swings. 29 of the 44 swing hits (473 HP) came 0.14 to 0.21 s after the launch, from behind him. In C_Boss01: 26 hits, 405 HP in 16 fights.
- A swing is a wedge 350 long that turns 210 degrees in 0.21 s (game data). The first goes from 80 degrees on his left to 130 on his right, the second the other way. 227 took all the ground behind him for safe, so the dash landed on the bad side in 22 of 65 cases, as chance has it.
- His drawn facing is the swing's own from 0.3 s before the launch on (365 of 365 first and fourth swings).

## Change

First commit:

- `agent/policy/bull_sweep.py` (new) reckons the wedge, his lunge, a dash and a walk of the hero. Walls come from the room map, where the policy has it aligned, and stop both. No walk leads into his body or nearer to it.
- **The dash** (when it is ordered is as before): of the headings the ordinary checks allow, the one that both swings miss, counting the best walk after the landing. A heading that no walk can follow up is not taken. Of equal ones, the landing nearest to him.
- **The walk:** from the dash's order on, and after any first launch, he walks out of what is left of the pair, counting the rest of the dash and its protection. Until now he walked out of a circle, or stood and fought in the second sweep's way.
- `_BullSweep`, a zone of the places where the pair would still meet him, keeps other walks, swings and dashes out (also 345's `_dash_off_the_pair`).
- With any other attack on him, a shot's lane or lightning, or if no heading helps, the old choice stands. A dash of this rule lands clear of everything else drawn.
- Hard rule 5: his drawn pose, facing, place and launch, only while he is in view. Out of view he is reckoned on from where he was last seen.

Second commit, to be taken back alone if need be: in C_MiniBoss01 a gap in view of up to 0.34 s (before: 0.3; 0.4 until the second review) hides no leap, because the wind-up's own pose is drawn for 0.354 s or longer. In C_Boss01 it stays 0.6 (341).

## Verification

**Closed loop** (`runtime/analysis/353/sim.py`): the policy itself over the recorded pairs, with walls and his body, old (c98643e3) against new, by the same script. One pair of live131 in C_Boss01 could not be set up and is left out. The runs end 0.45 s after the second launch. First commit only; hits a pair, with the 95% interval of the change (bootstrap over pairs):

| | C_MiniBoss01, 124 pairs | C_Boss01, 237 pairs |
|---|---|---|
| End of the sweep | 0.210 to 0.032 (-0.250 to -0.105) | 0.152 to 0.021 (-0.177 to -0.084) |
| Front of the sweep | 0.081 to 0.065 (-0.056 to +0.024) | 0.089 to 0.072 (-0.046 to +0.013) |
| Dashes | 0.98 to 1.00 | 1.02 to 1.02 |
| Sword swings within 260 of him | 0.86 to 0.78 (-0.20 to +0.03) | 0.52 to 0.47 (-0.12 to +0.02) |
| Casts and specials | 0.65 to 0.32 (-0.49 to -0.20) | 0.33 to 0.19 (-0.22 to -0.06) |
| Steps in another drawn attack | 0.02 to 0 | 0.91 to 0.95 (-0.03 to +0.09) |

Hits by the end of the sweep, old to new, by session:

| Room | 121 | 123 | 124 | 125 | 126 | 127 | 128 | 130 | 131 | 132 | 133 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C_MiniBoss01 | 6 to 1 | 1 to 0 | 0 to 0 | 3 to 0 | - | 5 to 1 | 2 to 0 | - | 1 to 0 | 8 to 1 | 0 to 1 |
| C_Boss01 | 2 to 0 | 5 to 0 | 1 to 0 | 3 to 1 | 1 to 0 | 6 to 1 | 4 to 0 | 3 to 0 | 7 to 2 | 4 to 1 | - |

- **The model against the record** (old policy): end of the sweep 26 hits, recorded 29, in C_MiniBoss01; 36, recorded 26, in C_Boss01.
- **In HP** (at the recorded pairs a visit and HP a hit): about 33 a visit in C_MiniBoss01 (19 to 46). In C_Boss01, scaled down to the record, about 22 a fight (14 to 30).
- **Input 0.04 s later:** 0.234 to 0.056 and 0.169 to 0.034, but in C_Boss01 the steps in another drawn attack rise by 0.07 (+0.01 to +0.14). **A wider hero (35 for 20):** 0.282 to 0.056 and 0.177 to 0.021.
- **Lost blows:** followed to 1.5 s after the second launch, the sword swings are back (-0.02 and -0.09 a pair, both intervals span 0). The casts are not: -0.41 and -0.16. That would be up to 5 of his 23 casts and specials a visit in C_MiniBoss01. The model uses the recorded ammunition, so it can't tell a cast delayed from one lost.
- **The walk is needed:** with it switched off, 14 hits by the end of the sweep in C_MiniBoss01 instead of 4.
- **The one constant with a choice** (`ENOUGH`, room to the wedge), over both rooms: 20, 40, 60 give 0.038, 0.024, 0.024 on live121, 124, 127, 130, 132 and 0.060, 0.027, 0.013 on the others. 60 costs more swings (0.50 against 0.57 a pair on the first group), so 40, the value it had from the start, stays. The old policy has 0.166 and 0.180. The other numbers are the game's or measured over all sessions, so only this one was held out.
- **Second commit:** in the same loop nothing at the end of the sweep, two front hits less in 124 pairs (-0.040 to 0). Replay along his recorded way (352): pairs misread 5 to 3 of 127, no long one taken for a short one.

**Tests:** `tests/test_asterius_swings.py`, 57 passed. 20 recorded pairs played out against the policy, with the wedge reckoned apart from its code; all 20 fail on c98643e3, 5 of them fail without the walk. New too: out of view, walls, his body, the straight way behind him. Changed: the dash beside him must now miss both swings instead of leading through him. The other 12 files that name him or his rules (among them `test_theseus_spin`, `test_theseus_marks`, `test_stadium`, `test_bull_charge`): 1,071 passed. The full suite was not run (a game was running). `pyflakes` is clean on the changed files.

**Nothing else changes:** 0 of 4,710 decisions in six fights without him (live123 C_MiniBoss02, live125 B_Boss01, live126 D_Mini08, live127 D_Combat03, live128 B_Combat10 and D_Boss01), and 0 of 1,151 in C_Boss01 while he is not there. Replayed with the first commit; the second only touches the gap limit in C_MiniBoss01.

**Time a decision** (processor time): over two whole fights in C_Boss01 the median is as before (0.20 and 0.21 ms), but the 99th percentile rises from 1.29 to 1.40 and from 1.25 to 1.58 ms. In the other rooms there is only noise.

## Live check

Hits by the end of the sweep: 0.135 s or more after the launch (`runtime/analysis/352/side.py`).

- **C_MiniBoss01, 40 pairs** (three to four visits): pass at 4 or fewer, revert at 8 or more (base 29 in 124; unchanged play passes 3% of the time).
- **C_Boss01, 80 pairs** (about five fights): pass at 4 or fewer, revert at 9 or more (base 26 in 241; unchanged play passes 7% of the time).
- Between the two bars, go on to twice as many pairs.
- Guards: hits by the front not above the base (15 in 124 and 42 in 241 pairs); won fights in C_MiniBoss01 not over 10% longer than the median of 89 s; casts while Asterius lives (base 18.5 and 21.7 a visit) not under 14 and 17.
- In C_Boss01 look at each hit by Theseus within 0.5 s of a dash or walk of this rule.
- Second commit, 30 short pairs: none misread after a gap of 0.34 s or less; take it back at one long pair taken for a short one after such a gap.

## Open

- **A weapon holds up the dash.** Ordered up to 0.46 s before it, 14 of 74 dashes before a first or fourth swing started late (under 60 units after 0.12 s); with a longer pause 0 of 199. All were in the pair's rooms, live121 to live133. It cost 54 HP in live133 (three hits, 0.02 to 0.05 s after the launch) and 18 in C_Boss01 (live132). `_BULL_FIGHTS` is 0.4; 0.5 would avoid it at the price of some swings. Details: `runtime/analysis/352/weapon.py`, `last.py`. The model here has no such delay.
- The policy and the model share the same picture of the wedge and the lunge. It explains 40 of 49 recorded hits in C_MiniBoss01 and 54 of 68 in C_Boss01, but it is not independent evidence.
- What is left in the model: 4 and 5 hits by the end of the sweep, all by the second swing; at the end of the run the hero stands 234 to 366 units from him.
- The front of the swings (657 HP in 16 fights of C_Boss01) is hardly touched: often no dash was ready.
- The casts, see above. If the live check shows them lost, let him cast first where the walk still suffices afterwards.

## Review of the code (Claude, 30 December): merge after fixes

- No fault in behaviour. 24 of its 44 mutants survived the tests, among them the guards that keep other attacks, shots, walls and a running dash in the plan. The lead added ten tests; the mutants of those guards now fail. What survives is mostly tuning (`SETTLED` 0.6, `LATE` 0, `_WAIT` 0) and a wall that stops his lunge.
- Fixed by the lead: a dash ordered before the second swing now counts its own protection from that swing (his case: no dash found in 19 of 144 places at 0.10 s, in 52 of 157 at 0.05 s).
- **Before the marks of any god are opened:** the marks rule gives way while `_bull_near` or a dodge is on, which now holds behind Asterius too, and the plan does not know the marks. In 220 synthetic pairs with a mark near him 135 strikes hit instead of 34. Handed to 354.
- 16 of 222 recorded dashes of the plan fail `_dash_off_the_pair`, 18 of 216 before. Not changed.
- His reckoning of the lost casts: a fight about 7% longer, some 6 HP against the 33 gained (inference).

## Held out: live133 (after the constants were set)

Visits 2 and 3 of C_MiniBoss01 and the fight in C_Boss01, 51 pairs, old to new: hits by the end of the sweep 14 to 3, by the front 5 to 7, dashes 51 to 51, sword swings 39 to 45, casts and specials 30 to 7. In 36 of the 39 pairs of the last two he was slowed by the hero's Demeter boons: the long wind-up takes 0.91 s instead of 0.81, both policies dash 0.1 s too early, and all ten hits that are left fall there (355). Read the live check for pairs with and without Demeter's boons apart.

## Review of the claim (Antigravity, 30 December): merge after fixes

- Directions, angles, reach, timing and the y axis derived anew from the game's data and confirmed on the record; inputs on screen; all tables reproduced.
- With the true sweep different from the policy's picture, hits by its end in the 124 pairs of C_MiniBoss01 (26 with the old policy in the unchanged model, 4 now): end 15 degrees farther 12, nearer 4; reach 40 longer 8; axis 10 degrees off 6 and 10; 0.05 s later 11, earlier 6. But 0.05 s earlier the front hits 24 times instead of 6.
- Fixed by the lead: the limit of 0.4 s was too long, as his pose changes to the flight's from 0.354 s on (in 70% of 322 leaps before 0.40 s). It is 0.34 now. Both pairs that the change was for followed a gap of 0.32 s and are still read rightly (replay of live121: 2 misread pairs to 1, live133: 1 to 0).
- Left: the hero is taken as 20 units wide, his box in the game's data is 48 by 24 to each side. In the model that gives 7 hits instead of 4 and in front 7 instead of 6. Chill is 355's.
