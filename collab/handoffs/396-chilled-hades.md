# 396: Hades slowed by Demeter's Chill
Status: DONE, reviewed by a Claude session and by Codex (merge after fixes, taken); live check open
Owner: Claude (a session, while Codex is out of usage)
## Goal
He answers Hades' blows at the right moment also when Demeter's Chill slows Hades.
## Context
- Lead, `runtime/analysis/396/waits.py LIVE` (time from the drawn wind-up to the launch; live143's first fight without Chill against live141, live142 and live144 with a boon of Demeter): cast 0.51 against 0.57 s, first arc swing 0.66 against 0.74, thrust 0.35 against 0.40, chained spin 0.35 against 0.40 to 0.42, eighteen beams 1.21 against 1.36, spin 0.61 against 0.69. So all about 1.13 times as long, as 355 found for Asterius (`_BULL_CHILLED`). Some waits in the chilled fights are the ordinary ones: the Chill builds up and wears off (8 s).
- `agent/policy/styx.py` knows nothing of it: `_wound_up` takes the ordinary waits (times 0.8 below half of the second bar). Four of the last five fights had a boon of Demeter that chills. In those five fights 943 of 2,266 HP came after dashes pressed early or already spent (395); how much of it is due to the Chill is not known, and with 0.05 to 0.09 s for most blows it may be little.
- Precedent and pattern: `collab/handoffs/355-chilled-asterius.md`, `heuristic.py` (`_bull_pace`, `_chilling_blows`, `_chills`). 395's additions in `styx.py`: `reckoned`, `_BEAM_EARLY`, `_BEAM_LATE`.
- Cuts of the five fights: `runtime/analysis/395/live14{1,2,3,4}.jsonl`; replay and what-ifs there (`replay.py`, `whatif.py`, `review-claude2/hide.py`); offline model `tests/offline_hades_fight.py`.
## Wanted
1. How well his pace can be known from what is drawn: his last wind-ups seen from pose to launch, the hero's boons (HUD), the hero's blows on him. How often would each way be right, by blow, and what does a wrong guess cost each way?
2. Which hits of the five fights would the right pace have changed? Count them (dash too early for the blow, dash in time with the right clock).
3. If it pays, the smallest change: the waits scaled while he is known to be slowed, the other parts (enraged, out of hiding, chained) in the right order. If it does not pay except for the beams, do only the beams. "No change" is valid.
## Rules
Visible information only: the policy reads `obs`, never `info`; no effect flag that is not drawn, no change of the mod, no gate for estimated shots. Nothing outside `D_Boss01` may change, and nothing without a boon of Demeter.
## Scope
`agent/policy/styx.py`, `heuristic.py` only where it hands something to it, tests, this handoff; scripts in `runtime/analysis/396/`.
## Acceptance
Tests that fail without the change; replay over live131 to live144 with the count of changed decisions with and without her boons (none without); a what-if with its assumptions; live marks (base, pass, revert).
## Report

**It pays, for the cast and the melee as well as the beams.** Not merged, not tried live.

### 1. How well his pace can be known
Wind-ups seen from pose to launch, not those out of hiding (their time is that of the fade: 0.81 to 0.86 s with and without Chill). "Slowed" is over 1.065 times the usual time.

| Fight | Her boons | Wind-ups | Slowed | Mean error of the policy's launch, before / after | Off by over 0.04 s, before / after |
|---|---|---:|---:|---:|---:|
| live141 | Call | 34 | 23 | 0.054 / 0.039 s | 23 / 17 |
| live142 | sword | 36 (35 timed) | 27 | 0.070 / 0.020 | 25 / 6 |
| live143 | dash | 43 | 0 | 0.024 / 0.024 | 1 / 1 |
| live144, first | sword, MaximumChillBonusSlow | 37 | 30 | 0.072 / 0.023 | 27 / 5 |
| live144, second | sword, dash, revenge | 60 | 51 | 0.065 / 0.019 | 45 / 10 |

- **His last wind-up**, dropped after 8 s without a blow of the hero's: right in 107 of the 133 wind-ups with the boon on the sword (17 slowed ones taken for usual, 9 usual ones for slowed). Wrong by blow: arc 0 of 11, chained spin 0 of 11, beams 1 of 9, spin 8 of 39, cast 11 of 43, thrust 6 of 20. Taken for usual, as now: 108 of 133 wrong. The blows here are the logged ones; the policy goes by its own swings within 300 units.
- **The boon alone** ("always slowed"): 25 of the 133 wrong the other way, and all 43 of live143. With the Call the pace changes from one wind-up to the next.
- **Counting the blows that land** is a little better (mean error 0.016 against 0.020 s), but `obs` has no such count.
- The factor is 1.13, and 1.2 with MaximumChillBonusSlow, so the reading itself is used (1 below 1.04, at most 1.2) and not a fixed 1.13.
- **A wrong guess** is off by 0.05 (thrust) to 0.16 s (beams) either way. In the model, with a Chill that comes and goes whatever he does, the change still does not cost more (below).

### 2. Hits the right pace would have changed
Hits by his cast and melee in the five fights: 39 (1,107 HP). Both versions replayed on the recorded observations, each believing its own presses; a dash protects from 0.05 to 0.29 s after its order.

- **7 hits, 169 HP, go from bare to covered**, all with the boon on the sword: casts at 2425.34 (live142), 2037.55, 2110.79, 2148.27, 5029.32 and 5133.66 and an arc swing at 2158.02 (live144). The dash was ordered 0.30 to 0.44 s before the hit, now 0.11 to 0.29. None goes from covered to bare.
- That is 169 of the 554 HP of cast and melee in the three fights with that boon, and of the 943 HP that 395 put down to early or spent dashes at most this much.
- Some are narrow: 2110.79 is covered by about 0.00 s, 2148.27 by 0.02 s.
- Beams are not in this count: their dodge is a walk over seconds, which a fixed replay cannot judge.
- The other side: the dash covered the first moment a melee blow can hit in 68 blows of these three fights before and in 61 now (72 blows with a dash of either version). Three of the seven have no dash in the new replay, probably because the recorded hero had already left by the old one; in the other four it comes 0 to 0.04 s before that moment, 0.01 to 0.05 s too late. In live143, unslowed, it is 23 of 26: the timing rule aims for the middle, and slowed blows now get about the same share.

### 3. Change
- `styx.py`: the last wind-up seen to its launch gives his pace. The next one is taken to be as slow only with `DemeterWeaponTrait` in the tray and a swing at him within 8 s; a longer pause drops the reading.
- With any boon of hers: a pose still drawn 0.03 s after the blow was due counts as slowed (1.13), and the gap between the arc's two swings and the beams' burning time follow the pace of their own wind-up. For the beams' time the evidence is thin: a hit 3.38 s after the launch of a slowed cast, against 3.1 s assumed.
- Order: usual wait (chained, all round), times 0.8 enraged, times the pace. Out of hiding nothing is scaled.
- Taken for slowed he may still strike at the usual time: the guards against a dropped stone and a boon's puddles count from the usual time then.
- `heuristic.py` hands over the two boon flags and whether he has just swung. Inputs are his drawn pose, his launch, the boon tray and the hero's own presses; no effect flag, no `info`, no gate for estimated shots touched.

### Verification
All through `353/run hades-396`. Scripts and outputs in `runtime/analysis/396/` (`pace.py`, `guess.py`, `stack.py`, `hits.py`, `replay.py`, `compare.py`, `model.py`, `paired.py`).
- `-m pytest tests/test_styx_fights.py`: 247 passed. With the old `styx.py` (`396/test_base.py`): 19 failed, 228 passed. Three of the 19 fail only because the old class lacks the two flags.
- `-m pytest` on `test_fetch_stones`, `test_hades_helpers`, `test_hades_helpers_first`, `test_last_seen` and `test_call`: 327 passed. `-m pyflakes` on the three files: clean. The full suite was not run (live session).
- Changed decisions, told the live presses: live131 0 of 1,790, live136 0 of 2,122, live138 0 of 2,218, live139 0 of 1,928 (no boon of hers); live134 4 of 1,247 (Call, revenge), live141 9 of 2,508 (Call), live142 65 of 2,045, live143 1 of 1,869 (dash), live144 94 of 4,332. The other sessions from live132 to live140 have no fight with Hades. Time per decision the same (0.40 to 0.53 ms in both).

**What-if** (`tests/offline_hades_fight.py` with his waits, the gap of the arc and the beams' time slowed; 40 paired fights of up to 65 s each, 95% interval over the fights):

| Chill | HP lost a minute, before | Change | Swings landed a minute |
|---|---:|---:|---:|
| 1.3% for each swing landed, up to ten, first bar | 360 | -143 (-179 to -106) | +1.1 (-2.3 to 4.4) |
| The same, second bar | 703 | -249 (-320 to -176) | +0.9 (-1.4 to 3.2) |
| 8 s on, 8 s off whatever he does, second bar | 641 | -89 (-184 to +23) | +0.2 (-2.7 to 3.2) |

Assumed: flights, lunges, the strike after the spin's launch and the hero are not slowed; no urns, shades, boons' effects or Calls. The model loses several times as much health as the recorded fights, and it shares the policy's picture of the slowed blows, so only the direction carries over. The recorded hits (about 56 HP a fight with that boon) are the safer size.

### Proposed live marks
Only fights with `DemeterWeaponTrait`, wind-ups in view and not out of hiding. Judge after 130 of them (about three fights).
- **Early dashes:** hits by his cast or melee with the last dash ordered 0.30 to 0.44 s before. Base 9 in 133 wind-ups (`hits.py`, without the ring of the rubble). Pass at 3 or fewer, revert at 9 or more, between them go on to 260 (pass at 7, revert at 18).
- **Clock:** mean error of the launch, base 0.065 to 0.072 s. Pass under 0.03; over 0.045 look at the readings.
- **Late dashes** (the cost to watch): cast or melee hits with the dash ordered under 0.05 s before the hit. None in these three fights; at 4 or more look, and revert if they cost more HP than the early ones save.
- Without a boon of hers nothing may change.

- Compare raw times, not rounded ones; count hits without any dash too, and the damage by his beams on its own.

### Open
- The first wind-up after the Chill sets in or wears off is timed wrongly, as in 355. With the Call, the dash or the revenge boon only the pose still drawn tells, mostly too late for a dash.
- A swing near him that misses counts as a blow.
- `HadesBidentStrikeCombo` is scaled by the same guess but was not measured apart.

### After the first review (lead)

The first review (a Claude session) said merge after fixes. Taken:

- **A reading is kept 8 s at most**, however often he swings near Hades: a swing may miss, or fall while nothing can hurt him (the refill). And the first swing after a pause no longer wipes a reading just made.
- **A look between the end of the pose and the listed launch** no longer loses the launch: up to 0.15 s after the blow was due it still corrects the time and gives the pace. Only with a boon of hers.
- **Beams whose launch is seen later** (395) give the pace too.
- **No reading** over 1.23 times the usual time (1.25 is an ordinary blow taken for an enraged one) nor from waits under 0.2 s.
- Seven new test cases, 254 in the file.

| Fights with the boon on the sword | Mean error of the launch: old clock, first version, now | Off by over 0.04 s |
|---|---|---|
| live142 | 0.070, 0.020, 0.019 s | 25, 6, 6 of 35 |
| live144, first | 0.072, 0.023, 0.017 | 27, 5, 4 of 37 |
| live144, second | 0.065, 0.019, 0.015 | 45, 10, 6 of 60 |

Hits that go from bare to covered: **5, 119 HP** (the cast at 2037.55 no longer; the sixth, 25 HP at 2110.79, had its dash 0.2937 s before, which rounding had put inside the 0.29 s), none the other way. The dash is on time for 60 of 72 melee blows (68 with the old clock); the review counted two real losses among the late ones, because the arc's first swing hits 0.08 to 0.12 s after its launch, not at once. Changed decisions: none in live131, live136, live138, live139 (no boon of hers), 6 in live134, 28 in live141, 68 in live142, 2 in live143, 100 in live144. The what-if was not run again.

### After the second review (Codex)

Replayed after that: live131 (no boon of hers) 0 of 1,790 decisions changed against the version before, live144 1 of 4,332. Codex: merge after fixes. Taken by the lead: beams taken for slowed that left at the usual time are corrected also when their launch is listed only after the reckoned one (puddles more than 0.1 s before the usual time still are not); a launch seen a look late also gives the direction of a cast, spin or first swing; a blow begun with the second bar at 0.50 gives no pace, because nobody can tell on which side of the half it was; the count of covered hits above. Four new test cases. A guess that is wrong costs 46 ms for the thrust and the chained spin, 65 for the cast, 78 for the spin and 85 for the first swing, either way.
