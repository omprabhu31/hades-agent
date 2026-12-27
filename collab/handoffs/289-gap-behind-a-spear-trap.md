# 289: he paces in front of a spear trap in a gap
Status: IN PROGRESS (offline implementation ready for review; live116 and live validation open)
Owner: Codex (implementation); reviewed by two others

## Goal
When the only way to an enemy leads through a narrow gap with a spear trap (`PhalanxTrap`) in it, he goes through it in one go instead of pacing in front of it for seconds.

## Finding
live117, C_Combat06 at depth 30, 40 to 48 s after the first combat frame: the last enemy, a Soul Catcher, stands still 870 units away; he walks to the gap at about (11100, 13480) and turns back again and again while its butterflies take 60 HP.
The same place cost 95 HP in live115 (25 s, in the visit in which he died) and 18 s in live116. `runtime/analysis/288/pace.py LIVE v` lists such stretches; those at spear traps are all in this room.

Played again with today's code (`runtime/analysis/288/closed.py ROOT CUT T0 LEN SEEDS [-v]`, his own movement on the room's map, the trap by the game's data): with `$PWD runtime/analysis/288/l117.jsonl 39.5 6 1 -v` he needs about 5 s for the gap and then dithers for another second. What shows there:
- He changes between two modes: the planned route through the gap (`approach_pulse`, `reflex_movement`, moves 8 and 7) and a plain walk straight at the enemy (move 5, `reflex_movement` false) that takes him back out of the gap or into the wall (3.3 to 3.7 s). The first is given up for some decisions, probably in `CombatApproach.move` (`agent/env/navigation.py:873`), while the trap is hot or he holds still.
- 0.2 to 0.8 s: he first walks 160 units one way (6), then the same way back (2).
- 5.0 to 5.9 s: 1 and 5 in turns, past the gap, with `_following_approach` false for the 1: another rule turns him round; find out which.

The trap (`EnemyData.lua:26463`): stepping on its trigger (a circle of 100, 120 ahead of it, y scaled by 0.7) starts a pose of 0.5 s, then the spear is out for 0.15 s (12 HP), then nothing happens for 3.5 s. `_phalanx_hot` counts it as dangerous for 1.5 s after the strike. His rules: `_elysium_close_escape`, `_spear_exit`, `_keep_off_spears`, `_phalanx_contains` in `agent/policy/heuristic.py`; the reach was measured in handoff 217.
A player walks or dashes straight through, or sets it off and goes in the 3.5 s after the strike.

## What to do
Find the causes first (print which rule makes each change of heading), then the smallest change that keeps him on his route through the gap. Do not raise his risk under other spear traps: no ordinary step into a strike that is on (217 stays).
Look also whether the same flipping between route and plain walk happens without a trap (cut other stretches of `pace.py` with `runtime/analysis/288/cutraw.py`), but fix only what has the same cause.

## Hard rules
Only what is on the screen is policy input (never `info`). Nothing changes for rooms and traps not concerned.

## Acceptance
- `closed.py` on the live117 cut from 39.5 s and on the stretches of live115 (depth 33, 108 and 116.9 s) and live116, before and after, 5 seeds: seconds until he is within 260 of the enemy, HP to butterflies and to the trap. Wanted: through the gap within 2.5 s of reaching it, no more than one hit of the trap in five runs.
- Replays of three other Elysium rooms with spear traps: which decisions change and why; HP to `PhalanxTrapWeapon` must not become likelier.
- Tests in a new file, each failing without its change. Suite in four parts and pyflakes clean.

## Live check (lead)
`pace.py`: seconds of pacing at `PhalanxTrap`, base 46 s in seven visits of C_Combat06 (live115 to live120); HP by `PhalanxTrapWeapon` no higher.

## Implementation report

The supplied live117 reproduction matched the heading changes. A return-branch
trace against base `1f23b945` identified three causes.

- At 0.2–0.4 s, 1.8–1.9 s and 3.0–3.7 s, the ordinary search was still pending
  but released movement at the widened-search fallback in `CombatApproach.move`.
  `_choose_combat` then sent the hero straight towards the enemy, taking him
  away from the detour. This also happened before the spear was triggered.
- At 2.4–2.5 s the spear pose sent him back to safety. At 4.3 s the same escape
  rule sent him sideways after the spear had already struck. The general
  escape reflex still treated its trigger as hot during cooldown.
- Past the gap at about 5.1–5.7 s, `_fetch_stone` alternated eastward pickup
  steps with westward enemy pursuit. At 4.4–4.8 s it also replaced route or
  pursuit steps and interrupted approach state.

### Changes

- `agent/policy/heuristic.py:10052` and `:13126` identify the approach in
  `C_Combat06` from a visible, enabled spear with facing less than 350 units
  away. `agent/env/navigation.py:1248` allows up to 12 search holds there,
  including when the search has widened.
- `agent/policy/heuristic.py:10131` lets the approach continue once the
  visible strike has finished. The pose, the transition from pose to strike,
  and the first 0.15 s of the shot still count. The late guard against
  walking back into a drawn strike remains in force.
- `agent/policy/heuristic.py:12222` defers combat Bloodstone pickups near the
  spear so they cannot reverse the approach.
- `tests/test_spear_gap.py` covers the bounded hold, strike boundary and
  pickup behaviour. Removing the three behavioural changes in a scratch
  copy produced three targeted failures and four passing controls.

### Offline replay

Five seeds (0–4) per case, up to 10 s from the cut start or first contact
within 260 units of the initial target. Times were identical across seeds
in each case. Damage is mean modelled HP per run up to that stopping point.

| Cut | Seconds to 260, before → after | Butterfly HP, before → after | Spear HP, before → after |
| --- | ---: | ---: | ---: |
| live117, depth 30, 39.5 s (supplied cut) | 6.86 → 3.71 | 24.6 → 1.2 | 0 → 0 |
| live115, depth 33, 108 s | 6.17 → 5.25 | 10.8 → 16.2 | 0 → 0 |
| live115, depth 33, 116.9 s | 5.86 → 3.63 | 14.4 → 1.2 | 0 → 0 |
| live116, depth 29, 53.8 s | timed out → timed out | 0 → 0 | 0 → 0 |
| live116, depth 29, 74.6 s | timed out → timed out | 0 → 0 | 0 → 0 |
| live116, depth 29, 79.1 s | timed out → timed out | 0 → 0 | 0 → 0 |

For the supplied live117 cut, within the passage's x band (11025–11300),
the first decision samples at y ≥ 13480 and y ≥ 13590 moved from 2.4 and
4.6 s to 1.2 and 2.4 s. The measured time between those samples fell
from 2.2 s to 1.2 s. No seed modelled a spear hit. With a shorter warm-up
from a fresh raw live117 cut, time to contact was 5.73 → 3.93 s and butterfly
HP was 13.8 → 1.2. Warm-up affects the exact numbers.

The live116 target was a Splitter, so the zero butterfly HP there reflects
the absence of a Soul Catcher. Its trace repeatedly showed a completed search
with no route (or a cached failure), followed by direct pursuit and recovery.
The pending-search hold addresses a different branch. All three cuts still
failed to reach the target. At live115 108 s the earlier contact coincided
with more modelled butterfly hits, so faster contact does not establish
lower damage in that cut.

The three four-second spear controls had identical actions and simulated
poses at every decision, with zero modelled `PhalanxTrapWeapon` HP before
and after. They fall outside the `C_Combat06` gate.

| Control | Start | Paired decisions | Changed decisions |
| --- | ---: | ---: | ---: |
| live115 C_Combat02, depth 30 | 12.1 s | 185 | 0 |
| live115 C_Combat05, depth 30 | 12.2 s | 185 | 0 |
| live116 C_Combat01, depth 28 | 24.2 s | 190 | 0 |

Also cut the `pace.py` stretches with no nearby trap in live116
`B_Combat05` (54 s) and `C_Combat11` (38.2 s). The former alternated
Asphodel route/search and bank decisions with ordinary combat. The latter
alternated direct, in-reach and planned movement with ranged responses.
Neither trace hit the widened dry-search release responsible for the
live117 reversal. The comparisons had 380 and 365 paired decisions,
respectively, with no changes.

### Model and checks

- `runtime/analysis/289/closed.py` is a private copy of the supplied model.
  It adds return-branch tracing and a first-contact measurement, keeps
  replaying when the encounter has no Soul Catcher, and checks the
  trigger ellipse and strike reach from the brief and 217. It seeds
  visible initial trap phases from the recording, uses a 4.15 s
  trigger-to-trigger interval (0.5 + 0.15 + 3.5), retains known trap
  geometry for simulation when its facing goes off screen, and exports
  simulated attack cues only on rows with a visible facing.
- The replay uses recorded enemy paths and observation availability,
  approximate movement and dash timings, and seeded butterfly trajectories.
  It does not simulate the Splitter's damage or the game's full collision,
  projectile and knockback behaviour. The zero spear damage and timing
  improvements are model results. Independent review and live validation
  are pending.
- `bash runtime/analysis/219/part.sh K 4`, run serially for K = 0, 1, 2, 3,
  passed with 1,416, 1,714, 1,195 and 1,014 tests respectively, plus
  10 skips and one expected failure in part 0.
- `python -m pyflakes scripts agent` and `git diff --check` passed.

## Reviews
**Antigravity (`64fab519`): merge. Grok: merge after fixes.** Fixed by the lead and tested, not re-reviewed:
- *Any of the room's ten spear statues counted as the gap* (both): now the two at the passage only, by the ids of the map, and only their spent spears are passed.
- *He could wait with an enemy in reach* (Grok): then he does not wait for the search.
- *Holds used up elsewhere were missing at the gap* (Antigravity): with the two statues only, holds beside the others no longer count.

The closed loop on the fixed version (`289/closed.py ... 12 5 -arrival`, five seeds; seconds until he is at the enemy, HP a run by butterflies + spears), base > new:

| Cut, start | seconds | HP |
|---|---|---|
| live117, 39.5 | 5.7 > 3.9 | 13.8 > 1.2 |
| live117, 40.0 | 4.2 > 3.4 | 4.2 + 12 > 0 |
| live117, 41.0 | 3.6 > 2.2 | 4.2 + 12 > 0 |
| live115, 108 | 6.2 > 5.3 | 10.8 > 16.2 |
| live115, 116.9 | 5.9 > 3.6 | 14.4 > 1.2 |
| live115, 117.4 | 5.5 > 6.1 | 9.0 > 13.8 |

Four of six starts are better and two worse; together 80 > 32 HP. The three cuts of live116 stay open: there the search finds no way at all.
## Live check
Pacing in C_Combat06 (`runtime/analysis/288/pace.py`; base 60 to 95 HP a visit in live115 and live117, 18 s in live116): three visits, pass if no stretch beside the passage is over 5 s; revert if a spear hits him there more than once a visit.
