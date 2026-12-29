# 327: the Hydra's roars, the side heads' first
Status: DONE, merged (reviewed by Antigravity and Codex); live check open
Owner: Claude (implementer)
## Goal
Fewer HP lost to the waves of the Hydra's Wavemakers, without fewer swings a minute at the heads.
## Context
- Over live118 to live121 and live123 to live127 (`runtime/analysis/307/hits/LIVE.jsonl`, room `B_Boss01`, 14 visits): `HydraRoar` 442 HP in 42 hits in seven sessions, nearly all by a **side head** (`HydraHeadWavemaker`); `HydraRoarVolleyLeft`, `Right`, `InsideOut`, `HydraRoar2`, `HydraRoar3` by the main head (`HydraHeadImmortalWavemaker`) together about 565 HP. No other attack of the Hydra costs as much.
- 197 dealt with the main head's roars (direction, volleys joined late, fans at the head); its rule for due roars has never been checked live (`_HydraRoar`, `_hydra_due_roars` in `agent/policy/heuristic.py`). Read 127, 128, 155, 157, 184, 197, 297 first: much has been tried, 184 has the side heads.
- The game's data: `EnemyData.lua`, `Weapons/*.sjson`, `Projectiles/*.sjson` (read only).
## Questions, in this order
1. Each side head's roar: how many waves reach him, how many hit; was the head in view, was its pose read, was there a lane, what did the policy do (dash, walk, swing), was the dash ready, how far from the head was he? Put the 42 hits into classes with counts.
2. The same for the main head's volleys, more briefly. Do the due roars of 197 do what they should (its live check: fans that hit within 250 units; does he leave the head for no fan in more than 1 of 5)?
3. What would a rule save for the largest class, and what would it cost in swings?
## Scope
`agent/policy/`, `tests/`, this file. Not the mod, not other handoffs, STATUS, LOG or README.
## Acceptance criteria
- A cause with counts before any change. No change if none is worth it: say so with the figures.
- A model or replay with numbers on sessions not used for tuning (tune on at most half of them); swings at the heads a minute; dashes into lava.
- Hard rule 5: only what is on screen or was seen; no hidden timers; a head out of view gives nothing.
- Tests that fail without the change; pyflakes clean; p99 of a decision not more than 1 ms up.
- A live check with base, pass and revert bars.
## Decision (lead, 2026-12-29)
The implementer may edit `agent/env/shot_view.py` for `HydraRoar` only: all six gates of 163 as they stand, the plain box (810 by 350) and not the wider one, first the log check on existing logs (they count as a session that only logs, as in 196), then a clip check in at least two fights. The main head's Roars stay out of the code. Scope widened to `scripts/shot_rows_replay.py`, and later the same day to `scripts/shot_probe_report.py` and its tests: the project's own check must pass before a weapon gives rows.

## Report
Scripts and outputs: `runtime/analysis/327/claude/`.

### 1. The side heads: why they hit (`classes.py`)
| Class | live120 to live127 | live112 to live115 |
| --- | ---: | ---: |
| Head out of view when it fired | 24 hits, 261 HP | 24 hits, 258 HP |
| At the head, under 0.3 s after the launch | 6, 61 | 8, 72 |
| A second hit within 0.65 s of one before | 4, 36 | 1, 11 |
| In view and followed, no dash asked | 3, 33 | 2, 19 |
| In view and followed, dash asked but not ready | 3, 29 | 1, 11 |
| In view, not followed | 2, 22 | 1, 11 |
| All | 42, 442 | 37, 382 |

The policy had no sign of the waves of the first class. In most of these hits the dash was ready.

### 2. The main head
live118, live120, live124 and live126, 59 hits, 592 HP: followed but no dash asked 21 (218 HP), head out of view 21 (222), followed, asked and ready 6 (52), second hits 5 (43), not followed 4 (41), at the head 2 (16).

197's live check (`due.py`, open loop, eight sessions; live118, 120, 124 and 126 had a main Wavemaker): 11 due Roars, and a launch followed all 11. 7 of 22 fan hits came within 250 units of the head (live105: 3 of 10 hits of all kinds). Keep the due Roars.

### 3. Where a side head's wave flies
- **Direction.** The head stops turning to him 0.5 s before the launch and turns on again as it fires. The facing in the launch row is often the later one: right within 1 degree for 136 of 244. Where he was 0.5 s before, flattened by 0.65, is right for 239 of 244. The drawn facing 0.05 to 0.25 s before the launch is right for all of 242; 0.05 s after it, for 134 of 240.
- **Speed.** The start is slower up and down the picture, by the factor 1 - 0.35 |sin|, as for barrels. Fitted on live112 to live115.

**Log check** (`speed.py`; 314 and 417 undeflected deaths at the end of the flight or on a wall, distance error along the path):

| | Median | 90th percentile |
| --- | ---: | ---: |
| live112 to live115 (fitted) | 18 | 31 |
| live120 to live127 (not used for it) | 21 | 31 |
| Limit | 40 | 80 |

Only 6 of these died before 1.9 s; with the rule they are 2 to 3 units off.

**The project's own check** (`scripts/shot_probe_report.py`). At first it failed the weapon (90th percentile 179 to 200), because it had no rule for the slower start. The lead widened the scope to it (2026-12-29). It now knows a weapon marked `floor`, only `HydraRoar`: the fan flattened by 0.65, and a start of 1 - 0.35 |sin| of the drawn direction. It works the place out from the launch and his path by its own code and compares it with the recorded death; nothing comes from `ShotView`. The limits are as they were.

| `HydraRoar` | Launches | Deaths joined | Scored | Median | 90th percentile | Ghosts | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| live120 to live127 (not used for the fit) | 145 | 435 of 435 | 417 | 21.7 | 31.7 | none | log limits met |
| live112 to live115 (fitted) | 115 | 345 of 345 | 320 | 18.4 | 31.5 | none | log limits met |

The deaths left out (18 and 25) were deflected. 414 of the 417 flew for over 1 s, nearly all to the end of their range, so the log says little about the middle of a flight: the clip check covers that. live122 has no such fight.

Other weapons: the script before and after on the whole logs of live122 and live123. Only the `HydraRoar` lines, its new "Side Roar" candidates and the two counts of skipped candidates that include them differ. The scores of the other weapons, nine of them with a model in live123, are the same to the last digit.

**Clip check** (`clip.py`, `mask.py`): the wave's pink within 40 units of the point.

| Fight | Waves | Samples | On the point | Same place 2 or 3 s earlier or later | 130 units off |
| --- | ---: | ---: | ---: | ---: | ---: |
| live121, room 54 | 42 | 652 | 87%, 94% a frame later | 1 to 4% | 20% |
| live115, room 24 | 21 | 262 | 93% | 2 to 7% | 24% |
| live115, room 60 | 31 | 441 | 99% | 1 to 3% | 24% |

The neighbouring waves of the fan are part of the last column.

**Is the plain box enough?** (`warn.py`) live112 to live115: 21 of 37 hits had a row 0.3 s or more before (24 with the wider box, for comparison only). live120 to live127: 15 of 21; the other 21 hits came while he held a boon of Demeter (`chill.py`), and gate 5 refuses all rows then until this weapon has passed a check with one.

### 4. What changed
- `shot_view.py`: `ROARS` (`HydraRoar`, kind `roar`), all gates, plain box, not with a boon of Demeter. New for this weapon only: a fan laid out on the floor and the slower start.
- `roar_waves.py`: follows the rows and measures a wave's speed and direction from them.
- `heuristic.py`: a drawn wave is a lane, with a dash 0.3 s before it arrives. It takes the place of its own one of the three waves followed from a cue. A side head's Roar uses the facing from before the cue.
- `shot_rows_replay.py`: `--roars`. `shot_probe_report.py`: the weapon, and the `floor` rules for it. `tests/test_roar_rows.py`: 38 tests, one of which holds the model equal to the report's; 15 deliberate faults at `dbb74082` and 10 for the review's fixes, all caught.

### 5. Gain and cost
The figures of `dbb74082`; section 8 has those of the present code, with ten starts a fight.

Closed-loop model (`sim.py`): the recorded fights, heads, launch times and map, the hero driven by the policy, only the side heads' waves hurt. Its hit rule gives 5, 7 and 6 hits on the recorded path of three fights with 4, 7 and 4 recorded. Three starts a fight. Boons with Demeter's name are taken out, so that the rows work; live126's boons of hers have other names and stayed, so its fight had no rows. Mean over the fights and its standard error.

| | Hits a fight | Against before | Swings a minute, against before |
| --- | ---: | ---: | ---: |
| Tuning, 9 fights: before | 5.4 | | |
| facing only | 4.0 | -1.4 (0.4) | +0.5 (1.0) |
| all | 2.4 | -3.0 (0.8) | -0.6 (1.2) |
| Check, 10 fights: before | 6.8 | | |
| facing only | 6.2 | -0.6 (0.3) | +0.1 (0.4) |
| all | 4.5 | -2.4 (0.5) | -3.0 (1.7) |
| Check, boons as recorded, two starts: all | 5.0, before 7.0 | -2.0 (0.7) | -2.5 (2.2) |

**The goal of no fewer swings is not shown.** On the check fights they fall from 65.2 to 62.4 a minute. More than half of that is one fight (live124, room 24, -16.8), where the heads are mostly out of reach and the same code gives 25, 162 or 61 swings by the start alone. The other nine average -1.5. The model leaves the heads' health as recorded and lets no other attack hurt, so it favours the dodge.

Open loop, eight sessions (`due.py`): 143 of 25,336 decisions differ by the rows, 630 dashes against 618, none landing on lava. 99th percentile of a decision 1.4 to 1.5 ms, 1.5 to 1.7 without the rows.

### 6. Live check
Over at least 40 Roars of side heads (`HydraRoar` launches), without a boon of Demeter:
- **Base:** 42 hits of 145 launches (29%), live120 to live127.
- **Pass:** at most 20%, and swings a minute in fights with a side Wavemaker not more than 5% lower.
- **Revert** the rows (`**ROARS` in `WEAPONS`) at 29% or more, if those swings fall by 10% or more, or at any dash onto lava that answers a drawn wave. The facing from before the cue can stay.

### 7. Open
- Rows with a boon of Demeter: 21 of the 42 recent hits. They need the check of 282. 3 of the 21 also came with `DemeterRetaliateTrait`, which slows shots and stays out.
- The main head's Roar2: the same stale facing, up to 10 degrees off in the launch row at the 90th percentile (33 launches), and right within 1 degree for all 33 by his place 0.5 s before. Not changed. A volley's first shot opens from the same pose and must be told apart first.
- `ShotView` drops waves at walls of the map that the game lets them pass: in live112 to live115, 129 of its 345 waves ended "at a wall", though only 3 undeflected ones died before 1.9 s. It errs on the safe side and costs some warning.
- The hits at the head within 0.3 s of the launch are not helped by the rows.

### 8. Antigravity's review of `dbb74082` (2026-12-29)
Checked with `track.py`: the policy's waves against `ShotView`'s own, at the recorded decisions of live112 to live115 and live120 to live127 (2372 observations of a wave; 82 more had no single match and are left out).

| Finding | Holds? | Done |
| --- | --- | --- |
| 1. Waves of a fan swap tracks | Yes: 71 swaps; heading over 10 degrees off in 3 observations, 15.4 at most (the review counted every observation, not only decisions) | A row goes to the wave whose expected place is nearest, sideways too, best pairs first, and its age must fit the clock. The heading stays within 5 degrees of the row's. Now 16 swaps, none over 10 degrees, 7.5 at most |
| 2. No dash for a wave just before or on him | Not as a fault that costs hits, see below | Nothing changed |
| 3. A wave that comes back starts at 1000 | Yes: 35 returns, about 300 units/s too fast in the median | Remembered for 1 s without a row; 1 such return left. `ShotView` untouched |
| 4. No slower start for a cue's wave | Yes, by arithmetic: 105 units/s too fast straight up or down | Place and speed use the slower start, side heads only. The main head's Roars are as before |
| 5. `lifetime` in `shot_rows_replay.py` | Yes | `flight(shot.start)` |

**Finding 2.** Of the waves with him in their way at a decision, no dash was asked for in 106 of 135 that were already on him, 3 of 20 that would touch him within 0.05 s, 0 of 24 at 0.05 to 0.1 s and 8 of 121 at 0.1 to 0.3 s (7 of 121 now). Those 7 have him at the lane's edge, 90 to 106 units from its middle, where the rounding decides. By the speed it is reckoned with, a wave in the part left out touches him before a dash protects (a test holds that for all speeds). The proposed two zones were still tried in the model: asking by the wave's place 0.05 s on, landing by its place 0.2 s on. It changes how he plays, but not the hits beyond the noise (last rows of the table), so it is left out. A first try of it changed only the request for a dash and had no effect at all; it is not counted.

**Closed-loop model**, ten starts a fight, no boons with Demeter's name, paired by fight and start; mean over the fights, standard error over the fights in brackets.

| | Hits a fight | Swings a minute | Hits, difference | Swings, difference |
| --- | ---: | ---: | ---: | ---: |
| Tuning, 9 fights: before 327 | 5.34 | 73.7 | | |
| `dbb74082` | 3.04 | 72.8 | -2.30 (0.52) | -0.77 (0.37) |
| now | 3.17 | 72.5 | -2.18 (0.52) | -1.08 (0.27) |
| now against `dbb74082` | | | +0.12 (0.08) | -0.31 (0.31) |
| two zones against now | 3.19 | 72.1 | +0.02 (0.20) | -0.31 (0.28) |
| Check, 10 fights: before 327 | 6.69 | 64.5 | | |
| `dbb74082` | 4.15 | 64.1 | -2.54 (0.40) | -0.46 (0.48) |
| now | 3.68 | 64.8 | -3.01 (0.44) | +0.21 (0.32) |
| now against `dbb74082` | | | -0.47 (0.16) | +0.67 (0.42) |
| two zones against now | 3.56 | 64.9 | -0.12 (0.12) | +0.33 (1.69) |

- The review's fixes gain on the check fights and nothing on the tuning fights. They are kept because the tracks are right now, not for the gain alone.
- **Swings:** on the tuning fights a small cost is now clear, about 1 a minute of 74. On the check fights there is none; the -3.0 of section 5 was noise of three starts.
- The boons-as-recorded row of section 5 was not run again.

Open loop, eleven sessions (live112 to live115, live120, live121, live123 to live127): 361 of 40,530 decisions differ by the rows, 1093 dashes against 1068, none landing on lava. 99th percentile of a decision 1.3 to 1.6 ms, 1.4 to 1.8 without the rows. A launch followed 11 of 12 due Roars of the main head; the one without is in live112 or live113 and is the same with `dbb74082`.

Still open: a wave's first row, when he did not see it leave the head, is taken as 1000 units/s, 280 (live112 to live115) and 510 (live120 to live127) too fast in the median, until 0.15 s of rows give its speed. The dash can come early then. Not in the review and not changed.

## 9. Review by Codex (2026-12-29): merge after fixes
- Fixed by the lead (tested, not re-reviewed): one drawn wave could stand for a lane in the fans of two heads at once, and took its speed from whichever was looked at first. Waves and lanes are now paired one to one over all fans, the best pairs first.
- Fixed: a wave without a row could be taken up again after its second of memory, where nothing had been asked meanwhile.
- Confirmed: leaving out the first review's finding 2 (a dash asked for in all 3 contacts 0.05 to 0.10 s away and 13 of 14 at 0.10 to 0.30 s); the gates on 914 rows (none outside the box or before 0.1 s; six rounded places cross its edge by the rounding); the report's independence and the other weapons' scores.
- The 1,000 units a second for a wave whose launch he did not see stay: over nine paired starts 48 hits and 409 dashes, against 49 and 403 with 600.
- After the fixes three recorded fights (live115, live121, live126) were replayed as logged without an error.
