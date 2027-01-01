# 418: the way out of the lava is a short one, and one he can move on
Status: REVIEW
Owner: Claude (lead)

## Why
live157 (seed 162, commit 04532b01), third attempt, B_Combat09, depth 17: dead, 304 HP lost there, nearly all to the lava under his own feet (79 HP and three extra lives, in 25 s).

- At (7338, 8509) he touched mapped lava. Dry floor was 38 units to the right and 130 up. The rule for leaving lava ranks the exits by their clearance to drawn blasts first, then by whether he is on that heading already, and only then by length. Something drawn to his right made it take "left": 2,173 units of lava.
- From then on "left" was his heading, which ranks above the length. He held it for 27 s, across 1,250 units.
- At (6087.6, 8506.1) something stopped him that the map does not show. He went on pressing left there until the last life was gone, with other exits of 248 and 957 units on the list. The general stall memory (`_stall_headings`) had "left" on it, but this rule does not read it.

## What
`agent/policy/heuristic.py`, mapped lava only (magma pools keep their own rule, they are small):
- An exit may be at most 300 units (a dash) longer than the shortest one, whatever is drawn and whatever heading he is on (`_LAVA_EXIT_SLACK`).
- Headings on the stall list are left out, unless nothing else is left. A lava exit goes on that list after three decisions on it without movement, as the committed recovery step does already, and not after a second. While his HP is 0 (the pause before an extra life) or he is petrified, standing says nothing about a wall.

## Checks
- Replay of the recorded looks (`runtime/analysis/418/replay.py`, `OFF=1` takes the odd ones): the old code gives the live run's "left" at 32.96 s and never changes it; the new code goes up (130 units), and on the spot where he was stuck tries 6, 5, 1, 2, 3, 4 in turn, 0.3 s each. The recorded hero can't follow, so the replay proves the choice, not the rescue.
- `tests/test_lava_exit.py` (5), with the Asphodel crossing, ledge and approach tests: 197 passed, 12 skipped, 1 xfailed; pyflakes clean. Five planted faults (`418/mutate.py`), all caught.

## Live check
HP lost to `LavaTileWeapon` in `B_` rooms: live157 334, of which 333 in this visit. Any stay of 3 s or more in lava: look. Revert if he goes back and forth in lava between two headings.
