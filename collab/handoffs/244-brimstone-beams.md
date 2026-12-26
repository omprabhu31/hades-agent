# 244: the Brimstones' beams, followed step by step
Status: DONE (live check open)
Owner: Claude (lead)
## Finding
The beams of the Brimstones (`HeavyRanged`, `HeavyRangedElite`, Tartarus) cost 465 HP in live109 to live113 (530 launches; live104 to live113: 848 HP in 907, 0.93 each). At the decision before each loss the policy, as it was:
- had no record of the beam (177 HP): the bridge gives a row only for crystals near him, though in about 105 of these he saw the launch itself (`firedAgo`);
- knew it, but had it end at a wall on the map (49);
- stood on a beam it knew (217: 169 walking, 48 standing), or beside it (22).

The cause of the third: the old estimate turned the launch bearing towards his present place by 16 degrees times the whole age. That is a cone that widens, not a line: wherever he went in it he counted as on the beam, and he paced on the spot.
## Measured (`runtime/analysis/244/`, from the main checkout)
- Followed step by step along his path at 16 degrees a second from the launch, the line lay within 50 units of him in all 299 frames of damage by a single beam in live104 to live113 (within 25 in 286), and in 0 of 1,820 frames in which he was farther off (`fit.py LIVE`, `fitsum.py`).
- It hurts from 0.8 to 2.5 s after the launch (0 of 3,701 earlier frames), out to about 900 units.
- A Splitter's fragments also take single points of health, but in ten sessions never while a Brimstone was in the room (`rate2.py`).
## The change
- `agent/policy/brimstones.py` keeps each beam from the bridge's rows and from launches he saw, and turns it after him step by step. A crystal out of view stays where he last saw it; launches out of view are not known (hard rule 5).
- `burnt`: 1 or 2 HP lost off every beam he knows gives away another: first one he knows that a wall on the map should have stopped (its cut is dropped from then on), else that of the nearest crystal he remembers without a beam. Tartarus only, not in lava, and only from health drawn in the HUD in the same room.
- `heuristic.py`: beams count from 0.3 s before they can hurt; range 870; `_off_brimstone` and the opening cast's root ask for the beams followed, not the bridge's rows.
- The cut at walls stays: of 30 decisions with a line that runs through him behind a wall 7 were hurt, all at three places (measured before `burnt` could drop a cut), against 156 of 351 with nothing between (`cut2.py`).
## Checks
- With the change, at the decision before each of 466 recorded losses the policy knows a beam within 49 units of him in 433, in 11 one within 100, in 9 one cut short, in 11 none, in 2 one farther off (`classify.py`, `check.py`; the walk is the recorded one, so this checks the estimate and not the dodge).
- Model (`sim.py`, open floor, crystals that stand still, no other enemies; not evidence of play), 40 fights each, HP a fight, main to now:

| Crystals | Decision | HP a fight |
|---|---|---|
| 1 | 0.1 s | 0.00 to 0.03 |
| 2 | 0.1 s | 5.55 to 1.68 |
| 2 | 0.15 s | 7.92 to 1.55 |
| 2 elite | 0.1 s | 10.50 to 3.05 |
| 3 elite | 0.1 s | 29.80 to 10.38 |
| 3 elite | 0.15 s | 32.38 to 10.85 |

  The fights take about as long as before. A lead of 0.15 or 0.45 s instead of 0.3 differs by no more than the noise.
- Replay against main: 702 of 34,162 decisions of live112 and 640 of 34,581 of live113 differ; in live113 all of them in rooms with Brimstones (checked on `0375b4fe`).
- `tests/test_brimstones.py`; the older tests with a beam of age 0, which no longer counts, now use one of 1 s. Whole suite on the branch: 1,091; 1,271; 1,122; 1,174 passed (10 skipped, 1 xfailed), pyflakes clean.
## Live check
200 launches of Brimstones, without the Splitters (`rate2.py LIVE`, `ratesum.py LIVE...`; base 0.93 HP a launch): pass at 0.45 or less, revert at 0.90, or if rooms with them get longer by a quarter; between them 200 more. Drawn from the recorded rooms, 200 launches without any gain pass in 1% of trials and end in a revert in 54%; with half the loss saved 49% pass and none are reverted.
## Not in this change
Whether to finish a crystal close by inside its beam. A row for a launch at the picture's margin, under the HUD, passes `CueView` once its crystal comes farther in (older than this change, Antigravity).
## Reviews
Antigravity on `0375b4fe`: merge after fixes. Its own script confirmed the line (140 of 140 hurt frames within 50 units), the first 0.8 s without harm (0 of 2,072) and the reach (883 at most). Fixed: health read past a hidden HUD and across rooms; a beam too young to hurt explained a loss; a long decision turned the beam straight to where he ended; Splitters in the live check's count.
Grok on `0375b4fe`: merge after fixes. Fixed: before the bridge's first picture `burnt` could take a crystal he had never seen (`CueView.pictured`); `classify.py` asked the policy again with the unfiltered row and so counted too many known beams (433 now, not 441); a beam's side was kept for the next beam of the same crystal; older tests with a beam of age 0 tested nothing.
Not taken: `burnt` limited further, because beside a Brimstone all 756 losses of 1 or 2 HP between two decisions in ten sessions came from its beam (`small.py`); the cast held back by any followed beam, as before for any recorded one.
The lead's fixes are tested, not re-reviewed.
