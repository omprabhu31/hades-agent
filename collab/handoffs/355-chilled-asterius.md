# 355: the dash when Demeter's Chill slows Asterius

Status: DONE, for review (not merged)
Owner: a Claude session (follows 353; analysis in `runtime/analysis/355/` and `runtime/analysis/353/notes.md`)

## Goal

The hero's dash is on time when Asterius is slowed by Chill.

## Context

- Found in the held-out test of 353: in live133 the hero held Demeter's boons, Asterius' long wind-up took 0.91 s instead of 0.81, and every hit left to the new policy was in such a pair. It dashed about 0.1 s early, so the protection ended before the sweep did.
- **What Chill does** (game data and `runtime/analysis/353/held/factor.py`, `lunge.py`): a stack is 0.96 of his speed, up to 10 stacks, 8 s, renewed by each blow. An ordinary enemy takes up to 1.5 times as long, Asterius only 1.13 times, 1.18 with MaximumChillBonusSlow (live130).
- **All of it slows alike.** Wind-ups 0.81 to 0.91 and 0.355 to 0.40 s, launch to launch 0.507 to 0.575 and 0.405 to 0.47 s. The swing too, which 353 had only assumed: his lunge has gone 90 instead of 100 units after 0.1 s and 130 instead of 142 after 0.15 s (41 slowed pairs, 102 usual ones), and the last hits come 0.213 to 0.236 s after the launch, never over 0.215 s in the usual pairs.
- **How stable it is.** With the boon on each blow of the sword (live133) it rises over the first combos, then stays at 1.13; for one pair it fell to 1.0. With the Call alone (live127, live130) it comes and goes: of the pairs after a slowed wind-up about half were slowed no more.
- **A wrong guess is dear.** Told "slowed" before each of 255 usual pairs, the policy takes 110 hits instead of 24 (+0.34 a pair). A right guess saves 0.19 a pair.

## Change

- `bull_sweep.Swings` takes `slow`: the sweep turns, lunges and lasts accordingly.
- `heuristic.py`: his last wind-up seen from its start to its launch (a leap's take-off, 0.405 s, or a first swing) tells whether he is slowed. One reading is good to 0.04 only, so it counts as 1.13 or as 1.0, whichever is nearer.
- **Before a pair** this is used only if the hero holds `DemeterWeaponTrait`, whose blows keep the Chill up, and if the reading is under 8 s old. Else the usual time stands, as before.
- **Within a pair**, with any boon of hers: a wind-up still drawn 0.02 s after the swing was due, or a first swing that came late, sets the time of the second.
- Without a boon of Demeter nothing changes.

**Inputs and hard rule 5:** his drawn pose with its age and his launch (`windup`, `firedAgo`), which a player sees, only while he is in view; a wind-up that already ran when he came into view is not used. The hero's own boons are read from the boon tray. The Chill itself, its stacks and his speed are not in `obs` and are not used, though the frost is drawn on him.

## Verification

**Closed loop** (`runtime/analysis/355/sim3.py`, that of 353 with the swing slowed by each pair's own factor): the merged 353 (c2bd9f68) against 355. Hits, with the 95% interval of the change a pair (bootstrap over pairs):

| | Pairs | End of the sweep | Front | All hits |
|---|---|---|---|---|
| live133, slowed | 36 | 4 to 2 | 7 to 2 | 11 to 4 (-0.361 to -0.056) |
| live127, live130, slowed (Call only) | 8 | 0 to 0 | 2 to 2 | 2 to 2 |
| The same five visits, not slowed | 44 | 0 to 0 | 3 to 3 | 3 to 3 |
| Eight sessions, no Chill (121, 123 to 126, 128, 131, 132) | 255 | 9 to 9 | 15 to 15 | 24 to 24, no pair differs |

- Slowed pairs of live133: dashes 35 to 36, sword swings 34 to 32 (-0.194 to +0.056 a pair), casts and specials 7 to 9.
- The guess before a pair in live133: "slowed" for 35 pairs, right in 34. Two slowed pairs were missed.
- Input 0.04 s later (39 pairs of live133): 10 to 5 hits.

**There is no held-out test of the main part.** The rule and 1.13 come from live133, the only session with the boon on the sword. Live127 and live130 have the Call alone. They decided the rule: with the guess used there too, their 8 slowed pairs went from 2 hits to 0, but the 41 others from 3 to 5. So they are no independent test either. What they show is that nothing gets worse.

**Tests:** `tests/test_asterius_swings.py`, 86 passed, 19 of them new: eight chilled pairs of live133 played out, what a wind-up tells and when it doesn't, the second swing. With each of 13 parts of the change undone at least one fails (`mut.py`). The other 12 files that name him or his rules: 1,071 passed. `pyflakes` is clean on the changed files. The full suite was not run (a game may be running).

**Nothing else changes:** 0 of 1,718 decisions in four fights without him, 0 of 1,695 in live128's C_Boss01 (no boon of hers). In live133's C_Boss01 61 of 3,494 change, none while he is out of the fight.

**Time a decision:** as before (C_Boss01, 99th percentile 1.56 to 1.61 and 1.52 to 1.51 ms).

## Live check, for 353 and 355

Sort each pair by the boons in the tray at that moment, and note whether his wind-up was slowed (first launch over 0.86 s after the start of a long one, over 0.38 of a short one).

1. **No boon of Demeter: 353 alone.** The limits of `353-asterius-sweep.md` apply to these pairs only: end of the sweep, 40 pairs in C_MiniBoss01, pass at 4 or fewer, revert at 8 or more; 80 pairs in C_Boss01, 4 and 9. Its guards as well.
2. **`DemeterWeaponTrait`: 355.** 30 slowed pairs, both rooms together, all hits by the swings: pass at 5 or fewer, revert 355 at 9 or more. Recorded 12 in 36 before 353; unchanged play passes 4% of the time, the model's rate of 0.11 passes 90%.
   - Sooner to see: dashes ordered over 0.17 s before the launch. Recorded 20 of 31, in the model now 3 of 29. More than 8 of 30: the guess doesn't work, look at the readings.
   - The dear mistake: usual pairs taken for slowed. Revert at 4 or more in the first 30 pairs of this group (1 of 35 in live133).
3. **Another boon of hers, not that one:** count apart, no limit. Slowed pairs are still dashed too early there, by design.

## Open

- With the Call, or her boon on the special, the cast or the dash, slowed pairs keep the old timing before the first swing.
- With MaximumChillBonusSlow he is slower still (1.18); the policy then reckons 0.04 s short.
- When the Chill sets in or wears off, the first pair is timed wrongly: twice too early and once too late in live133, without a hit in the model.
- His charge, his leap's landing and Theseus' attacks keep their usual times. The leap's landing comes 0.765 instead of 0.68 s after its pose.
- The model and the policy share the picture of the slowed sweep, as in 353.
