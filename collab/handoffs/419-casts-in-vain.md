# 419: casts in vain
Status: DONE (reviewed by a fresh Codex and a fresh Claude session; live check open)
Owner: Claude (lead)

## Why
live157, D_Mini09 (Styx, depth 46): one elite Snakestone, alone, took 307 s, ran into the step limit once and cost 92 HP. He stood some 410 units from it and threw 266 casts (Crush Shot), of which 1 hit. In all other rooms of that session the same cast hit 53 to 70% of the time from 350 to 450 units. He had a line of sight and the map shows nothing between them; what stopped the stones is unknown. Nothing in the policy notices that casts do nothing, and he was never still for long enough for the stall rules. In the end he walked up to it and killed it with the sword in about 5 s.

Runs of casts at one enemy without a hit, live154 to live157 (`runtime/analysis/418/streaks.py`, casts with Dionysus' boon left out): 249 and 16 here, 19 in 32 s (elite Shield Shade), 13 in 9 s, 10 in 5 s, 8 in 4 s; otherwise 7 or fewer, or at Hades.

## What
`agent/policy/heuristic.py`:
- `_observe_casts`: a cast is counted when it was sent and his stones go down by the HUD within a second; the enemy is the one it was sent at (opening casts included). Any change of that enemy's bars, or a stone sticking in it, ends the count. An enemy off screen, or a hidden HUD, counts for nothing.
- After 8 casts in a row without a change, and a second for the last to land, no cast at this enemy for 15 s (`_cast_wasted`, formerly `_crush_wasted`, which the ordinary cast choices ask). The approach then goes on to sword range, with every dodge as before. After 15 s he may try again.
- Only with the sword in hand, not for bosses (rules of their own) and not in Asphodel (across lava there is no closing in).
- Not covered: `_far_work`, the casts at crystals beyond the sword's reach. He would only stand there; another throwing place would be the answer (open).

## Reviews
Codex and Claude (fresh sessions) on ab7f25ee: merge after fixes.
- Both: the pause began before the eighth cast could land; a cast chosen but not sent, or an opening cast, could count against the wrong enemy. Fixed.
- Codex: bars not seen counted as a miss; the Rail has no sword to close in with. Fixed.
- Claude: `_far_work` does not ask the rule, unlike the first version of this text said. Text corrected.
The fixes are tested, not reviewed again.

## Checks
- Replay of the recorded looks (`runtime/analysis/419/replay.py`): the count reaches 8 after 10 s in the room, the pause begins a second later; until its end he walks towards the enemy between dodges. The recorded hero can't follow.
- `tests/test_casts_in_vain.py`: 10 passed; pyflakes clean. Eleven planted faults (`419/mutate.py`), ten caught; the one missed is the forgetting of a press that was not sent, which matters only if another stone is spent within a second of it.

## Live check
Runs of more than 10 casts without a hit outside Asphodel and bosses (`418/streaks.py LOG`): base 4 in live154 to live157. Hits by the enemy he closes in on in the pause: look at each pause; revert if they cost more than 40 HP in more than one of four of at least eight.
