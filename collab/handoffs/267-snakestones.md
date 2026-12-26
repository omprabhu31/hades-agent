# 267: Out of the Snakestones' closing beams
Status: IN REVIEW
Owner: Claude (lead)

## Goal
In the Temple of Styx Zagreus leaves a Snakestone's fan of beams before it closes on him, without giving up his attacks.

## Context
- Snakestones (`HeavyRangedForked`, and an elite) cost 566 HP in live113 to live116. In live117 the first attempt died to them in D_Mini01 (depth 43): 177 HP in 110 hits, one every 0.1 s in a beam.
- A launch draws three beams (elite five): one at the hero, the others beside it, `ProjectileSpacing` 360 apart at his distance, so `atan(360 / distance)`. For 0.8 s they are thin and harmless, then they burn until 2.5 s. All of them turn after him at up to 18 degrees a second (`MaxAdjustRate`), so the fan closes. A crystal fires every 3.8 to 3.9 s; at most two fire at once.
- Checked on the recordings (`runtime/analysis/267/fan.py`): with beams launched so and turned step by step, some beam lay within 45 units of him in all 391 hits by known launches in live114, live116 and live117. With the aimed beam alone 60 were left over.
- Nothing dodged them on purpose. Brimstones (244) have a rule, but a step off the aimed beam leads into the next one of a fan.

## Change
- `agent/policy/snakestones.py`: `Fans` keeps the beams of every launch he saw (`firedAgo` after `CueView`; a crystal out of the picture stays where he last saw it). `burns` plays a way forward against the turning beams and counts the ticks.
- `HeuristicPolicy._out_of_fans`, last of the steps that may replace an action in a fight before the special's own timing: eight walks and standing still are played 1.2 s forward, and so is what he meant to do followed by the best of these. He does what he meant unless another way saves a tick (a swing may cost one). He dashes when that saves two ticks or more. Walks keep the checks for walls, pits, fuses and spawns; the dash is `_safe_dash` (266).
- Only in the Temple, only for the two ordinary kinds. The mini-boss Snakestone (twelve beams, turning by itself) is left alone.

## Scope
The two files above, `tests/test_snakestones.py`. Branched from 266, whose `_safe_dash` it uses.

## Acceptance criteria
- The closed-loop model (`runtime/analysis/267/sim.py N [old]`) loses less health at not much longer fights.
- The replay (`runtime/analysis/267/replay.py LIVE..`) changes decisions only while a fan is out, or by what follows from that, and stays fast.
- Tests, whole suite, pyflakes; two reviews.

## Report
Closed loop: the whole policy on the rooms' real maps, only Snakestones, three ordinary or two elite, eight seeds a row (`sim.py 8`). Mean HP lost, seconds to kill them all, all fights won:

| Room, crystals | HP before | HP now | Seconds before | Seconds now |
| --- | ---: | ---: | ---: | ---: |
| D_Mini01, 3 | 176.5 | 50.8 | 15.0 | 21.8 |
| D_Mini01, 2 elite | 189.8 | 54.0 | 16.3 | 27.8 |
| D_Mini05, 3 | 205.8 | 108.8 | 15.6 | 22.5 |
| D_Mini05, 2 elite | 193.2 | 100.2 | 16.9 | 27.9 |
| D_Combat02, 3 | 169.0 | 40.0 | 16.2 | 20.8 |
| D_Combat02, 2 elite | 167.2 | 57.8 | 17.2 | 25.6 |
| D_Combat03, 3 | 198.8 | 72.8 | 16.2 | 22.1 |
| D_Combat03, 2 elite | 167.0 | 47.2 | 17.5 | 27.9 |
| all | 183.4 | 66.4 | 16.4 | 24.5 |

The fights take half as long again. With other enemies about, that time costs health too, which this model leaves out. The model's own numbers (a swing 100 HP after 0.2 s, rooted for 0.4 s, reach 250; two crystals firing at once) are rough.

The constants were tried one at a time on five or six seeds: looking 0.8 to 2.4 s ahead, allowing a swing 0 to 4 ticks and a dash from 1 to 3 gives 90 to 110 HP before the lag was added; never dashing 131. A lag of 0.1 s took 99 to 73; more adds nothing certain (0.15: 75, 0.2: 69).

Open loop, recorded decisions in the Temple:

| Session | Decisions | With a fan out | Changed | HP by Snakestones | ms p50 / p95 before | ms p50 / p95 now |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live114 | 895 | 173 | 70 | 25 | 0.28 / 5.41 | 0.28 / 16.62 |
| live117 | 507 | 159 | 96 | 177 | 0.22 / 0.92 | 0.35 / 4.37 |

live116 (5,187 decisions, 3,432 with a fan out, 770 changed, p95 3.83 to 8.71 ms) was one long visit to D_Mini08.
