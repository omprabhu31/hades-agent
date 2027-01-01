# 419: casts in vain
Status: REVIEW
Owner: Claude (lead)

## Why
live157, D_Mini09 (Styx, depth 46): one elite Snakestone, alone, took 307 s, ran into the step limit once and cost 92 HP. He stood some 410 units from it and threw 266 casts (Crush Shot), of which 1 hit. In all other rooms of that session the same cast hit 53 to 70% of the time from 350 to 450 units. He had a line of sight and the map shows nothing between them; what stopped the stones is unknown. Nothing in the policy notices that casts do nothing, and he was never still for long enough for the stall rules. In the end he walked up to it and killed it with the sword in about 5 s.

Runs of casts at one enemy without a hit, live154 to live157 (`runtime/analysis/418/streaks.py`, casts with Dionysus' boon left out): 249 and 16 here, 19 in 32 s (elite Shield Shade), 13 in 9 s, 10 in 5 s, 8 in 4 s; otherwise 7 or fewer, or at Hades.

## What
`agent/policy/heuristic.py`:
- `_observe_casts`: a cast is counted when his stones go down by the HUD; the enemy is the one the policy aimed at. Any change of that enemy's bars ends the count.
- After 8 casts in a row without a change, no cast at this enemy for 15 s (`_cast_wasted`, formerly `_crush_wasted`, which all cast choices ask already). The approach then goes on to sword range, with every dodge as before. After 15 s he may try again.
- Not for bosses (rules of their own) and not in Asphodel (across lava there is no closing in).

## Checks
- Replay of the recorded looks (`runtime/analysis/419/replay.py`): the count reaches 8 after 10 s in the room; from then to the end of the pause he walks towards it between dodges. The recorded hero can't follow.
- `tests/test_casts_in_vain.py`: 6 passed; pyflakes clean. Seven planted faults (`419/mutate.py`), all caught.

## Live check
Runs of more than 10 casts without a hit outside Asphodel and bosses (`418/streaks.py LOG`): base 4 in live154 to live157. Hits by the enemy he closes in on in the pause: look at each pause; revert if they cost more than 40 HP in more than one of four of at least eight.
