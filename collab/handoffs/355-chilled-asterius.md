# 355: the dash when Demeter's Chill slows Asterius

Status: DONE, merged 30 December 2026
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
- **Before a pair** this is used only if the hero holds `DemeterWeaponTrait`, whose blows keep the Chill up, and if the reading and his last blow of the sword within 300 units of Asterius are both under 8 s old at the wind-up. A pause of over 8 s between two such blows also drops the reading: the Chill was gone by then. Else the usual time stands, as before.
- **Within a pair**, with any boon of hers: a wind-up still drawn 0.02 s after the swing was due, or a first swing that came late, sets the time of the second. A launch is matched against both pairs at either speed, whatever was guessed. A launch that fits no wind-up (under 0.9 or over 1.25 of the usual time) counts as unslowed.
- A wind-up drawn for over 0.46 s can only be the long one: if the pair was taken for the short one, that is put right at once, not at the launch. This holds without a boon of Demeter too, and is the only thing that does.

**Inputs and hard rule 5:** his drawn pose with its age and his launch (`windup`, `firedAgo`), which a player sees, only while he is in view; a wind-up that already ran when he came into view is not used. The hero's own boons are read from the boon tray. The Chill itself, its stacks and his speed are not in `obs` and are not used, though the frost is drawn on him.

## Verification

**Closed loop** (`runtime/analysis/355/sim5.py`, that of 353 with the swing slowed by each pair's own factor): the merged 353 (c2bd9f68) against 355 with the review's changes. Hits, with the 95% interval of the change a pair (bootstrap over pairs):

| | Pairs | End of the sweep | Front | All hits |
|---|---|---|---|---|
| live133, slowed | 36 | 4 to 2 | 7 to 2 | 11 to 4 (-0.361 to -0.056) |
| live127, live130, slowed (Call only) | 8 | 0 to 0 | 2 to 2 | 2 to 2 |
| The same five visits, not slowed | 44 | 0 to 0 | 3 to 3 | 3 to 3 |
| Eight sessions, no Chill (121, 123 to 126, 128, 131, 132) | 255 | 9 to 9 | 15 to 16 | 24 to 25, one pair differs |
| The same with the strike boon put into the tray | 255 | 9 to 9 | 15 to 15 | 24 to 24, one pair differs |

- Slowed pairs of live133: dashes 35 to 36, sword swings 34 to 32 (-0.194 to +0.056 a pair), casts and specials 7 to 9.
- The one pair (live124, 1670.34) is a long one taken for a short one, with the dash already spent on the short timing. It is now put right 0.28 s before the launch, and he walks another way, into the first swing. In the real fight he was hit there too.
- **The guess before a pair in live133:** "slowed" for 31 pairs, right in all 31, and never for one of the three usual pairs. Before the review it was 32 and 31. With 31 of 31 the share of wrong guesses may still be up to 11% (95%); it would have to be 36% to cost as much as it saves.
- Five slowed pairs were not guessed. In three the wind-up drawn too long showed it: twice only after the dash, both times with a hit, once before it. In two (slowed by 1.08) nothing did. The first text counted these three as guesses (35, 34 right).
- With the guess allowed to the Call too (boon put in): 8 slowed pairs of live127 and live130 2 to 0 hits, their 41 usual ones 3 to 4, with 4 of 10 guesses wrong.
- Input 0.04 s later (39 pairs of live133, before the review's changes): 10 to 5 hits.

**There is no held-out test of the main part.** The rule and 1.13 come from live133, the only session with the boon on the sword. Live127 and live130 have the Call alone. They decided the rule: with the guess used there too, their 8 slowed pairs went from 2 hits to 0, but the 41 others from 3 to 5. So they are no independent test either. What they show is that nothing gets worse.

**Tests:** `tests/test_asterius_swings.py`, 97 passed, 30 of them new. With each of 13 parts of the change undone (`mut.py`, before the review), and each of 16 after it (`mut2.py`, `mut3.py`), at least one fails. With `test_bull_charge`, `test_theseus_spin` and `test_stadium`: 287 passed. The eight other test files that name him: 705 passed. `pyflakes` is clean on the changed files. The full suite was not run (a game may be running).

**Nothing else changes:** 0 of 967 decisions in two fights without him (before the review 0 of 1,718 in four), 0 of 1,695 in live128's C_Boss01 (no boon of hers). In live133's C_Boss01 58 of 3,494 change, none while he is out of the fight.

**Time a decision:** as before (C_Boss01, 99th percentile 1.56 to 1.54 and 1.52 to 1.49 ms).

## Live check, for 353 and 355

The next session would run both changes, so a pass in group 2 shows 353 and 355 together, not 355 alone. Only the timing of the dashes there speaks for 355 by itself.

Sort each pair by the boons in the tray at that moment, and note whether his wind-up was slowed (first launch over 0.86 s after the start of a long one, over 0.38 of a short one).

1. **No boon of Demeter: 353 alone.** The limits of `353-asterius-sweep.md` apply to these pairs only: end of the sweep, 40 pairs in C_MiniBoss01, pass at 4 or fewer, revert at 8 or more; 80 pairs in C_Boss01, 4 and 9. Its guards as well.
2. **`DemeterWeaponTrait`: 355.** 30 slowed pairs, both rooms together, counted by pairs with at least one hit by a swing: pass at 5 or fewer, revert 355 at 9 or more, between them on to 60 pairs (pass at 10, revert at 18). Recorded before 353: 11 of 36 pairs; 353 alone in the model: 9 of 36. At a rate of 0.31 it passes by chance in 7%, at 0.25 (353 alone) in 20%, at the model's 0.11 in 89%. So a pass speaks for both changes, and only weakly for 355.
   - Sooner to see: dashes ordered over 0.17 s before the launch. Recorded 20 of 31, in the model 3 of 29 (the same after the review's changes). More than 8 of 30: the guess doesn't work, look at the readings.
   - The dear mistake: usual pairs taken for slowed. Count them and the hits in them. Take them as a share of the usual pairs seen while he holds that boon (live133: 0 of 3): at 3 of the first 10 look at the readings (break-even is 37%); revert only if hits confirm it, i.e. if those pairs cost more hits than the slowed ones save (0.34 against 0.19 a pair in the model).
3. **Another boon of hers, not that one:** count apart, no limit. Slowed pairs are still dashed too early there, by design.

## Open

- With the Call, or her boon on the special, the cast or the dash, slowed pairs keep the old timing before the first swing.
- With MaximumChillBonusSlow he is slower still (1.18); the policy then reckons 0.04 s short.
- When the Chill sets in or wears off, the first pair is timed wrongly: in live133 five pairs began with the usual timing. In the model one was put right before the dash, two were dashed too early without a hit and two with one or more.
- His charge, his leap's landing and Theseus' attacks keep their usual times. The leap's landing comes 0.765 instead of 0.68 s after its pose.
- The model and the policy share the picture of the slowed sweep, as in 353.
- If the Chill sits on him from another source than his own blows (the Call, with the strike boon in the tray), a pause in the blows drops a right reading.

## Review (Claude, 30 December): merge after fixes

All of it taken:

1. The 8 s counted from the reading, not from the last blow. Now a pause between blows drops it too. That removed the one wrong guess (wind-up at 5458.7) and no right one.
2. A launch was matched at the guessed speed only: a usual first swing at 0.81 s could pass for a slowed second one of the short pair (0.859). Now at either speed. The reviewer's case, out of view from 0.3 s until just after the launch, can't arise as such: `CueView` never tells of a launch made out of view. The test uses the case that can, one slow decision over the same time.
3. A reading out of range left the old pace in use. `_bull_timed` now returns the new value or 1.0.
4. A wind-up too long for the short pair makes it the long one, at the guessed pace.
5. The counts of the guess, above.
6. The live check: hits in wrongly guessed pairs, and that a pass is one of 353 and 355 together.
7. Tests for the reset in a new room, the range and the match at the slowed speed.

## Second review (Antigravity, 30 December): merge after fixes

- Confirmed anew: the factor from the game's data (1.128) and on the record, and that the sweep's turn itself is slowed (ten slowed hits lie 25.1 degrees ahead of the blade at the slowed turn, 19 usual ones 24.5 at the usual). Inputs on screen.
- Taken by the lead (tested, not re-reviewed): the long pose changes a pair only before its first swing has come; the live check by pairs, with a band between its limits and wrong guesses as a share of the usual pairs.
- Item 4 of the first review stays: none of 119 short wind-ups was drawn for longer than 0.46 s, and the one extra hit in 255 pairs comes from where he stood.
- Left: with a boon of hers and a slow decision over a long wind-up, a first launch at 0.834 to 0.887 s can pass for a slowed second one (4 of 320 recorded launches lie there).
