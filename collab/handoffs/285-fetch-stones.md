# 285: he picks up his own stones in a fight
Status: OPEN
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
  numbers in the report. Wanted: with Dionysus' cast at least 15% more damage a second against a boss, and damage taken for each damage dealt no worse; with none, no change beyond the spread.
- Replay of live118 and live119 (their logs are `runtime/logs/live118.jsonl` and `live119.jsonl`; cut out visits as `runtime/analysis/276/cut.py` does): share of decisions that change, by room kind; none while a dodge is on.
- Tests in `tests/test_fetch_stones.py`: worth by boon and Poms, price in and out of reach, the picture's edge, walls, a dodge first, patience, two stones, no fight, a cure pool first.
- `python -m pytest -q tests` and `python -m pyflakes scripts agent` clean.

## Live check (lead)
`packs.py` and `worth.py`: casts a minute at bosses with Dionysus' cast (base 7.1 to 12.1), time without a stone while one lies there (base 0.48 to 0.66 at bosses): pass at 0.35 or less with no more HP lost a
minute at bosses than before (three fights at least); revert if he is hit clearly more often on the way to stones.

## Report
(owner)
