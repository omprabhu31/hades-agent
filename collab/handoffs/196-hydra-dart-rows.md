# 196: the Hydra's darts drawn on screen, and a dodge for them
Status: DONE (merged 2026-12-25; not yet live)
Owner: Claude (lead)

## Goal
Lose less HP to the side heads' darts: 112 of the 273 HP of live105's fight (handoff 195). 12 of the 16 darts that hit came from a head out of view, so the policy had no sign of them, although all were on screen for 0.6 s or more.

## What changed
- `agent/env/shot_view.py`: `HydraDart` joins the allow-list as kind `dart` (a sprite of its own). New: a path that follows the hero (550 units/s, 90 degrees/s), flown step by step along his recorded positions; walls are checked for each piece flown, since the path bends. If his position is missing for a part of it, or the room is not mapped, the dart is dropped for good. All six gates of 163 apply. `HydraDartVolley` stays out: never logged.
- `agent/policy/heuristic.py`: `_see_hydra_darts` reads the rows. A row replaces the dart followed from a fire cue. The existing dash across a dart also uses the rows, and goes when the next decision would be too late (on routed walks he decides every 0.25 s; a dart flies 140 units in that time). New `_hydra_dart_sidestep`: with the dash spent he walks the way that none, or the fewest, of the drawn darts can follow, if that is better than to stand, and if walls, gaps and lava leave the whole held walk clear (186 units with a decision each 0.25 s).
- `scripts/shot_rows_replay.py`: `--darts`.
- `tests/test_dart_rows.py`.

## Gate 5: the live check
**Log** (195, `scripts/shot_probe_report.py`, six sessions): 111 scored, 59 not on the hero, median 8 units (limit 40), 90th percentile 59 (limit 80), no ghosts.

**Clips**, `runtime/analysis/196/clip.py`: a bright magenta or white spot within 40 units of the calculated point, one clip frame (0.07 s) after the expected one. The clip's clock comes from the health number in the HUD, not from the darts.

| Fight | Darts | Samples | On the point | 130 units off | 2 or 3 s earlier or later |
| --- | ---: | ---: | ---: | ---: | ---: |
| live105, room 24 | 27 | 550 | 85% | 16% | 16 to 19% |
| live101, room 84 | 21 | 280 | 75% | 18% | 17 to 31% |
| live098, room 81 | 16 | 223 | 78% | 21% | 22 to 26% |

The mean picture around the point peaks within 10 pixels (25 units) of it in all three. By eye (one frame per dart), most misses are behind bones, a fountain's flame or a flash. 195's 57% was measured with a weaker clock.

## Replays of live096, 098, 101 and 105
50 dart hits: 33 now have a row 0.3 s or more before, 2 a later one, 15 none. No row after a dart's recorded death. No path lost.

## Model (`runtime/analysis/196/sim.py`)
Two Dartmakers, the real policy and filters, open floor, no other attacks, 40 fresh seeds. "HP" is 7 a hit plus 1.05 a second for the rest of the fight (live105's rate). A plain model of play, not evidence about it.

| | Hits | Of launches | Seconds | HP |
| --- | ---: | ---: | ---: | ---: |
| before | 16.0 | 66% | 22.8 | 136 |
| rows, dash alone | 13.2 | 53% | 23.2 | 116 |
| rows, dash and sidestep | 9.4 | 33% | 25.8 | 93 |
| before, 0.25 s decisions | 30.8 | 60% | 47.3 | 265 |
| rows, dash alone | 27.6 | 51% | 49.2 | 245 |
| rows, dash and sidestep | 22.6 | 33% | 59.0 | 220 |

Measured after the review fixes, with the diagonals he really walks (two along for one up). The hits fall by 6.5 (0.5) and 8.2 (0.7) a fight. The threshold hardly matters from 0.15 to 0.3 s (before those fixes). The model leaves out terrain and other attacks, so it favours the dodge.

## Live check
184's D: at most 30% of dart launches hit after 40 launches with this change (46% in live105, 44 of 106 before). Revert the sidestep if after 40 launches it is 45% or more, or if fights with Dartmakers get longer by a quarter at no fewer hits.

## Not done
The 1.9 s cutoff of 184 stays: harmless, and the rows cover what it hid. Roar volleys (195).

## Reviews
**Codex (`3165ed0`): do not merge, three blockers. All taken:**
- The wall check used one chord for each snapshot, not each step. Now every step from the muzzle on.
- A deflection was matched by the dart's place one snapshot before. Now the path is flown on first.
- The sidestep checked 105 units, but a decision each 0.25 s holds the key for 135. Now the whole held walk, for walls, gaps and lava.
- The forecast used 45 degree diagonals. Now the ones he walks.
- He walked even if no way was better. Now only if it helps, and a dart that has turned its back on him has passed.
- A row could erase a dart of the fan or another one near it. Now one at most, of the same kind and heading.
- Drawn darts count before a head was seen. A huge number in a row no longer raises.
- Tests for all of these and for the five faults that had survived; 15 deliberate faults now caught.

Codex repeated the clip check with the rows as given to the policy, at least 200 units from the hero: 80 to 90% against 16 to 33%.

**Antigravity (`3165ed0`): merge after fixes.** Its wall-chord, late-deflection, 135-unit and pit findings are the ones above, already fixed. Also taken: a refused speculative step now leaves none of the guards' findings behind (replays of live098 and live105 unchanged), and a test for the stand behind a pool with a dart drawn, the only one of its four surviving faults that still survived. Not taken: with the head straight ahead he may run from a dart instead of across it; the model includes that. Its caution on the model (no Roars, bites, lava or walls) is why the live check decides.

**Codex, second review (`92dbeb5`): merge after fixes.** The earlier blockers are fixed. Taken: a drawn dart could replace a second followed dart at a later decision; now one in all its flight.
