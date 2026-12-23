# 194: Keep the key down between island steps in B_MiniBoss02
Status: DONE offline, merged. Live check open
Owner: Claude (lead)
Branch: `feat/194-held-walk`

## Goal
He reaches the Witches' Circle's casters sooner, without a step that could carry him into lava. Out of sword reach he closes in at 134 units a second of 540, because each island step is a 0.1 s press and then a wait for two frames with every key up (193).

## The change (`agent/env/combat.py`, `LavaView.clear_ahead` and `Navigator.clear_ahead` in `agent/env/navigation.py`)
- A timed island step in `B_MiniBoss02` keeps its key down while it waits for the two frames, then lets go. The step no longer waits again afterwards.
- **All keys are up before the policy decides**, so a slow decision cannot carry him on. There is no timer: a sleep wakes up to 100 ms late with a key down (`agent/input/timing.py`). The wait spins.
- It also lets go early if the room, a menu, the fight or the magma changes under the walk.
- Longest hold: what the clear floor ahead allows, at most 0.3 s. Floor needed = 760 units a second (his fastest walk) times the hold, plus 100. "Clear" is mapped, dry, free of walls, pits, traps and fuses along the whole segment, with the clearance today's step asks for.
- With less than 176 units clear it is today's press. Also: up to 0.6 s after a dash, while another heading's key is down, on an observation over 0.1 s old, at any game speed other than 1.0, in every other room.
- **Magma falls in this room too.** A landing is in the observation for one frame, its pool burns for 8 s. Pools seen in the last 8.5 s count as not clear.
- Bank pulses are unchanged. No new input to the policy.
- **Stalls:** he decides at once after a held walk, so the pose may not show the step yet. Two such steps looked like a wall and dropped the route. In this room it now takes three (`STALLS_AFTER_HELD_WALKS`).
- Every timed step in this room is a `held_walk` row in `inputs.jsonl`: allowed (0 for today's press) and actual seconds.

## The margin (`runtime/analysis/194/poses.py`, `reach.py`)
Held walks outside Asphodel in live098, 099, 100, 102 and 104 whose key went down and up at logged times: how far he went along the heading, from the pose the decision saw until he rested, beyond 760 times the hold.

| | Walks | 99th percentile | Largest |
| --- | ---: | ---: | ---: |
| No dash in the 0.6 s before, observation at most 0.1 s old | 1,303 | 10 | 80 |
| After a dash | 281 | | 212 |

- Only 16 of the 1,303 were held for 0.2 s or more. For those the 760 gives room: he walks at 540 without a boon.
- One walk went 101 beyond, on an observation 0.23 s old. Hence the age limit.
- **Sideways** he drifts from an earlier heading: over 50 units in 14 of 293 walks after another heading (largest 145) and in 8 of 493 from rest or on the same heading. Today's press follows two frames with the keys up, so a held walk that turns can drift more than today's. Refusing the hold on a turn costs HP in the reviewer's model, so it is accepted and watched live.
- Not covered: walks during which HP or the room changed (left out; the largest sideways 247), knockback, Asphodel floors, speed boons.

## What it gives
193's whole-fight model with the real `clear_ahead` and the final stall rule, steps timed as in 710 recorded ones (the Claude reviewer's version). Seeds 400 up, used for nothing before, 180 fights an arm. Change against main, paired (standard error):

| What he sees is | HP lost | Time | Contact with lava a fight |
| --- | ---: | ---: | ---: |
| 0.05 s old | 231 to 201, -30 (6) | 60 to 54 s, -6 (1) | 0.07 to 0.06 s, -0.01 (0.02) |
| 0.1 s old | 258 to 226, -32 (8) | 63 to 57 s, -6 (1) | 0.22 to 0.28 s, +0.06 (0.04) |

- The reviewed version, without the stall rule, gave the reviewer -14 (6) and -20 (7) on other seeds. So expect 15 to 30 HP a fight.
- One fight of 720 did not clear (965 HP lost, 0.1 s, held walk): he stood among three rocks and swung at them, and the model never breaks rocks. With rocks that break, the same fight clears in 49 s for 240 HP. It is counted in the table as it ran.
- At 0.1 s the contact with lava may rise a little; the live check counts it.
- Dropped routes at 0.1 s (36 fights): 20.6 a fight before the stall rule, 1.7 with it, 2.8 on main. With the 180 fights: 3.9 against 4.9.
- A model, not play. No knockback.

## Live check
`step_speed.py liveNNN` in `runtime/analysis/194` (after `poses.py liveNNN`): ground gained along the heading per second, over steps that only move, no dash in the 0.6 s before. Base, nine visits of live098 to live104: 157 units a second, standard deviation 14 between visits.
- **Judge at 5 visits.** Pass: a mean of 185 or more. Revert: below 170 (two standard errors above the base). Between: keep, and look again at 10.
- **Lava:** entries in all, not only during a held walk. Base: 9 in 11 recorded visits. Revert at 10 or more in 5 visits; look at each one within 0.3 s of a held walk.
- Also report: the share of steps held, held against allowed seconds, sideways drift on turns, HP a visit (178 over 17 visits to live104; varies too much to decide).
- If it passes: the other Asphodel rooms, after their own margin check.

## Reviews (both on cd63f8e, both approve with changes; the changes since tested, not re-reviewed)
- **Antigravity:** magma does fall in this room (the lead had assumed not); let go early when the scene changes; count the limit from before the key goes down; later dashes counted in the margin table; 7 deliberate faults not caught. All taken.
- **Claude (fresh session):** the first live check could not tell a gain from none; held steps counted as stalls; the text on sideways drift was wrong; 193's agreement of speeds validates nothing. All taken.

## Verification
Full suite: 3,418 passed, 10 skipped, 1 xfailed; pyflakes clean. All 19 deliberate faults in the final version caught. Not yet live.
