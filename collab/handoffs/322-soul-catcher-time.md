# 322: the mini-boss Soul Catcher takes too long to kill
Status: READY FOR REVIEW (not reviewed, not live)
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

**Correction to the context above.** `rep.py` and `lines.py` decode his headings wrongly (heading 1 is right, not up), so their "part towards the Catcher" figures (-6, -8, +10, +22) mean nothing. The counts of decisions stand.

### Causes (seven visits: live117 to live121, live123, live126)
Scripts and outputs in `runtime/analysis/322/`. They use the Catcher's real place, for analysis only.
- **It does not run away; pits are in the way.** It walks 200 to 3,400 units in a whole fight. It stands between two bands of pits (`map.py`), and nothing in the policy dashes over a pit there (261 is for two rooms of the Temple).
- **Out of its reach for 258 of 407 s (64%)**, in 52 stretches of 0.8 s or more. Where these began the way back was 48 s in all on foot, and 12 s with dashes over the pits (`away.py`).
- In 796 of 2,417 looks out of reach the way on foot was over 1.5 s; in 700 of these (88%) it was under 1 s with dashes. The first approach took 5.6 to 8.4 s in every visit; in six of them the way was 4.2 to 4.5 s on foot, 0.3 to 0.8 s with dashes.
- What the time out of reach went on (`gain.py`, only looks where the replay does what he did): route walk 83 s for 30 s of way won; plain walk 46 s for 11 s, partly to and fro at a pit's edge (live126, 52 to 58 s); dodges 26 s for -9 s; 307's step in live126 18 s for -1 s. So 307 does cost time, but less than the pits.
- Dashes over a pit work: 20 of his 149 dashes there crossed one by chance, and all came down on floor or near its edge (`dashes.py`; 233 to 324 units at 10% and 90%).
- He does not leave it without need: of 1,187 looks within 240 units 599 waited for the next swing and 39 backed off (`reason.py`). Whether Call and stones could do more was not examined.

### Change
- `agent/macro/planner.py`, `PitWays`: the time to a place in reach of the target, with and without dashes over pits, on the room's map; and the next step of the quickest way, by a short search over steps he really takes. A dash needs floor at 255 to 300 units and no wall in his width.
- `agent/policy/heuristic.py`, `_over_pits`: only for `FlurrySpawnerElite`, only out of reach and with no cast to make, and only where the dashes save 0.8 s or more. Otherwise the old approach. A second dash from the same spot within 8 s is not made; he goes round for 8 s.
- `butterflies.py` is unchanged: PROGRESS 1, GAIN 0.6 and both were no better over 40 tuning seeds.
- Rule 5: input is the room's map and the target's row (its last seen place if out of view), as for the route before.

### Evidence
`model.py`: the fight on the room's real map. Change with its standard error, paired seeds, final code:

| Fight | seeds | seconds to kill | butterflies | Shades | all HP |
|---|---|---|---|---|---|
| as set | 5000 to 5063 | 114 > 76, -38 (4) | 216 > 160 | 213 > 200 | -69 (28) |
| dashes of 235 units | 6000 to 6019 | 114 > 75, -38 (12) | 224 > 154 | 226 > 211 | -85 (41) |
| Shades hit twice as hard | 6000 to 6019 | 112 > 75, -37 (7) | 209 > 150 | 326 > 416 | **+31 (54)** |

Fights are cut off at 150 s: 20 of 64 before and none after in the first row, so the seconds saved are understated there. Settings were tried on seeds 100 to 139 with a first version; savings of 0.4, 0.8 and 1.5 s did about equally well, and using the new way everywhere was no better (20 seeds). Earlier versions gave -67 (21) and -62 (23) HP on 64 other seeds each. With the harsher Shades those gave -106 (56) and -86 (74), so there the HP is undecided; the time is not.

From 101 random places where a dash helps, the steps take 1.4 s to reach it, 3.5 s on foot, and never got stuck (`greedy.py`).

Recorded looks (`replay.py`): 404 of 6,011 decisions change, 36 dashes over pits, no swing lost. 99th percentile of a decision 8 to 20 ms (7 to 9 before); once a visit, when the ways are first reckoned, 52 to 72 ms.

### Limits
- The model is harder than the live fights (84% against 64% of the time out of reach, 114 s against 58 s) and resembles live126 most. It has sword Shades only, no bow or shield Shades, no Call, no boons, one stone, no breakables; the live Navigator is left out. The gain in seconds live will probably be smaller.
- He still is out of reach for 75% of the modelled fight: dodges and 307's step remain.
- A dash over a pit leaves him without one for about 0.8 s.
- Only the floor joined to the target on foot counts as takeoffs, so this is not for rooms cut in two.

### Live check
Base, seven visits: alive 58 s on average (22 to 106), 98 HP to butterflies, about 173 HP in all while it lived. After four visits:
- **pass**: first in reach within 3.5 s in at least three, alive 40 s or less on average, and no more than 173 HP lost a visit while it lived;
- **revert**: alive 77 s or more on average, or 230 HP or more a visit, or more than a quarter of the dashes over pits come down on the side they left.
`visit.py`, `away.py` and `dashes.py LIVE` give the figures after `cut.sh LIVE C_MiniBoss02`.

### Checks
`tests/test_over_pits.py` 9 passed; with the call switched off 3 of them fail. With the planner, combat, walking, Elysium, pit and last-seen tests: 1,016 passed. `test_butterflies.py`, `test_catcher_first.py`, `test_pits.py` passed. `pyflakes scripts agent` clean. Full suite: left to the lead.
