# 244: the Brimstones' beams, followed step by step
Status: IN REVIEW
Owner: Claude (lead)
## Finding
The beams of the Brimstones (`HeavyRanged`, `HeavyRangedElite`, Tartarus) cost 467 HP in live109 to live113 (1,498 launches). At the decision before each loss the policy, as it was:
- had no record of the beam (177 HP): the bridge gives a row only for crystals near him, though in about 105 of these he saw the launch itself (`firedAgo`);
- knew it, but had it end at a wall on the map (49);
- stood on a beam it knew (217: 169 walking, 48 standing), or beside it (22).

The cause of the third: the old estimate turned the launch bearing towards his present place by 16 degrees times the whole age. That is a cone that widens, not a line: wherever he went in it he counted as on the beam, and he paced on the spot.
## Measured (`runtime/analysis/244/`, from the main checkout)
- Followed step by step along his path at 16 degrees a second from the launch, the line lay within 50 units of him in all 299 frames of damage by a single beam in live104 to live113 (within 25 in 286), and in 0 of 1,820 frames in which he was farther off (`fit.py LIVE`, `fitsum.py`).
- It hurts from 0.8 to 2.5 s after the launch (0 of 3,701 earlier frames), out to about 900 units.
- In Tartarus rooms with a crystal, 371 of 425 losses of a single point of health are beams, 54 are Splitter fragments.
## The change
- `agent/policy/brimstones.py` keeps each beam from the bridge's rows and from launches he saw, and turns it after him step by step. A crystal out of view stays where he last saw it; launches out of view are not known (hard rule 5).
- `burnt`: 1 or 2 HP lost off every beam he knows gives away another: first one he knows that a wall on the map should have stopped (its cut is dropped from then on), else that of the nearest crystal he remembers without a beam. Tartarus only, not in lava.
- `heuristic.py`: beams count from 0.3 s before they can hurt; range 870; `_off_brimstone` and the opening cast's root ask for the beams followed, not the bridge's rows.
- The cut at walls stays: of 30 decisions with a line that runs through him behind a wall 7 were hurt, all at three places, against 156 of 351 with nothing between (`cut2.py`).
## Checks
- With the change, at the decision before each of 466 recorded losses the policy knows a beam within 49 units of him in 432, in 12 one within 100, in 14 one cut short, in 7 none, in 1 one farther off (`classify.py`, `check.py`; the walk is the recorded one, so this checks the estimate and not the dodge).
- Model (`sim.py`, open floor, crystals that stand still, no other enemies; not evidence of play), 40 fights each, HP a fight, main to now:

| Crystals | Decision | HP a fight |
|---|---|---|
| 1 | 0.1 s | 0.00 to 0.03 |
| 2 | 0.1 s | 5.55 to 1.68 |
| 2 | 0.15 s | 7.92 to 1.50 |
| 2 elite | 0.1 s | 10.50 to 3.92 |
| 3 elite | 0.1 s | 29.80 to 10.55 |
| 3 elite | 0.15 s | 32.38 to 13.47 |

  The fights take about as long as before. A lead of 0.15 or 0.45 s instead of 0.3 differs by no more than the noise.
- Replay against main: 681 of 34,162 decisions of live112 and 633 of 34,581 of live113 differ; in live113 all of them in rooms with Brimstones.
- `tests/test_brimstones.py`; five older tests used beams of age 0, which no longer count, and now use older ones. Whole suite on the branch: 1,045; 1,278; 1,116; 1,214 passed (10 skipped, 1 xfailed), pyflakes clean.
## Live check
400 launches (`rate.py LIVE...`; base 0.31 HP a launch, but 0.03 to 0.69 by session, so take two sessions at least): pass at 0.15 or less, revert at 0.35, or if rooms with them get longer by a quarter.
## Not in this change
Whether to finish a crystal close by inside its beam; the Splitters' fragments, which `burnt` can take for a beam (54 of 425).
## Reviews
