# 432: wedged between breakables in a fight
Status: DONE (merged 2 January 2027; not seen live yet)
Owner: a Claude subagent
## Goal
In a fight, walking that does not move him no longer goes on for seconds: he breaks or leaves what holds him.
## Context
- live164, 2 January 2027, 03:10:41 to 03:11:43 UTC, A_Combat15 at depth 5 (the hand-written policy's room): for 62 s he ordered mostly `up`, also `down` and `right`, and stayed within about 10 units of (5371, 6695), without a swing or a dash, until three elite crystals' beams (`HeavyRangedElite`) had taken 125 HP and two extra lives. The picture shows him between a group of vases (`breakables` in the observation) and the wall. One swing breaks a vase.
- `runs/*live164/inputs.jsonl` has every action with its time, the session's log the observations (the rows of that room; the log is still being written, so copy those rows once to a file of your own with one light read, and work from the copy). A table of both: `runtime/analysis/432/die64b.py` and a still, `f5a.png`, in the same folder.
- Related: 416 (out of a wedge beside the lava), the navigator's hops over obstacles (`agent/env/navigation.py`), `UnstickPolicy`, `_blocked_walks`. Find out first why none of them acted, and whether a dash would have got him out.
- Other long fights in A_Combat15 with much `paused_steps`: 14 and 17 December (`runs/*/episodes.jsonl`).
## Scope
`agent/policy/heuristic.py`, `agent/env/navigation.py` if the cause is there, tests. Not the learner (`agent/learn/`), not the mod.
## Acceptance criteria
- The cause, shown from the recorded rows.
- The smallest rule that solves it, from what is on the screen only: his own position, his own orders, the breakables and the enemies shown. It must not fire while he is held by something else (a hit, a snare, a dialogue, the game's slow motion) nor swing into lava or a trap's trigger.
- Replay on recorded fights (own scripts, a few closed sessions, for example live158 to live163): how often the rule fires, listed; no more than a handful of times a session outside such wedges.
- Tests for the case and for its limits; the policy's own test files pass; pyflakes clean.
## Report
**Cause** (rows of live164, 03:10:39 to 03:11:43 UTC, replayed with the recorded orders fed back; the unchanged policy gave the recorded heading at 659 of 665 looks):
- He slid in between five vases (33 to 94 units off) and the wall to the north. `up`, `up_right`, `up_left` and `left` are too narrow for him on the room map, `down` and `right` were held by the vases. He only moved between a few spots about 14 units apart (once about 57 to the west).
- The stall memory did notice, within about half a second of the long stand (`_stall_headings` held `up`), and `_recover_movement` ran. But `_off_brimstone` comes after it, has the last word, and asked neither the stall memory nor the hero-wide map check. Three crystals' estimated beams lay on him, so it ordered `up` again, for 15 s on end and then again and again.
- `UnstickPolicy` and the navigator keep out of a reflex move, which the beam's dodge is. `_observe_stuck` starts afresh at every loss of health, and the beams took some all the time. Nothing in the policy swings at a vase as an obstacle.
- Whether a dash would have got him out cannot be told from the rows: he made none there.

**Change** (`agent/policy/heuristic.py`; the navigator is untouched):
1. `_observe_wedge` / `_break_pots`: after 1 s of game time of ordered walking that carried him less than 30% of the way, with a drawn pot within 50 units, he swings once towards the pots within 75. Input: his own places and orders, and the drawn pots, traps and lava. A press of his own, a cast's root, the pause before an extra life, a menu or dialogue, stone, or the end of the fight empty the memory. No swing towards lava, a pit or a trap's plate within 105 units, nor where it could set off a fuse; at most 4 in one place. The swing goes before the beam's dodge.
2. `_off_brimstone`: once walks have failed at this place, it leaves out the failed headings and those the map gives too little room for his width. Without this he would go on walking into the wall after the vases are gone.

**Verification**
- Replay of the case: first swing due at 03:10:40.2, aimed down-right at the vases, before the long stand began at 03:10:41; at the later looks the dodge mostly orders `right`, which the map has as open, and no longer `up`. A replay cannot show the vases break; elsewhere in the same log a swing broke vases 42 to 215 units away.
- Count over closed sessions (`runtime/analysis/432/count.py`: recorded places and orders, the real `_break_pots`; no mapped lava, so rather too many): live158 1, live159 2, live160 0, live161 0, live162 0, live163 0, live078 (17 December) 0. The three: C_Combat02 depth 31, A_Combat13 depth 5, A_Combat14 depth 8, each with a pot 35 to 43 units off. The change to the beam's dodge was not counted over sessions.
- Tests: new `tests/test_wedged_by_pots.py` (12). It, `test_policy_heuristic.py` (288) and the files on stalls, lava, beams, casts, combos, Calls, approach, environment and the residual pass. An earlier run failed 102 + 2 tests with a KeyError for observations without `room`; fixed. Pyflakes clean. No full suite, as briefed.

**Open** (first round; see also the second below)
- Not seen live.
- A snare that the log does not show would look the same to the rule; the nearby pot and the limit of 4 bound the cost.
- Other last-word guards (Styx fans, marks, bombs) also ignore the stall memory. They come after the swing and can replace it. Not changed.
- The long A_Combat15 fights of 14 December (live075c) and 17 December (live077, live078b, live080, live082b) were not replayed; live078's fires nothing.

### After the review (second round)
1. Holds in a beam: while a stall is on record (`_stall_origin`) and an estimated beam lies on him, a hold counts like a failed walk, and the swing may replace a hold, a cast or a special there. So a swing that frees nothing is followed by the next about 1.6 s later.
2. Last resort, `_dash_off_beam`: after four pressed swings in one place, still held in a beam, he dashes where `_safe_dash` and `_brimstone_step_clear` both allow it (landing, walls at his width, pits, lava, traps, fuses, shots) and the dash ends off every beam. Each heading once per place.
3. `_off_brimstone` on a beam with no heading left, where walks have failed: no cast or special any more.
4. A swing or a dash counts only if it was the button pressed at the last look.

Replay of the case with the policy's own orders (`runtime/analysis/432/own.py START`, seconds after the room's first row; he stays where the log has him, so nothing can free him):

| start | swings | dashes (heading) |
|---|---|---|
| 0 | 13.7, 15.4, 17.0, 18.7 | 20.2 right, 22.1 down-right, 40.5 up-right, 42.6 down-left |
| 14 | 16.1, 17.6, 19.3, 20.9 | 22.7 right, 25.4 down-right, 40.5 up-right, 42.6 down-left |
| 15.3 | 16.4, 18.0, 19.5, 21.2 | 22.8 right, 26.3 down-right, 40.3 up-right, 42.5 down-left |
| 23 | 24.0, 25.6, 27.1, 28.9 | 33.8 right, 39.1 down-right, 40.7 up-right, 42.5 down-left |

Beam rooms of live158 to live163 with the whole policy and the recorded orders fed back (`beam2.py`, the reviewer's script without its output file): swings only in live159 A_Combat13 depth 5, the place already listed (three there, because the recorded orders take each press back); no last-resort dash. live163 A_Combat07 frame 77783: the dodge's cast is now IDLE, and the look ends in a walk left.

Tests: `test_wedged_by_pots.py` now 16; `test_policy_heuristic.py` (288) and the files on stalls, lava, beams, casts, combos, Calls, approach, environment, imitation and the residual pass; pyflakes clean. No full suite.

Open: whether a dash carries him past vases that did not break is not known from the logs. If a later guard takes the swing back at every look, the limit of four is never reached and he goes on asking for it; not seen in the replays.

### After the second review (Codex, third round)
Codex: merge after fixes. Taken:
1. Only pots in the picture count (`CueView.drawn`), for the trigger and for the aim.
2. The last-resort dash has to end off every beam at all three landing distances, not only the usual one.
3. Health lost while no beam lies on him empties the memory, as a blow does; and he must be within 75 units of where the second began, so slow but steady walking is no wedge. Not taken: that the vases have to lie in the way he walks. In live164 he walked up into the wall with the vases below him.
4. After the fourth swing the dash stays open when no pot is left.

Replay with the policy's own orders again: from 0 s swings at 13.9, 15.6, 17.2 and 18.8 s, then dashes from 21.3 s; from 14 s swings at 16.1 to 20.9 and dashes from 22.7. Tests: 19 in `test_wedged_by_pots.py`; 639 passed with the policy's, the stall, lava and beam files; pyflakes clean. This round was not reviewed again.
