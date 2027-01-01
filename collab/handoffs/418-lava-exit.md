# 418: the way out of the lava is a short one, and one he can move on
Status: DONE (reviewed by a fresh Codex and a fresh Claude session; live check open)
Owner: Claude (lead)

## Why
live157 (seed 162, commit 04532b01), third attempt, B_Combat09, depth 17: dead, 304 HP lost there, nearly all to the lava under his own feet (79 HP and three extra lives, in 25 s).

- At (7338, 8509) he touched mapped lava. Dry floor was 38 units to the right and 130 up. The rule for leaving lava ranks the exits by their clearance to drawn blasts first, then by whether he is on that heading already, and only then by length. Something drawn to his right made it take "left": 2,173 units of lava.
- From then on "left" was his heading, which ranks above the length. He held it for 27 s, across 1,250 units.
- At (6087.6, 8506.1) something stopped him that the map does not show. He went on pressing left there until the last life was gone, with other exits of 248 and 957 units on the list. The general stall memory (`_stall_headings`) had "left" on it, but this rule does not read it.

## What
`agent/policy/heuristic.py`, mapped lava only (magma pools keep their own rule, they are small):
- An exit may be at most 300 units (a dash) longer than the shortest one, whatever is drawn and whatever heading he is on (`_LAVA_EXIT_SLACK`).
- A way out he walks on for four looks in a row without getting anywhere counts as shut for the rest of this stay in the lava, unless nothing else is left (`_lava_shut`, cleared on dry floor). Looks at which he can't move don't count: HP 0 (the pause before an extra life), petrified, rooted by a cast, a dash.

## Reviews
Codex and Claude (fresh sessions) on aa9264cf: merge after fixes.
- Both: the first version used the shared stall list, which forgets after 1.5 s. Claude simulated a hidden wall on the near side: he went to and fro between it and the far way out until he died. Now remembered for the whole stay, apart from that list; a test with a hero who walks and a hidden wall covers it. A leftover recovery heading no longer matters.
- Both: a cast's root counted as a wall. Fixed.
- Codex: the limit can leave only exits under a blast. Kept: 300 units more are some 1.1 s and 12 to 16 HP, as much as most blasts, and within the limit the blasts still rank first.
- Claude: no burn on the first 900 units. The keepsake on the tray (`ShieldAfterHitTrait`) shields him after a hit, and one had landed at 32.7 s; an inference.
- What stopped him at (6087.6, 8506.1) neither could find.
The fixes are tested, not reviewed again.

## Checks
- Replay of the recorded looks (`runtime/analysis/418/replay.py`, `OFF=1` takes the odd ones): the old code gives the live run's "left" at 32.96 s and never changes it; the new code goes up (130 units), and where he was stuck tries the other ways in turn. The recorded hero can't follow, so the replay proves the choice, not the rescue.
- `tests/test_lava_exit.py`: 9 passed; the Asphodel crossing, ledge and bank tests pass; pyflakes clean. Seven planted faults (`418/mutate.py`), all caught.

## Live check
HP lost to `LavaTileWeapon` in `B_` rooms: live157 334, of which 333 in this visit. Any stay of 3 s or more in lava: look. Revert if he goes back and forth in lava between two headings.
