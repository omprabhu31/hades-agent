# 347: Theseus' spin with Demeter as his god
Status: DONE, merged 30 December 2026
Owner: Claude

## Goal
Far fewer hits by Theseus' spin when Demeter chills the hero, with no change of behaviour in any other fight.

## Context
- live132, second fight (29 December), and live123: his god was Demeter. 16 of these 23 spins hit, against none of 23 in live132's first fight. The other recorded fights (live118 to live127) have other gods.
- 326 (`collab/handoffs/326-theseus-spin.md`): strikes 0.2 and 0.4 s after the launch; the planner reckons with a dash of 300 units.
- `ZagreusDemeterSpeedPenalty` in `EnemyProjectiles.sjson`: speed and dash at 0.30 for 1.0 s (the novas of the spin and the thrown spear), dash at 0.15 for 2.2 s (`TheseusDemeterBolt`).

### What the logs show
1. **The launch itself chills him, at any distance.** In 23 of 23 spins the nova takes 1 HP within 0.01 s of the launch, from 126 to 707 units away. The strike comes after it. Every dash for the first strike (ordered 0.01 to 0.18 s after the launch) is therefore a chilled one.
2. **That dash is short: 50 to 99 units (22 spins) against 279 to 315 in the spins before Demeter appears** (from 0.03 to 0.25 s after the order).
3. **Being slow before the launch is not the main cause.** 13 of the 23 times he came to the launch at full speed, and 10 of those 13 hit. The other 10 times he was still slow, and 6 hit. That cold came from the nova of the spin before (it goes on striking about every 0.25 s for 2 s), twice from the thrown spear's nova, once from a passive mark.
4. **The cold lasts 1.0 to 1.2 s, and a dash ends it.** Walking speed: median about 168 units/s without a dash since the last cold hit, mostly about 570 with one.
5. **The dash's protection is as long as ever.** Over 230 strikes with him in reach (all ten sessions): ordered 0.03 to 0.255 s before the strike, no hit; from 0.259 s on nearly all hit. Chilled or not makes no difference.
6. **It keeps the cold off too.** Of the 145 hits by his Demeter attacks in the two fights none came 0.05 to 0.25 s after the order of a dash.

One dash covers both strikes only if ordered 0.146 to 0.169 s after the launch. Decisions are about 0.106 s apart: 44 of 223 spins had one in that window. Not used.

## Change
(First version. What the review changed, and the numbers that count now, are under "First review".)

When Theseus' god is known to be Demeter, the hero dashes **through the launch** (ordered 0.04 to 0.15 s before the expected one) instead of after it: the dash goes its full length, he is not chilled, and he runs on at full speed. Only if that leads out of both strikes, whether or not Theseus stops at him, with the walls. Otherwise all is as before.

- `agent/policy/theseus_spin.py`: `Chill` (is it Demeter, is he chilled now), `through` (the best dash through the launch), `through_walk` (the walk before it).
- `agent/policy/heuristic.py`: `dash_through_launch` in `_evade_ranged`; `spin_walk` goes for such a dash if one can be had; `Chill` is fed in `_stadium_threats`.
- Not while Asterius' swing or charge is due, a shot lane or lightning is drawn, the Wrath runs, he stands in any other zone, or the wind-up was first seen late.
- **Hard rule 5:** Demeter is told by the HUD alone: 1 to 3 health lost within 0.2 s after a launch, unless it fits poison (one small loss a second). His cold: small losses on the HUD and his own dashes. Nothing from `info`, no effect flag, no change of the mod.
- Tried and left out: planning the walk and the later dash of a chilled hero with his real speed. Over seven settings of the model 77 hits with it, 75 without.

## Verification
(Of the first version.)

Scripts and logs in `runtime/analysis/347/` (not committed).

**Closed-loop model** (`sim.py`: 326's, with the cold as measured above). With the old policy it hits as often as the record (16 of 23 each), but the same outcome in only 15 of the 23 spins: take the size as rough.

| 23 Demeter spins | real | old | new |
|---|---|---|---|
| spins with a hit | 16 | 16 | 9 |
| chilled at the launch | 23 | 23 | 15 |

- The dash through the launch is made in 8 spins. All 8 hit in the record, 7 in the model with the old policy, none with the new. The other 15 play as before.
- Old against new with other settings: order to effect 0.06 s 12 to 9, 0.08 s 17 to 12; the lunge stops at the hero 21 to 14; walk 575 units/s 16 to 9.
- **Whole fights, old and new code on the same looks** (`fights.py`): 20,595 decisions in the eight sessions without Demeter, 0 differ. live123: 8 of 1,288; live132: 11 of 3,457, all in a spin with Demeter known.
- She is known from the first of the nine spins in live123, and from the second of the fourteen in live132 (at the first the policy did not follow the launch).
- Tests: nine new cases in `tests/test_theseus_spin.py`, all of which fail on the old code (most because the new parts are missing there). With one part undone at a time (the clearance asked for, the recognition of Demeter, the time of the launch, the short dash of a chilled hero) one or two fail each time. `pytest` of that file: 70 passed; of the Asterius, charge, spear, Wrath and shield files: 268 passed. `pyflakes` on the changed files: clean. The full suite was not run.
- Time of a decision in these spins: median 0.19 ms for both, p99 1.04 ms old and 1.26 ms new (1,624 decisions each; a game was running).

## Live check
Only fights with Demeter count (2 of the 12 recorded fights that showed a god), so this may take many sessions. `collect.py`, `dash.py` and `order.py` list the spins.
- **The dash itself, first.** For each dash through a launch count separately: cold at the launch (0 to 0.05 s), cold at the second tick (0.2 to 0.3 s), a blow. Revert if 3 or more of the first 6 are chilled at the launch or hit. Cold at the second tick alone is no fault, it is planned for; if none of the first 6 shows it, take `TICK` out again (the dash can then be used more often).
- **Hits:** base 16 of 23 (0.70). After 20 spins with Demeter known: pass at 9 or fewer, revert at 14 or more, between them go on. At the old rate it passes by chance in 2%; at the model's 0.48 it passes in 48% and is reverted in 4%.
- In any other fight a dash chosen for the launch (`_launch_dash` set) is a fault: revert. Other dashes near a launch, such as from Asterius, do not count.

## Open
- That a dash keeps the launch's cold off is inferred from the other cold hits (point 6). No recorded dash was in progress at a launch.
- 11 spins still hit in the model, mostly where he is already chilled near Theseus. No way out was found for these.
- The launch comes 0.49 s after the wind-up began, in about one of ten 0.61 s. The dash then covers it, but for the first 0.02 s of its window.
- Asterius and the spear do not react in the model. The dash is not used after it for 0.85 s, so another attack in that time meets him without one.
- In the model each spin starts from the recorded state: that he comes to the next spin less often chilled is not counted.
- The frost on the hero is drawn, but not exported by the mod. Exporting it would tell the cold directly. Proposal only.

## First review (a fresh Claude session, 29 December): fix first; worked in
`integration` (339, 341, 342, 344, 345) is merged into the branch.

1. **The nova's tick 0.25 s after the launch.** The dash's cover is over by then. `through` now plans with the cold walk from there on, and the model has the tick (`NOVA=0` leaves it out). Whether it strikes that early is not known: in all 23 recorded spins a dash covered 0.25 s, and at 0.5 s, uncovered, it took health in 2 of 23. With the tick planned, the clearance asked for (`OUT`) is 0.90 instead of 0.96: `through` counts on the worst of all cases, and a blow costs no more than after the ordinary dash. The result is flat from 0.80 to 0.93 (118 to 128 hits over the ten settings below, 136 at 0.96, 164 with the old policy). It was chosen on the same 23 spins, there are no others.
2. **Weapon held back** for 0.25 s after this dash (`_launch_dash`, `_dash_through`).
3. **False recognition.** `known` is taken back when a launch he sees costs nothing, with the health bar drawn, a look before it and no dash covering it. A blow or a heal in that time tells nothing. It is also forgotten after 5 s without a look (another fight in the same room). The reviewer's three cases can still be taken for Demeter at first, and are taken back at the next such launch. In the ten recorded sessions she is known in live123 and live132 only, and never taken back there.
4. **One condition** (`through_launch_open`) for the walk and the dash.
5. **Window kept at 0.04 to 0.15 s, the claim corrected.** With 0.13 the model has 134 hits instead of 124. A launch at 0.61 s is left uncovered by a dash ordered in the first 0.02 s of the window.
6. **345's check** is used without Theseus' own spin (`spin=False`): over the 20 looks in the model it refuses 47 of 160 headings, with the spin 159.
7. **Tests:** 27 mutations (`mut3.py`, the reviewer's and more), all found.

### The model now
Spins with a hit, of 23. The tick makes no difference to these counts, with or without it they are the same.

| Setting | old | new | dashes through the launch (hit) |
|---|---|---|---|
| 0.04 s from order to effect | 16 | 11 | 6 (0) |
| 0.06 s | 12 | 9 | 6 (0) |
| 0.08 s | 17 | 15 | 4 (1) |
| the lunge stops at the hero | 21 | 16 | 6 (0) |
| he walks 575 units/s | 16 | 11 | 6 (0) |

So 2 to 5 spins of 23 are saved, not 7 as the first version claimed. The first version, judged with the tick, had 12, 10, 15, 17 and 11, with 1 to 3 of its dashes hit.

### Checks
- Whole fights against `integration`, same looks: 0 of 20,595 decisions differ in the eight sessions without Demeter; live123 6 of 1,288, live132 8 of 3,457, all in a spin with Demeter known.
- `tests/test_theseus_spin.py`: 88 passed. Asterius, charge, spear, Wrath, shield, marks and stadium files: 328 passed. `pyflakes` on the changed files: clean. The full suite was not run (a game was running).
- Time of a decision in these spins: median 0.20 ms for both, p99 0.79 ms old and 1.25 ms new.

## Second review (Claude, 30 December): merge

- His runs: 11 of 23 spins hit in the model at 0.04 s (16 with the old policy), 15 at 0.08 s (17); 0 of 1,193 decisions of live120 differ. All inputs are on screen.
- Worked in by the lead: Demeter was taken back when the launch was only reckoned from the wind-up (Theseus out of the picture) or came under a Call's shield. Now only a launch that was seen, unshielded, can take her back. Tests for this, for the 0.9, for the 0.27 s a dash covers and for the look before the launch; six mutations of these all fail a test. `tests/test_theseus_spin.py`: 95 passed. The model's numbers stayed at 11 and 15 of 23.
- Open: a wrong recognition stays while he dashes through every launch (small harm); he may dash while Asterius winds up a charge that is not due yet; the dash does not heed the gods' ground marks, which the policy does not receive yet (needed in `allowed()` before those kinds are opened).
- The margin at 0.9 is thin: strikes hit at 410 and 417 and missed from 444 on, and 0.9 means 423.
- Not checked: whether a dash keeps the launch's cold off, which only live dashes can show.

## Late review of the first version (Codex, of `b5fc56ee`, arrived 30 December after the merge)
Its verdict was "fix first". Read against the merged code by the lead, nothing run; no code changed.
1. *A launch only reckoned can make Demeter known.* Still so at first, if a small loss falls within 0.2 s after it. A launch seen, unshielded and without a dash over it, that costs nothing takes it back, as does another visit or 5 s without a look. Small harm, left.
2. *A dash ordered at the start of its window misses a launch at 0.62 s.* Known, see point 5 of the first review: a shorter window had more hits in the model (134 against 124).
3. *Attacks that fall due while the dash recharges.* Partly answered: the dash is refused if it leads into the pair's attacks as 345 checks them, or into another zone or mark. An Asterius charge not due yet is still not looked at (Open).
