# 380: a Snakestone out over a pit
Status: DONE, reviewed by a fresh Claude session and a fresh Codex session (merge after fixes, taken); live check open
Owner: Claude (implementer), Claude lead
## Goal
A Snakestone that hangs over a pit, beyond the reach of his sword, no longer stays alive for most of a minute while its beams burn him.
## Context
- live139 lost 683 HP to forked beams (live138: 69, live136: 92), 454 of them in two visits of D_Combat02, one of them the session's only death. Launches cost about as much each as before (4.95 HP; 2.8 to 12.8 in the five sessions before), but there were 138 instead of 15 to 33: the crystals lived longer.
- `runtime/analysis/380/pit.py LIVE`: crystals over a pit of the map (mirrored rooms counted) for 234 of 756 crystal-seconds in live139; six stood so for over 12 s in nine sessions (live127, live131 twice, live139 three times), all in D_Combat02 and D_Combat06. His own blows push them out; they hang up to 298 units past the edge. His sword has hit them from at most about 280 units (height counted as y / 0.65).
- `runtime/analysis/380/stones.py live139 2574 2649` (first visit, two crystals at 0.66 and 0.54 of their health, 70 s without a swing). Corrected: his sword could get to neither for only 37 s of it; from about 2630 crystal 3 was 215, later 175 units from floor he can walk to:
  1. 2592 to 2616: his three Bloodstones lay on floor at the other end of the room (~~two of them on cells the planner does not have, one on a cell it has~~ corrected: two on free floor, one within his width of an edge; `grid.cells` are the cells he can NOT stand on, and all three could be had). He walked up and down the pit's edge under the beams until the game gave them back. A cast takes 0.16 to 0.18 of a crystal.
  2. 2617 to 2626 and 2633 to 2635: about ten casts from behind the pillar base near (9360, 12475) went into it; the stones lay at his feet at once, though the crystal's row said `los`.
  3. 2628 to 2632 and 2636 to 2647: two stones in hand, nothing thrown for 4 and 11 s.
- `stones.py live139 5133 5179` (second visit, one crystal at 0.15): its three stones fell into the pit (230 to 260 units past the edge), and he paced the edge ~~for 25 s~~ until the game gave them back; 54 HP. Corrected: they stuck in the crystal for about 15 s first and then lay for 25, so for some 38 s there was nothing to throw.
- The room is mirrored on some visits: `grid.alignment` and `planner.transform`.
## Wanted
While the only enemies in the fight are Snakestones his sword cannot reach from any floor he can walk to:
1. he fetches stones that lie on floor he can get to, dodging as usual;
2. he does not throw from a place from which the throw ends in a pillar, but steps to one with a clear line;
3. he throws what he has in hand when the line is clear;
4. with no stone to be had he keeps out of the beams (out of their reach of 1,330, or behind what stops them) until they come back, rather than at the edge.
Fights with anything his sword can reach stay as they are.
## Hard rules that matter
Only what is on screen (hard rule 5): the policy reads `obs`, never `info`. A crystal out of the picture is where he last saw it. A stone's place only while it is drawn or remembered from when it was.
## Report
Implemented on `fix/380-crystals-over-a-pit`; reviewed once (see "Review" at the end), not tried in the game. Scripts and `notes.md`: `runtime/analysis/380/`.

### Causes (recorded inputs replayed through the policy, `why.py`)
1. **He does not fetch.** `_fetch_stone` (285) gives up while any fan is out (390 of 456 decisions at 2592 to 2648, 216 of 373 at 5139 to 5178), takes only stones in the picture on a straight clear line, and none beyond 735 units. The way round to the three stones was about 2,000.
2. **He throws into the pillar base.** `can_cast` asks for range and fuses, not for walls (only on maps with lava does it). The line to both crystals was blocked by the map the whole time he stood there.
3. **He holds two stones.** A throw needs 550 units or less; he stood at 566 to 1,141. The approach (`CombatApproach.move`) looks only for a place to swing from, finds none (`no_route`) and falls back to pacing. Nothing walks him to a place to throw from.

### Claims of the handoff that do not hold
- "Two of them on cells the planner does not have, one on a cell it has" is the wrong way round: `grid.cells` are the cells he can NOT stand on. All three stones could be had.
- "Its three stones fell into the pit" is right, but they first stuck in the crystal for about 15 s and came back after 25 more. Nothing could have been thrown sooner: of that stand's 40 s the change can save health, not time.
- **"His sword cannot reach any of them" was true for only 37 s of the first long stand.** From about 2630 crystal 3 hung 215, later 175 units from floor he can walk to. He did not go there, because the target is the nearest crystal, and that was the unreachable one. This is the larger rest of the problem. Done in the second part below.

### Change
- `agent/policy/far_crystals.py` (new), `FarCrystals`: `out_of_reach` (only `HeavyRangedForked` and its elite in the fight, and no cell of his floor within 240 of any) and `way`, the shortest way over the map's floor: with a stone in hand to a place 300 to 530 from a crystal with a clear line; else to a stone that will still lie there when he arrives; else to where no beam gets (`beam_stopped` or beyond reach).
  No nearer for 1.5 s, or 45 s of waiting: the ordinary approach has 6 s.
- `agent/policy/heuristic.py`, `_to_far_crystals` (14168), called in `_choose_combat` (15121) after `_cross_pit`: a throw at once where the line is clear, the weakest crystal first; else a checked step along the way. `_plain_approach` (12330) knows this walk as no dodge, so `_out_of_fans` replaces it as it does any approach.
- Rooms cut in two by a pit (`styx.PITS`) are left to 261. Information: `obs` after `LastSeen`, and `StoneFetch.floor`; no `info`.
- A clear line is `attack_clear`: 112 of 135 recorded throws at Snakestones hit where it says so, 4 of 31 where it does not (`throws.py`, six sessions).

### Checks
- `tests/test_far_crystals.py`: 26 passed (the four points, mirrored too; the sword's reach; another enemy; beams first; a crystal out of the picture; patience). `test_snakestones` 76, `test_fetch_stones` 45, `test_pits` 27, `test_over_pits` 32 passed. pyflakes and `git diff --check` clean. Full suite not run.
- Replay (`replay.py`), Temple rooms: live127, 131, 134, 136, 138: 17,573 decisions, none changed. live139, for the first commit (`420df57c`) alone: 366 of 7,305 changed, all in the two visits of D_Combat02 with such stands: 267 in a stand, 11 within a second of one, 88 later in the visit
  (while the rule rests, because the recorded hero does not go where it sends him, and from the approach's memory after it). With the rest switched off (`-p`, run before the last change to the waiting limit) 623 changed, 571 in a stand, 17 within a second, 35 later.
- Time for a decision, p50 / p95 / p99 in ms, live139: 0.34 / 5.59 / 9.35 before, 0.35 / 5.71 / 8.99 now; those of the rule 2.34 / 6.14 / 8.84, at most 13.2.

### What if (`whatif.py`; a sum over the real map, no measurement)
Assumed: crystals stay put, 0.17 a throw (second visit 0.10), 0.5 s a throw, 225 to 290 units/s, three stones; a stone comes back 40 s after the throw from the pit, or 15 s and 350 units from floor.

| Stand | recorded | stones fall in the pit | stones fall on floor |
|---|---|---|---|
| First, from 2592.5, a throw hurts one crystal | 55.5 s | 111 to 120 s | 64 to 73 s |
| First, a throw hurts both, as two throws at 2628 to 2632 seem to have | 55.5 s | 55 to 79 s | 31 to 56 s |
| Second, from 5138.8 | about 40 s | 39 s | 39 s |

**So it does not show that the crystals die much sooner.** The first throws come after about 14 s instead of 36, but then the stones set the pace. The third long stand (crystal 7, from 5206) had other enemies in the fight: the rule is off there. What it should save is health, up to the 146 HP lost in such stands, out of the 454 in the two visits.

### Live check (`stand.py LIVE`, `pit.py LIVE`)
Base, live118 to live139 (22 sessions, `base.txt`): such stands in one session only, two of them, 78 s, 146 HP to forked beams (1.9 a second), 17 of 24 throws without a clear line. Crystals over a pit for more than 12 s: 8 (live118, 124, 127 one each, live131 two, live139 three).
- Pass, over the next three stands of 5 s or more: at most 0.9 HP a second, at most one throw in ten without a clear line, no stand over 60 s.
- Revert: he dies in such a stand, one lasts over 90 s, or the three cost more than 1.9 HP a second.
- It is rare, so this can take many sessions.

### Uncertain
- Whether the shelter the map gives is real; 320 found walls that are none, and `beam_stopped` leaves out those known.
- Waiting under cover for up to 45 s is new (in the first two commits it ended after 18 s with the crystals out of the picture, see "Review"). If a stone comes back later than that, he paces for 6 s and hides again.
- A throw's place is as good as the map: a pillar it does not have would still take his stones.

## Second part: the crystal he can reach first
Asked for by the lead after the first part (`420df57c`); a separate commit (`460a435b`), not tried in the game.

**The case:** only Snakestones left as far as he knows, one at least that he can swing at from floor he can walk to, and another out of reach. Until now the target was the nearest, whether he could get to it or not.

### How often (`case.py`, live118 to live139, `case_a.txt`, `case_b.txt`)
| Session, room | case | of it with a target out of reach | HP to forked beams in that part |
|---|---|---|---|
| live139, D_Combat02 (44) | 45 s | 31 s | 84 |
| live127, D_Combat02 (43) | 7 s | 5 s | 24 |
| live120, D_Combat03 (43) | 7 s | 2 s | 48 |
| live130, D_Mini02 (40) | 8 s | 2 s | 0 |

About 40 s and 156 HP in 4 of 22 sessions: rare, but more than the first part's 146 HP, so it is worth its few lines. The HP are the most it could save, not what it will.

### Change
- `FarCrystals.goal`: the nearest crystal he can swing at (a cell of his floor within 240, line clear); he turns to another only if it is 150 units nearer. Where the sword gets to all of them, or to none, the target stays as it was.
- `HeuristicPolicy._crystal_in_reach` (14168), called where the target is chosen (15068). Not in the rooms of `styx.PITS`.
- `FarCrystals.swing` and `_to_crystal_in_reach` (14218): **the choice alone was not enough.** The approach looks only for places within 190 units of an enemy, so for crystal 3, 215 from the nearest cell at 2630 to 2640, it still found no way. In that band he now walks to a place within 240 himself. The step is the first part's, moved to `_far_step` (14232), and as before no dodge: the beams come first.
- The same band exists for every enemy at a pit's edge, also a lone crystal. Not touched, not measured.

### Checks
- `tests/test_far_crystals.py`: 32 passed (new: a farther one in reach before a nearer one out of reach, mirrored; the band, mirrored; no wavering; one out of the picture; every crystal in reach: nothing changes). The other four files 76, 45, 27, 32 passed; pyflakes clean. Full suite not run.
- Replay against the first part (`replay2.py`), all changes inside the case, none outside:

| | decisions | in the case | changed |
|---|---|---|---|
| live139 | 7,305 | 419 | 181 |
| live127 | 3,999 | 72 | 38 |
| live138 | 3,309 | 2 | 0 |
| live131, 134, 136 | 10,265 | 0 | 0 |

- In the case the approach had no way in 187 decisions of live139 before, 56 now (the walk of its own rests there, since the recorded hero does not follow it); live127 38 before, none now.
- Changes of crystal (`turns.py`, live120, 130, 139): each because one died or went out of reach, or because another was 150 nearer.
- Time for a decision, p50 / p95 / p99 in ms, live139: 0.35 / 5.76 / 9.54 before, 0.37 / 5.81 / 8.98 now; at most 12.8 in the case.

### Live check
`case.py LIVE` (it runs the new policy, so read "s other target" as the time in which the nearest was out of reach) and the case's HP: base 186 HP in 67 s of the four visits above, 2.8 a second. Pass over the next three visits with 5 s or more of it: at most 1.4 a second and no such visit over 45 s. Revert: more than 2.8 a second over the three, or he dies in one.

### Uncertain
- He now leaves a near crystal he could have thrown at to walk to a farther one; he throws at the new target only once within 550 units. Whether that ever costs time is not known.
- What he has not seen he does not count: in live127 a Satyr he had not met yet was in the room, and the rule was rightly on by what he knew.

## Review
A fresh Claude session, range 7e6d1673..460a435b, scripts in `runtime/analysis/380/review-claude/`: merge after fixes. All five findings hold and are taken. The changes made for them are not reviewed yet.

1. **Cover ended after 18 s, not 45.** With every crystal out of the picture `LastSeen` took his standing still for a failure to get to their places and sent him to search. On the real map the cover chosen from live139's 2592.5 has both crystals out of the picture, so this was the usual case.
   Now `LastSeen.wait(WAIT)`, called while the rule hides, restarts that clock, for 45 s in all until he sees an enemy again; after that the 18 s count as before. It does not look at whether anyone is still there: he learns that by going back after `WAIT`. `hide.py`: under cover from 2.1 to 45.1 s, back at the crystal at 51.1.
2. **The way ignored poison.** The walks now lead round `_lying_poison()` too (`_floor_hazards`), and he does not hide in it. A walk to a stone that gets no nearer for 1.5 s now ends under cover; the stone is tried again after 6 s. `puddle.py`: the stone behind a puddle is fetched, and with a puddle on his cover he takes another.
3. **A test that passed without the change** (out of range): now from (2900, 100), from where the old policy does not throw in 100 decisions.
4. **The map patched onto one object** in the tests: now on the class, read from each game's `obs`. The docstring about `most_held` is corrected.
5. **The replay's 366** belonged to the first commit, now said above. For `460a435b` `replay.py` gives 355 here (the review: 354), since both policies in it have the second part.

### Checks
- `test_far_crystals` 37, `test_last_seen` 64, `test_snakestones` 76, `test_fetch_stones` 45, `test_pits` 27, `test_over_pits` 32 passed; pyflakes and `git diff --check` clean. Full suite not run. New: 48 s with the crystal out of the picture, one living and one dead, the same decisions until he goes back; round a puddle, mirrored; no cover in poison; the limit of `LastSeen.wait`. The tests for 1 and 2 fail with their fix taken out.
- Replay of live139, 7,305 decisions, 354 by the rule: 362 changed against the second part's choice alone (`replay.py`), 546 against neither part (`replay3.py`), all in the two visits of D_Combat02. live127, 131, 134, 136, 138: none by the rule, none changed (`replay.py`).
- Time, p50 / p95 / p99 in ms, live139: 0.36 / 5.68 / 9.36 without the rule, 0.36 / 5.72 / 8.92 with it. Slowest decision of the rule 26.8 (13.2 before; 24.8 in the review's run): there the walk to a stone gives up and one search for cover takes 20.7 (`slow.py`). Other decisions of the policy took up to 64.7 in that run.

### Uncertain
- The recorded hero does not go where the rule sends him, so the replay cannot show the longer cover; only the simulated floor does.
- A crystal that dies unseen, by a stone still in it, now costs him up to 45 s under cover instead of 18.

## Second review (a fresh Codex session, 30 December)
Taken by the lead, tested, not re-reviewed:
- The search took the cell he stands on for a shelter though poison lay on it. Now no way ends in a danger he knows; it may still begin in one.
- A way already chosen went on to a stone that the game would give back before he got there. Now the time left counts for it too.
