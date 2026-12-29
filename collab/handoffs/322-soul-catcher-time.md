# 322: the mini-boss Soul Catcher takes too long to kill
Status: IN PROGRESS
Owner: Claude (subagent)

## Goal
`FlurrySpawnerElite` of `C_MiniBoss02` dead sooner, with less HP lost in the room as a whole (butterflies and Shades together).

## Context
- The mini-boss has 2,400 armour and 2,000 health (`hpFrac` is missing while it has armour, `armorFrac` shows that); new Shades come without end until it is dead (255), butterflies cost 3 HP each (307).
- HP lost to butterflies against its time alive (`runtime/analysis/288/catch.py`): 12 HP in 22 s (live121), 18 in 30 s (live119), 44 in 42 s (live123, he died), 124 in 43 s (live117), 156 in 72 s (live118), 149 in 106 s (live120), 186 in 91 s (live126, died with 11% of its health left; 323 HP lost in the room in all).
- live126, the first with 307 in this room (`runtime/analysis/322/acts.py`, `lines.py`, `rep.py`; `cut.sh LIVE ROOM` cuts one room out of a log once): 25 attack presses and 19 casts in 91 s; within 260 units of it in hardly a third of the looks, none of them from 42 to 72 s. By replay, of 790 decisions 247 were 307's step, which gained him no ground (sum of the steps' part towards the Catcher -6), 166 the route walk (`_combat_approach.move`, also -8), 104 the plain walk towards it (+10), 72 casts and the walks beside them (+22), about 95 dodges of Shades. Without 307's step the same looks give hardly more swings, so 307 is a part of it at most. Before 307 there were fights as long (live118, live120).
- Not known: why the route walk gains nothing (the Catcher moves away? two rules pulling in turn? pillars?), whether he leaves the Catcher after a swing or two without need, whether the Call and the Bloodstones are used on it as they could be.

## Scope
`agent/policy/heuristic.py`, `agent/policy/butterflies.py`, `agent/macro/planner.py` if the route is the cause, tests, this file. Nothing else.

## Acceptance criteria
- The causes measured over at least four recorded visits (live118 to live121, live123, live126), not from live126 alone.
- A change only where the measurement supports it, judged by all HP lost in the fight and by the time to kill, in a made-up fight (`runtime/analysis/307/model.py` is one, on an open floor; say what it leaves out) over paired seeds not used for choosing values. If nothing helps clearly, say so and change nothing.
- Hard rule 5: only what is on screen reaches the policy. No enemy's place while it is out of view.
- Tests that fail without the change; `tests/test_butterflies.py` and the heuristic's tests pass; pyflakes clean.

## Report
