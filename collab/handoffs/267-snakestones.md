# 267: Out of the Snakestones' closing beams
Status: DONE (merged; live check open)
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
- `HeuristicPolicy._out_of_fans`, last of the steps that may replace an action in a fight before the special's own timing: eight walks and standing still are played 1.2 s forward, and so is what he meant to do followed by the best of these. He does what he meant unless another way saves a tick (a swing may cost one). He dashes when that saves two ticks or more. Walks keep the checks for walls, pits, fuses, spawns, shots in flight and remembered blasts; the dash is `_safe_dash` (266).
- Emergencies, the way out of a Brimstone beam or of lava and a chosen dash stay as they are. Another dodge gives way only when four ticks are at stake (a tick is 2 HP), and never to standing still.
- Behind a wall no beam reaches him, every way out costs a tick and some crystal is always firing: in the model he once waited there for 30 s. When a fan has kept him standing for 3 s since his last swing, a way may cost six ticks for the next 3 s.
- Beams end at walls. How far each gets is kept for the visit, once the room's walls are known.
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
| D_Mini01, 3 | 176.5 | 66.5 | 15.0 | 21.0 |
| D_Mini01, 2 elite | 189.8 | 69.0 | 16.3 | 29.1 |
| D_Mini05, 3 | 205.8 | 106.2 | 15.6 | 24.0 |
| D_Mini05, 2 elite | 193.2 | 63.8 | 16.9 | 26.8 |
| D_Combat02, 3 | 169.0 | 48.8 | 16.2 | 20.4 |
| D_Combat02, 2 elite | 167.2 | 50.8 | 17.2 | 26.9 |
| D_Combat03, 3 | 198.8 | 81.0 | 16.2 | 23.4 |
| D_Combat03, 2 elite | 167.0 | 39.0 | 17.5 | 27.3 |
| all | 183.4 | 65.6 | 16.4 | 24.9 |

The fights take half as long again. With other enemies about, that time costs health too, which this model leaves out. The model's own numbers (a swing 100 HP after 0.2 s, rooted for 0.4 s, reach 250; two crystals firing at once) are rough.

The constants were tried one at a time on five or six seeds: looking 0.8 to 2.4 s ahead, allowing a swing 0 to 4 ticks and a dash from 1 to 3 gives 90 to 110 HP before the lag was added; never dashing 131. A lag of 0.1 s took 99 to 73; more adds nothing certain (0.15: 75, 0.2: 69).

Open loop, recorded decisions in the Temple:

| Session | Decisions | With a fan out | Changed | HP by Snakestones | ms p50 / p95 before | ms p50 / p95 now |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live114 | 895 | 165 | 54 | 25 | 0.32 / 6.14 | 0.35 / 19.78 |
| live117 | 507 | 150 | 88 | 177 | 0.23 / 1.05 | 0.38 / 5.16 |

live116 (5,187 decisions, 3,425 with a fan out, 411 changed, p95 4.15 to 5.35 ms) was one long visit to D_Mini08. The first version changed 770 there, because it could keep "no walls" for beams that end at one. The wall test is right in that room: with a beam on him that it calls blocked he was burnt in 1% of 3,578 frames, with a free one in 65% of 384 (`267/los.py`).

Times were measured while the game ran. A full look at the ways takes about 20 ms, so live114's p95 sits just under the budget of 20; most decisions stop at the first way that costs nothing.

## Reviews
Both of `47715488`.

Antigravity: merge after fixes. Fixed by the lead, with tests: the step overrode emergencies and other dodges and did not look at shots or blasts; walls were kept across rooms and before they were known; it ran outside fights; what he meant to do ignored walls; crystals before the first picture; a test that passed without its rule.

Grok: merge after fixes. The same override, the same test, and the time for a decision. Not changed:
- Launches in the picture but outside the box in which `CueView` lets cues be read start no fan (6 of the 398 hits in live114, live116 and live117 have no other explanation). A rule on what counts as seen is not loosened for that.
- The dash does not know a Satyr's dart lanes; that is so for every use of `_safe_dash`.
- The model has only Snakestones. The check in the game has to show what the longer fights cost.


## 287: counting every beam (tried on 27 December, dropped)
live120's second attempt died in D_Combat03 (depth 43) with 224 HP and two Death Defiances at the door: 204 HP to beams, 143 to the brutes' puddles, 70 to a gas trap (before 280), 60 to saws.
- `burns` counts one burn a tick for a fan, but each beam burns by itself: with two beams on him 50 of 101 ticks had two burns, with three or four up to four (`runtime/analysis/287/pertick.py`, live114 to live120).
- Counting them, and with it a swing worth no burn, a dash worth one and a way played 1.7 s ahead, looked 15 to 25% better in the rooms it was chosen on. On fresh seeds it was not: 131.0 HP a fight on main, 130.1 with it
  (128 fights each, four rooms, `runtime/analysis/287/sim.py`, seeds 100 to 115), and the fights took 15% longer. Dropped, no code changed.
- Launches out of the picture: 9 of 498 in live114 to live120; 60 of 1,067 HP came from them (`287/unseen.py`), 52 of these in this one visit, where two crystals above the picture closed on him. No reason to touch the gates.
