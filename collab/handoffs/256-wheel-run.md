# 256: running from a Flame Wheel until the dash is ready
Status: DONE (Codex; Grok twice and Antigravity: merge after fixes; the last fixes tested, not re-reviewed; live check open)
Owner: Codex
## Goal
When his dash is spent and a Flame Wheel (`ChariotSuicide`, `ChariotSuicideElite`) still chases him, he runs on and is not caught before the dash is ready again, also with two or three wheels.
## Context
- 240 (`collab/handoffs/240-flame-wheels.md`) gave him a dash through an arriving wheel. In live114 6 of 15 wheels still hit him (limit for a revert: 0.35 over 20 wheels). Five of the six were rams in one C_Combat04, 50 HP.
- `runtime/analysis/255/wheels_live114.txt` (made by `wheels.py` beside it) has every decision of that fight: time, his place, his movement and buttons, and for each wheel its id, distance, facing and the age of its pose. HIT marks the blasts. What the lead sees in it:
  - 5441.03 he dashes; from 5441.46 to 5441.67 he stands still in three decisions while two wheels come from 214 to 89 units; hit twice (5441.76, 5441.87). The dash would have been ready at about 5441.88.
  - 5448.44 he dashes; to 5449.47 he runs, and the gap shrinks slowly (150 to 115 units in 0.6 s, a wheel is only a little faster than he is); at 5449.58 he turns back towards the wheel and is hit at 5449.66, although the dash should have been ready by then.
  - 5427.68 he dashes; to 5428.44 he changes direction at nearly every decision while a second wheel comes from 590 to 67 units; hit at 5428.50.
  - 5432.14 he dashes; hit at 5432.81 after direction changes and one decision standing.
- So: find for each of the five which rule gave the standing still, the turn and the zigzag, and why the ready dash was not used at 5449.5. These are the lead's readings of the log, not proven causes.
- Facts: he walks 540 units a second; a dash starts 0.052 s after its decision, protects for 0.24 s and is ready again after 0.85 s; wheels run at about 592 (elite 639) units a second, turn 520 degrees a second and chase for up to 6 s. A decision comes about every 0.105 s. The log's `spent` rows in `inputs.jsonl` show slower ones.
- `runtime/analysis/240/sim.py` simulates wheels against the real policy.
## Rules
- Only what a player can see (AGENTS.md, hard rule 5): rows marked `lastSeen` or named `SearchPlace` are no threats.
- Rams of real Chariots, arrows, spears, bolts and orbs keep their place in the order.
- He does not run in circles for whole fights: a lone wheel is still broken or dashed through as in 240.
- Nothing changes in rooms without a Flame Wheel.
## Scope
`agent/policy/heuristic.py`, `tests/test_flame_wheels.py`, this file. Not `mod/`, not STATUS, LOG or README.
## Acceptance criteria
- For each of the five recorded hits: the rule at fault, and what the new code orders from the dash to the hit.
- Simulation (240's, 96 starts): hits per wheel before and after for one, two and three wheels, normal and elite, at 0.105 and 0.15 s, with swings landed and time to clear beside it. No case worse by more than 5 points.
- Replay `runtime/analysis/233/cmp.sh OLD NEW live114 1`, run in its folder: differences only in rooms with wheels.
- `python -m pytest -q tests/test_flame_wheels.py tests/test_elysium.py` and pyflakes clean on scripts and agent. The lead runs the whole suite.
## Report


The wheel guard now starts a checked run while the dash recharges and a visible pursuer can close within half a recharge. It accounts for nearby pursuers together and favours the current heading when it still opens space. It reroutes a blocked Sword Shade sidestep only after leaving the visible attack line and while the new step stays outside it. The existing dash and close blast checks still have priority at imminent contact.

### Five recorded hits

These are applied-input counterfactuals on the recorded positions. Times are game seconds. Each sequence starts with the dash and lists the new outputs through the last decision before the hit.

| Hit | Cause in the baseline replay | New orders |
| --- | --- | --- |
| 5428.50 | At 5427.915 the wheel guard judged contact 0.29 s away and let the ordinary approach turn left towards wheel 3. The next close escapes ranked current blast clearance and changed headings as the wheels closed. By 5428.438 both blast-improving headings failed terrain clearance. | Dash down-right, walk down-right twice, down, down-right, down-left, right, then hold. The early left turn and final unchecked approach are gone. |
| 5432.81 | The non-urgent wheel guard vetoed a rooting cast at 5432.349 and a stationary swing at 5432.452, leaving the approach's down-right movement and then its zero movement. The close blast escape steered the remaining steps. The baseline replay's dash was down-left while the recorded dash was up-left. | Dash down-left, walk down-left, left twice, up-left, up, up-left. The run replaces the reversal and stop. |
| 5441.76 | A Sword Shade's pre-attack reflex chose the 5441.035 dash and the up-right sidestep. By 5441.458 the sidestep had run out of checked floor. The ranged guard kept the hero still at 5441.458, 5441.559 and 5441.670 as wheels 13 and 11 came in. It certified zero headings in each decision. | Dash up-right, walk up-right, right at 5441.243 and up at 5441.354, then hold at the three recorded trapped positions. The earlier two walks turn off the blocked route while staying outside the Sword Shade's attack line. |
| 5441.87 | Same sidestep and ranged hold. At 5441.780 there was one ranged-safe heading, up-left, but it failed the wheel's blast clearance check. Wheel 11 was still closing while the dash recharged. | Same dash and walks through the first hit, followed by the ranged hold at 5441.780 on the recorded pose. |
| 5449.66 | The post-dash approach turned up-left at 5448.649. The dash was ready from 5449.262. At that decision the candidates failed terrain, pits or wheel 16's projected landing risk. At 5449.581 the only terrain-and-pit-clear dash landed in wheel 17's blast. No blast-clearing walk passed terrain, and the ordinary approach returned up-left. | Dash down-right, walk down, down-right twice, right three times, down-right four times, then hold. This replaces both turns back towards wheel 17. |

### Simulation

`runtime/analysis/240/sim.py ROOT 96` ran once per final revision, serially, with both collision modes from 240. It updates the wheels and hero in closed loop. The forward-reach mode also lets a wheel trigger in its forward contact shape. Contact-only mode uses the script's default near-contact trigger. Times are mean seconds per fight, capped at 12 s. Swings are mean landed swings per fight. Alive counts are totals at the cap.

| Collision | Wheel | Decision (s) | Wheels | Hits per wheel | Swings | Time (s) | Alive |
| --- | --- | ---: | ---: | --- | --- | --- | --- |
| Forward reach | Normal | 0.105 | 1 | 13/96 → 13/96 | 0.54 → 0.54 | 0.834 → 0.834 | 0 → 0 |
| Forward reach | Normal | 0.105 | 2 | 31/192 → 36/192 | 1.08 → 1.08 | 1.508 → 1.597 | 0 → 0 |
| Forward reach | Normal | 0.105 | 3 | 64/288 → 74/288 | 1.25 → 1.25 | 1.786 → 1.985 | 0 → 0 |
| Forward reach | Normal | 0.15 | 1 | 3/96 → 3/96 | 0.42 → 0.42 | 0.825 → 0.825 | 0 → 0 |
| Forward reach | Normal | 0.15 | 2 | 25/192 → 24/192 | 0.80 → 0.80 | 1.544 → 1.647 | 0 → 0 |
| Forward reach | Normal | 0.15 | 3 | 51/288 → 43/288 | 0.95 → 0.95 | 1.818 → 2.061 | 0 → 0 |
| Forward reach | Elite | 0.105 | 1 | 15/96 → 15/96 | 0.54 → 0.54 | 0.835 → 0.835 | 0 → 0 |
| Forward reach | Elite | 0.105 | 2 | 39/192 → 46/192 | 1.08 → 1.08 | 1.607 → 1.755 | 0 → 0 |
| Forward reach | Elite | 0.105 | 3 | 65/288 → 73/288 | 1.23 → 1.23 | 1.825 → 2.048 | 0 → 0 |
| Forward reach | Elite | 0.15 | 1 | 3/96 → 3/96 | 0.42 → 0.42 | 0.825 → 0.825 | 0 → 0 |
| Forward reach | Elite | 0.15 | 2 | 25/192 → 24/192 | 0.79 → 0.79 | 1.531 → 1.675 | 0 → 0 |
| Forward reach | Elite | 0.15 | 3 | 53/288 → 41/288 | 0.93 → 0.93 | 1.800 → 2.061 | 0 → 0 |
| Contact only | Normal | 0.105 | 1 | 73/96 → 68/96 | 0.54 → 0.54 | 1.871 → 1.714 | 0 → 0 |
| Contact only | Normal | 0.105 | 2 | 136/192 → 124/192 | 1.10 → 1.18 | 2.852 → 2.890 | 0 → 0 |
| Contact only | Normal | 0.105 | 3 | 226/288 → 188/288 | 1.38 → 2.08 | 3.580 → 4.279 | 0 → 0 |
| Contact only | Normal | 0.15 | 1 | 23/96 → 23/96 | 0.42 → 0.46 | 2.259 → 2.315 | 0 → 0 |
| Contact only | Normal | 0.15 | 2 | 91/192 → 79/192 | 1.20 → 1.73 | 3.985 → 4.625 | 0 → 0 |
| Contact only | Normal | 0.15 | 3 | 176/288 → 130/288 | 2.01 → 3.10 | 5.204 → 5.875 | 0 → 0 |
| Contact only | Elite | 0.105 | 1 | 74/96 → 67/96 | 0.54 → 0.54 | 1.603 → 1.643 | 0 → 0 |
| Contact only | Elite | 0.105 | 2 | 161/192 → 150/192 | 1.08 → 1.08 | 2.522 → 2.864 | 0 → 0 |
| Contact only | Elite | 0.105 | 3 | 253/288 → 245/288 | 1.23 → 1.47 | 3.180 → 3.738 | 0 → 0 |
| Contact only | Elite | 0.15 | 1 | 52/96 → 23/96 | 0.42 → 0.42 | 2.502 → 1.865 | 0 → 0 |
| Contact only | Elite | 0.15 | 2 | 115/192 → 87/192 | 1.42 → 2.40 | 4.122 → 4.843 | 0 → 9 |
| Contact only | Elite | 0.15 | 3 | 189/288 → 143/288 | 2.18 → 4.56 | 5.197 → 6.531 | 8 → 24 |

The largest hit-rate regression was 3.65 percentage points, within the five-point limit. Contact-only elite groups at 0.15 s took longer with multiple wheels and left more alive at the cap. Earlier candidates failed the hit-rate limit and were discarded.

### Replay and checks

- The first replay attempt hit a `ValueError` on the recorded `call` button. The 233 comparator uses the learned-policy button tuple, which omits it, and launches both revisions concurrently even for one part. I ran the same applied-input comparison serially in `runtime/analysis/256/replay.py ROOT live114`, with the full combat button tuple and the same map and trail data for both revisions. It compared 34,920 combat decisions. All 17 changes were movement changes in the live114 wheel visit, `C_Combat04` at depth 27. Zero changes occurred outside wheel visits.
- `python -m pytest -q tests/test_flame_wheels.py tests/test_elysium.py` passed 50 tests. `python -m pyflakes scripts agent` exited cleanly. Both ran in the `hades` environment.
- Live survival and fight duration remain open. The recorded-position replay establishes the decisions above. It cannot propagate either detour into the later recorded trap poses or establish whether a hit would have been avoided. The lead has the full-suite check.

## After live115 (lead)

live114 and live115: 30 wheels gone, 14 with a hit (0.47), over 240's revert mark of 0.35. Of the 11 blasts, 10 came 0.67 to 1.22 s after a dash, 7 of them while the dash was recharging: he dashes through, the wheel turns round and reaches him again.

The simulator of 240 refused a dash pressed 10 ms early at exactly 0.105 s a decision, which the game hardly ever does (1 of 78 at the Hydra in live115). It still refuses 224 of 8,406 presses, 5 to 30 ms early (Grok), on both versions alike. `runtime/analysis/256/sim3.py ROOT 200` steps with live115's own decision times (and 0.15 s), counts the policy's clock in game frames and uses the measured speeds (592 and 639), contact only. Hits a wheel, 4,800 wheels each:

| Floor | main (240) | 256 |
|---|---:|---:|
| half open, half boxed in by 240 to 650 units | 2,253 (0.469) | 1,987 (0.414) |
| open (`sim3open.py`) | 1,520 (0.317) | 1,033 (0.215) |

Main's 0.469 is close to the game's 0.47. Fights last 4.28 s instead of 3.98 on the mixed floor and 6.26 instead of 5.78 on the open one. Tried and dropped: keeping away for the whole recharge (0.419 and 0.227).

With the forward-reach collision model instead, which the game's hit rate does not support, 256 is no better than main: 855 against 847 of 4,800 (Antigravity).

Changed since Codex's version, after Antigravity's review: a run already under way is checked for walls, bolts, orbs, pits and other blasts like any other step; with wheels all round him he takes the checked step that keeps the most room instead of standing still; the reroute of a blade dodge applies only to that dodge's own walk. He stands still only when every heading is blocked. The simulator has no walls that the policy knows, so it hardly shows these changes (1,985 and 1,033 hits).

Left as it is: while the dash recharges, a wheel within 0.425 s takes precedence over a strike. In the simulation no fewer swings land for it.

Open: on open floor 721 of the 1,033 hits left are wheels that his own sword breaks beside him.

## Live check (replaces 240's)

20 wheels gone, counted anew (`runtime/analysis/240/wheel.py`): pass at 0.25 with a hit or less; at 0.35 or more both 240 and 256 go; between them 20 more; also if fights with them get longer by a quarter.
