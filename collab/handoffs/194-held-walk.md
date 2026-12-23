# 194: Keep the key down between island steps in B_MiniBoss02
Status: IN REVIEW
Owner: Claude (lead)
Branch: `feat/194-held-walk`

## Goal
He reaches the Witches' Circle's casters sooner, without a step that could carry him into lava. Out of sword reach he closes in at 134 units a second of 540, because each island step is a 0.1 s press and then a wait for two frames with every key up (193).

## The change (`agent/env/combat.py`, `LavaView.clear_ahead` and `Navigator.clear_ahead` in `agent/env/navigation.py`)
- A timed island step in `B_MiniBoss02` keeps its key down while it waits for the two frames, then lets go. The step no longer waits again afterwards.
- **All keys are up before the policy decides**, so a slow decision cannot carry him on. There is no timer: a sleep wakes up to 100 ms late with a key down (`agent/input/timing.py`). The wait spins.
- Longest hold: what the clear floor ahead allows, at most 0.3 s. Floor needed = 760 units a second (his fastest walk) times the hold, plus 100. "Clear" is mapped, dry, free of walls, pits, traps and fuses along the whole segment, with the clearance today's step asks for.
- With less than 176 units clear it is today's press. Also: up to 0.6 s after a dash, while another heading's key is down, on an observation over 0.1 s old, while magma falls, at any other game speed, in every other room.
- Bank pulses are unchanged. No policy code changes, and no new input to the policy.
- Each held walk is a `held_walk` row in `inputs.jsonl`: allowed and actual seconds.

## The margin (`runtime/analysis/194/poses.py`, `reach.py`)
Held walks outside Asphodel in live098, 099, 100, 102 and 104 whose key went down and up at logged times: how far he went along the heading, from the pose the decision saw until he rested, beyond 760 times the hold.

| | Walks | 99th percentile | Largest |
| --- | ---: | ---: | ---: |
| No dash in the 0.6 s before | 1,300 | 33 | 88 |
| After a dash | 279 | | 212 |

- Only 17 of the 1,300 were held for 0.2 s or more, the longest 0.34 s. For those the 760 gives room: he walks at 540 without a boon.
- One walk went 101 beyond, on an observation 0.23 s old. Hence the age limit.
- Sideways he can drift from an earlier heading (over 50 units in 10 of the 493 walks that started at rest or on the same heading). Today's press has the same drift and checks no more for it.

## What it gives
193's whole-fight model, with the real `clear_ahead` and the conditions above. Seeds 100 up, 48 fights an arm, all cleared. Change against no held walk, paired (standard error):

| What he sees is | HP lost | Time | Contact with lava a fight |
| --- | ---: | ---: | ---: |
| 0.05 s old | 247 to 217, -30 (12) | 62 to 58 s, -4 (2) | 0.09 to 0.09 s |
| 0.1 s old | 250 to 234, -16 (14) | 62 to 62 s, 0 (2) | 0.26 to 0.20 s |

A model, not play. These seeds also served 193, where the idea was chosen. `clear_ahead` takes 0.2 ms (median), 4.4 at most.

## Live check
Base, ten visits of live084 to live098: 134 units a second out of sword reach, 178 HP lost a visit (17 visits to live104, 10 deaths).
- **Judge at 5 visits:** pass if he closes in at 170 units a second or more, with no contact with lava during a `held_walk` or in the 0.3 s after it.
- **Revert** at the second such contact, or if after 5 visits he is not above 134. HP a visit is reported, but varies too much to decide.
- If it passes: the other Asphodel rooms, after their own margin check (magma, traps and Wave-Makers).

## Tests
`tests/test_held_walk.py`, 18 tests. Of 12 deliberate faults 10 were caught at first; two tests added, now all 12.

## Verification
Full suite with the last two tests: 3,407 passed, 10 skipped, 1 xfailed; pyflakes clean.
