# 307: the Soul Catchers' butterflies
Status: IN REVIEW
Owner: Claude (lead)

## Goal
Fewer hits by the butterflies of Soul Catchers (`FlurrySpawner`, and the mini-boss `FlurrySpawnerElite` of `C_MiniBoss02`): 1,895 HP in eleven sessions (live112 to live121, live123), 1,205 of it in the last six, more than any other enemy without a newer fix. He died in 4 of 10 visits to `C_MiniBoss02`.

## Finding
- 288 sends him to the Catcher first, and 255 to the mini-boss, but nothing in the policy knew of the butterflies. In live117 to live121 and live123, 760 of the 1,190 HP were lost more than 300 units from the Catcher (`runtime/analysis/307/phase.py`): he walked through the swarm, or stood and fought something else in it.
- The game gives scripts no places of shots, so there is no row for a butterfly. But all that decides their way is seen: when the Catcher lets go (`firedAgo`), where it stands and which way it faces. Then 18 leave it, one every 0.25 s (elite 0.1 s), up to 85 degrees to either side, fly at 200 (250) a second, turn after him by 50 degrees a second, live 15 s and die with it (`EnemyWeapons.sjson`, `EnemyProjectiles.sjson`).
- **Checked on the recorded fights** (`extract.py`, `fit2.py`; seven sessions, 494 hits): a swarm flown by these figures along his recorded way foretells the hits (correlation 0.54 over half-second windows, AUC 0.77 for a single look). Every other figure tried is worse: turning 25 or 100 degrees a second 0.37, speed 0.7 or 1.4 times 0.42 and 0.40, life of 6 s 0.42, nine instead of 18 0.47, a fan of 42 or 20 degrees 0.50 and 0.46. Of the touches so reckoned 0.42 cost HP, about evenly from few to many; why not all is not known.

## Change
- `agent/policy/butterflies.py` (new): each butterfly is three fainter ones, spread evenly over the fan, that fly after him by the figures above from the cast he saw. `step` compares his own action with the eight ways, walked for three times, and a dash. He leaves a step for 0.25 expected touches saved, a swing or another dodge for 2.0; a step straight towards his goal is worth 0.5.
- `agent/policy/heuristic.py`: `_butterfly_step` after `_witch_bolt_step`, at the same three places, with the same guards (walls, pits, lava, traps, other lanes; now in `_open_ways`, shared by both). Casts, dashes and Calls are kept.
- Input: a cast by a Catcher whose row he has (the launch cue of 304 and earlier, only when it is seen), its place and facing then, his own places since. A cast he did not see brings no swarm; a Catcher he remembers but cannot see brings none; a Catcher that falls takes its swarm along, and one lost from view keeps it.
- **Rule 5:** no place comes from the game; it is what a player reckons from what he sees, coarser than what he sees, as 294 does for the Witches' bolts (user instruction of 2026-12-22 on computations).

## Model
`runtime/analysis/307/model.py` (288's fight on an open floor, now with the facing fixed at the cast, 0.42 of the butterflies real, and the elite): HP lost, main and new, paired seeds.

40 fresh seeds each; change with its standard error.

| Catchers | butterflies | Shades | seconds | all HP |
| --- | --- | --- | --- | --- |
| mini-boss, three Shades at all times | 147 > 47 | 33 > 15 | 82 > 83 | -118 (11) |
| the same, Shades hit twice as hard | 147 > 47 | 64 > 28 | 82 > 83 | -137 (16) |
| one, six Shades that hit twice as hard | 27 > 8 | 41 > 29 | 38 > 38 | -30 (9) |
| two, four Shades | 46 > 20 | 8 > 7 | 42 > 44 | -28 (7) |
| one, four Shades | 27 > 11 | 7 > 4 | 33 > 32 | -18 (4) |

The values were chosen on other seeds (200 to 259, 400 to 449). A lower bar for leaving a swing (0.5 to 1.3) saves no more HP and makes the mini-boss fight 4 to 26 s longer.

## Recorded fights
`runtime/analysis/307/replay.py` (recorded looks through the policy, his way as it was, so nothing on HP): in live123's four rooms with Catchers it changes 287 of 2,133 decisions (166 of 399 in `C_MiniBoss02`), gives up 17 swings and adds 6 dashes. Decision time at the 99th percentile 9.1 ms in the mini-boss room (4.5 before), 2.6 to 4.8 elsewhere; the longest 9.7 ms. These counts are with a bar of 0.8 for a swing and 0.3 for progress; with the final values fewer swings are given up.

## Limits
- Of 89 recorded casts by ordinary Catchers 28 came from outside the picture; their butterflies stay unknown to him, also once they fly into the picture, where a player would see them. In live120's C_Combat11 that was three of four. The mini-boss's casts were nearly all seen (52 of 53).
- The swarm is a reckoning: with no walls in it, and three points for a butterfly that is in one place.
- The model has sword Shades only, and an open floor.
- Still open in `C_Combat06`: he threw Bloodstones for five seconds at a Shade behind something the line of sight does not show (live123, 53 s after the start). Rare elsewhere (4 to 14 s a session, `dud.py`).

## Live check
HP lost to butterflies a visit (`runtime/analysis/288/catch.py LIVE`): base 47 HP a visit with ordinary Catchers (16 visits, live114 to live120), 81 in `C_MiniBoss02` (ten visits, live112 to live123). After eight ordinary visits pass at 25 or less, revert at 45 or more; after four visits to the mini-boss pass at 45 or less, revert at 80 or more, or if its fights get longer by a third.

## Checks
`tests/test_butterflies.py` (19 tests); 19 faults put in on purpose, each caught. Suite: see below.
