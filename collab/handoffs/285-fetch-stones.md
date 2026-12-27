# 285: he picks up his own stones in a fight
Status: DONE (merged; live check open)
Owner: Codex (implementation); Claude (lead) reviews with a second agent

## Goal
More damage in long fights, bosses first, by getting his cast stones (Bloodstones, `AmmoPack`) back sooner, without being hit more often.

## Finding
Nothing in the policy goes for a stone on the floor during a fight; he gets one back only when he happens to walk over it (`runtime/analysis/285/`):

- He picks one up by contact, within about 100 units (397 pickups of live119: 10 to 132, median 66). Left alone it comes back after 25 s.
- Share of the fight without a stone in hand, and of that with one of his on the floor in the picture (`packs.py`): Hades 0.76 and 0.65, Theseus and Asterius 0.79 and 0.66
  (live119), 0.69 and 0.48 (live118), the Furies 0.73 to 0.82 and 0.50 to 0.63, the Hydra 0.69 to 0.72 and 0.48 to 0.56, ordinary rooms of Elysium 0.64 to 0.67 and 0.48 to 0.61,
  Asphodel 0.52 to 0.68 and 0.38 to 0.58, Tartarus 0.21 to 0.29 and 0.16 to 0.23.
- Worth of a cast against a swing (`worth.py`, live116 to live119): with Dionysus' cast (Trippy Shot) 116 to 528 a cast against 38 to 134 a swing, with many Poms more; Zeus 45 to 282, mostly about 100 to 150, against 34 to 170;
  Aphrodite 33 to 131 against 61 to 206; no cast boon 41 to 76 against 48 to 98. A swing takes 0.53 s, a cast roots him for 0.4 to 0.6 s.
- In the fight with Hades (live119) 25 casts did 10,198 of about 30,400 damage in 186 s (378 for each of 27 hits).

So a stone is worth about 1.3 s away from the enemy with Dionysus' cast, next to nothing with the other cast boons, and nothing without one,
unless it lies on or near his way, or there is nothing to swing at just now.

The lead measured Boiling Blood's swing bonus in live118 and live119 with
`runtime/analysis/285/lodged.py`. Boss sword hits without a cast boon or
with Zeus increased by about a quarter with a stone lodged. Dionysus'
cast does not lodge. A cast that lodges can therefore justify the first
pickup as much as Dionysus when both the hand and enemy are empty. Infer
that opening only from the most stones held in the room and the stones seen
or last seen on the floor. Model the swing bonus as 1.25 for up to 16 s, after
which the stone drops by the enemy.

## What to build
In `agent/policy/heuristic.py` (or a small module of its own beside `puddles.py`): during a fight, when a stone of his lies on the floor in the picture, a walk to
it if its worth is more than what the detour costs. You choose the form; these points are fixed:

- Inputs: `obs["pickups"]` rows named `AmmoPack` that are inside the picture now (or were seen there and nothing says they are gone), `castAmmo` as the HUD shows it (`visible_hud`), the boons of
  `hero["traits"]`, places of visible enemies. Never `info` (hard rule 5).
- The price is the extra way (him to the stone to the target, less him to the target; all of it if he is in reach and could swing), the worth depends on
  the cast boon and its level (repeated rows of the same trait are Poms). With a stone in hand another is worth less. The numbers above are the base; keep them few and in one place.
- Every dodge, zone, guard and escape keeps its precedence. The walk itself must go through the same checks as an ordinary approach step (walls, pits, lava, traps, clouds, puddles, beams, drawn wind-ups, shots,
  bodies of enemies). Not across lava, not to another bank, not into a corner behind an enemy that is winding up. If a dash for a dodge is due anyway and two headings are equally safe, the one towards the stone is a bonus, not a must.
- He must not stand or pace because of a stone: a limit on time without getting nearer, then that stone is left alone for a while. No turning round between two stones, or stone and enemy, at every decision.
- Outside a fight nothing changes (user instruction: after combat he does not walk to stones).
- Rooms with a goal of their own keep it: mini-boss Soul Catcher first (255), a cure pool while poisoned, the way out of gas, Hades unseen.
- A stone he fetched has to be used: check that the policy casts again soon after. If a rule keeps him from it (`cast_min` 280, `_CLOSE_THREATS`), report it rather than change it.

## Acceptance
- A closed-loop model in `runtime/analysis/285/` with damage dealt and taken, main against branch: Hades (`tests/offline_hades_fight.py` has his attacks; add stones, casts and enemy health outside the
  tests, or in the tests if it stays small), one boss-like enemy that closes in, and an ordinary room with three enemies. Three cast boons (Dionysus, Zeus, none), at least 24 seeds each, different seeds for tuning and for the
  numbers in the report. Wanted: with Dionysus' cast at least 15% more damage a second against a boss, and damage taken for each damage dealt no worse; with Zeus or no boon, damage a second no lower and damage taken per damage dealt no worse.
- Replay of live118 and live119 (their logs are `runtime/logs/live118.jsonl` and `live119.jsonl`; cut out visits as `runtime/analysis/276/cut.py` does): share of decisions that change, by room kind; none while a dodge is on.
- Tests in `tests/test_fetch_stones.py`: worth by boon and Poms, price in and out of reach, the picture's edge, walls, a dodge first, patience, two stones, no fight, a cure pool first.
- `python -m pytest -q tests` and `python -m pyflakes scripts agent` clean.

## Live check (lead)
`packs.py` and `worth.py`: casts a minute at bosses with Dionysus' cast (base 7.1 to 12.1), time without a stone while one lies there (base 0.48 to 0.66 at bosses): pass at 0.35 or less with no more HP lost a
minute at bosses than before (three fights at least); revert if he is hit clearly more often on the way to stones.

## Report

Implemented in `agent/policy/fetch_stones.py` and `agent/policy/heuristic.py`.
The policy values a short walk to one visible stone at a time. It prices the
extra path to the current combat target, or the entire walk when a swing is
in reach. It discounts a spare stone and gives extra value to the first
possible Boiling Blood lodging for Zeus or the base cast. The tray, hand and
remembered floor stones supply that estimate. A stone outside the drawn
inset can count in the floor estimate after it has been seen. The movement
target itself must be in the inset. The route and its next step both pass
terrain, enemy body, trap and attack-zone checks. The pickup has a progress
deadline and a maximum commitment, then a rest for that stone. Existing
escapes, active casts and special room goals get priority.

### Closed-loop model

Main is `c3681b8b`. Tuning seeds were 0 to 3. The reported comparison uses
24 paired seeds, 200 to 223, for every scene and boon. The model extends
`tests/offline_hades_fight.py` for Hades and uses separate open-floor scenes
for a closing Thug and three enemies. Fights have a nominal 45 s limit.
Damage per second is mean ± sample SD across seeds. Taken/dealt is the
ratio of pooled damage totals.

| Scene | Cast | Main DPS | Branch DPS | DPS change | Taken/dealt main to branch |
|---|---|---:|---:|---:|---:|
| Hades | Dionysus | 64.54 ± 9.40 | 84.30 ± 16.93 | +30.6% | 0.0389 to 0.0408 |
| Hades | Zeus | 38.50 ± 9.37 | 42.84 ± 8.19 | +11.3% | 0.0718 to 0.0646 |
| Hades | Base | 32.91 ± 8.97 | 35.22 ± 6.91 | +7.0% | 0.0840 to 0.0772 |
| Closing boss | Dionysus | 122.65 ± 18.95 | 153.60 ± 10.97 | +25.2% | 0 to 0 |
| Closing boss | Zeus | 65.77 ± 6.83 | 67.23 ± 5.50 | +2.2% | 0 to 0 |
| Closing boss | Base | 58.51 ± 6.56 | 58.57 ± 5.09 | +0.1% | 0 to 0 |
| Ordinary room | Dionysus | 112.21 ± 8.23 | 124.95 ± 16.74 | +11.4% | 0.0972 to 0.0790 |
| Ordinary room | Zeus | 91.79 ± 19.48 | 99.47 ± 17.45 | +8.4% | 0.1279 to 0.1211 |
| Ordinary room | Base | 85.70 ± 18.44 | 93.66 ± 15.43 | +9.3% | 0.1386 to 0.1276 |

The Hades Dionysus case misses the safety gate. Damage taken per second
increases from 2.51 ± 1.15 to 3.41 ± 1.51. Its casts rise from 125 to 199,
with 115 to 182 hits. After a collection, the next cast starts in 0.52 s
on average across the 125 observed branch recasts in that case. This
measure uses the latest collection when several precede the same cast
and excludes collections with no later cast before the model ends.
`cast_min` still blocks casts at close range and `_CLOSE_THREATS`
still limits eligible targets. The closing boss lands zero hits in both
policies, so that scene measures damage output with limited safety evidence.
Cast impact, settling and drop offsets are model assumptions. The motion
and HP results need live validation.

### Fixed-observation replay

Each log was streamed by biome and grouped by room name and depth. Both
policies read the same recorded observations at a minimum interval of two
bridge frames and kept their own policy state with Nova weave and Calls
enabled. The last column counts changed triples on decisions the baseline
labelled as a dash or a guard-directed reflex. Some such decisions are
holds or special presses. A changed triple can reflect differences in
aim, button or heading.

| Replay | Room kind | Changed decisions | Changed on baseline dash/reflex |
|---|---|---:|---:|
| live118 | Boss | 135 / 12,128 (1.11%) | 4 / 6,072 |
| live118 | Mini-boss | 43 / 5,480 (0.78%) | 10 / 2,320 |
| live118 | Ordinary | 171 / 26,407 (0.65%) | 4 / 10,377 |
| live119 | Boss | 158 / 6,982 (2.26%) | 14 / 3,660 |
| live119 | Mini-boss | 32 / 3,482 (0.92%) | 0 / 1,333 |
| live119 | Ordinary | 121 / 11,456 (1.06%) | 5 / 4,934 |

The branch selected zero pickups on decisions it classified as its own
dash or reflex. Five of its pickup selections fell on a baseline
dash/reflex frame. The exact no-difference replay gate therefore remains
open. An independent replay carries each policy's earlier action history
through the same observed poses, so it cannot attribute every difference
to an immediate override or predict what happens after a different walk
in-game. No decision changed in Elysium in either log under these settings.

### Verification

- From the worktree, `PYTHONPATH=.:tests python runtime/analysis/285/model.py SCENE 0 4`
  and the same command with `200 24` for each of `hades`, `closer` and
  `room`. CSVs and the full damage-in, cast and recast breakdown are in
  `runtime/analysis/285/lodged-*`.
- `PYTHONPATH=.:tests python runtime/analysis/285/replay.py LIVE BIOME`
  completed for live118 and live119 and each of A, B, C and D.
- `python -m pytest -q -p no:cacheprovider tests/test_fetch_stones.py` passed
  all 10 tests. All Python commands used the project's Hades interpreter.
- The full suite ran in four partitions with `PYTHONPATH=. bash
  runtime/analysis/219/part.sh K 4` for K from 0 to 3. The partitions passed
  1,547, 1,705, 978 and 1,044 tests respectively, for 5,274 passed, 10 skipped
  and 1 expected failure.
- `python -m pyflakes scripts agent` and `git diff --check` passed.

Offline candidate for review. The Hades safety result and replay
differences still need resolution before the lead's live check.

## Lead's changes before the reviews
- **It never ran in Elysium.** The gate asked `self._theseus_lines`, a method, so it was always true. It now asks for Theseus' line, a spear Shade's attack and a crossing under way.
- **A weaving special gives way like a swing.** With the Nova weave (as live) a fifth of the decisions without a stone in hand were a special.
- **The way is checked only as far as his reach** (85 from the stone): stones at the feet of the enemy they fell from, or against a wall, were refused.
- What keeps him from a stone that lies in the picture: `runtime/analysis/285/blocked.py` and `way.py`.

Hades' safety gate, missed with 24 seeds, was the spread. New seeds 400 up, taken for each damage dealt (95% interval of branch over main, seeds drawn again) and damage a second:

| Scene | Cast | seeds | taken/dealt | interval | damage a second |
|---|---|---:|---|---|---|
| Hades | Dionysus | 48 | 0.0486 to 0.0332 | 0.59 to 0.79 | 59.7 to 83.0 |
| Hades | Zeus | 24 | 0.0738 to 0.0657 | 0.75 to 1.04 | 39.6 to 38.6 |
| Hades | none | 24 | 0.0860 to 0.0777 | 0.78 to 1.04 | 33.9 to 32.2 |
| Room | Dionysus | 24 | 0.0995 to 0.0820 | 0.76 to 0.89 | 111.9 to 125.9 |
| Room | Zeus | 24 | 0.1180 to 0.1192 | 0.97 to 1.06 | 98.9 to 97.2 |
| Room | none | 24 | 0.1259 to 0.1284 | 0.97 to 1.07 | 92.8 to 89.8 |

With the weak casts there is no change beyond the spread (30 more seeds without a boon: 35.1 to 38.1 and 88.4 to 89.2 a second). Suite: 1,547; 1,708; 978; 1,044 passed (10 skipped, 1 xfailed), pyflakes clean.

## The reviews (Grok and Claude) and what came of them
Grok (`a81cac4a`, "do not merge"): fetches while Hades was faded (12 decisions of live119), while Theseus aimed (14), in Hades' cast hold (14), in the Hydra's slam (10) and Megaera's beam charge (2), and beside Hades' skulls (37); Ares' cast was not priced.
Now he fetches nothing while Hades is faded, while Theseus aims, or while a boss other than Hades and the Hydra has a wind-up drawn; the Hydra's slam and the long lunges are kept clear with their real reach; Ares counts like Zeus.
Hades' skulls and his cast hold are in the closed-loop model: keeping 200 or 300 off drawn skulls changed nothing there (taken/dealt 0.0358 without, 0.0347, 0.0352; 32 seeds), so there is no such rule.

Claude (`a81cac4a`, "merge after fixes"):
- **A dodge used up the stone's patience**, and the stone was then left alone for 2 s (99 of 131 rests in its model runs). The clock now stands still while he does something else.
- **The tests guarded few of the conditions.** Now 45 tests; 34 of 35 conditions taken out one at a time are noticed. The one that is not is the stall gate, which another gate covers in the test's scene.
- **The gains above are upper bounds.** The model's stones land nearer (60 to 180 from the impact, live 100 to 923 from the nearest enemy) and sooner (4.9 s, live 6.3 s), and its casts weigh more against his swings (0.61 of the damage, live119 0.35).
  In a setting like the live numbers (`runtime/analysis/285-review-claude/vary.py hades dio START 24 air=5.9 land=100,600 swing=250`), the final code on 48 seeds nobody had used (1100 up):

| Seeds | damage a second | change (95%) | taken/dealt (95%) |
|---|---|---|---|
| 1100 to 1123 | 104.8 to 125.4 | +20% (10, 30) | -16% (-29, -3) |
| 1124 to 1147 | 103.6 to 118.9 | +15% (4, 27) | -17% (-36, +1) |

- Known and left: the price in reach leaves out the way back (no measurable difference); the bonus for each Pom may be too high at bosses; in ordinary rooms with a weak cast it can cost a little (-5.5% in the harshest setting).

Suite: 1,547; 1,740; 978; 1,044 passed (10 skipped, 1 xfailed), pyflakes clean.
