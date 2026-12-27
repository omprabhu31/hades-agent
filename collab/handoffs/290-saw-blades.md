# 290: Rows for the Temple's saw blades
Status: DONE
Owner: Claude (lead)
## Goal
Fewer hits by the saw blades (`SawTrapWeapon`): 20 HP a hit, 18 hits (360 HP) in live116 to live120, in D_Combat03 and D_Mini01. The policy had no rule for them.
## Context
- Each launcher fires every 3.0 s along a fixed line. It has no pose in the logs, the mod does not report its facing, and it is out of the picture most of the time (in it 4 to 17% of the time in D_Combat03, 45 to 73% in D_Mini01).
- So the same way as for Elysium's ballista (199): a calculated position, which the user allows for a weapon that passes the live check, behind the six gates of 163 section 3. No gate or box is changed.
- Game data: 700 units a second, `BarrelLength` 180, 20 damage, passes through units, dies at obstacles. Its outline is 192 wide and 96 high on the floor and does not turn with its way (`RotateGeometry = false`).
## The check
- **Logs** (`scripts/shot_probe_report.py` on `runtime/analysis/290/cut/`, the eight visits with saws of live116 to live120): 157 launches, all 157 deaths joined, 155 scored; median error 11.3 units (limit 40), p90 19.8 (limit 80); for the 149 long flights 11.8 and 19.8.
- **Clips** (`runtime/analysis/290/clip.py`): crops centred on the calculated middle, up to 32 for each of five visits. Looked at: live116 room 76 (32 of 32 show the blade), live117 room 43 (14 of 14), live118 room 87 (the blade shows in all but about five, where a pillar in front hides it all or nearly).
## Changes
- `agent/env/shot_view.py`: `SawTrapWeapon` in `TRAPS`, kind `saw` (it has its own picture).
- `agent/policy/heuristic.py`: `_shot_zone` takes the row as a lane as wide and long as the outline seen along its way, plus his own size, 4 units and the rounding.
- `scripts/shot_probe_report.py`: the model and its place in part C. `scripts/shot_rows_replay.py --traps` covers it.
## Replay
- Of the 18 recorded hits 14 had a row for 0.37 s or more before (`warn.py`). In three the blade had left the launcher 0.07 s before, right beside him; in one (live117) no blade was flying by the model any more.
- **Closed loop** (`runtime/analysis/290/closed.py`: the real policy on the room's map, blades as recorded, other enemies where they were recorded and harmless), three seeds over all eight visits, 117 starts, 717 s each: **54 hits without rows, 15 with them**; swings with an enemy in reach 447 and 401. Seen in the hits left over: a dash through the tail of a blade close by (hit in its first 0.05 s), and a blade fired right beside him.
## Live check
HP lost to blades in a visit to a room with saws: 360 HP in 8 visits, 45 a visit. After five such visits pass at 22 or less; revert if he loses more HP a minute there than before.
## Later
Keep off the stretch in front of a launcher whose line he has seen, as a player would; the blades come every 3 s.
## Reviews
**Grok (`ce79a5b9`): merge after fixes.** Poses on open floor, with other blades, gas and a Snakestone's fan: no hit.
- *The arrival was reckoned with 844 or 556 units a second instead of 700* (its lane is not as long as it is wide): fixed. It changes nothing in the closed loop: 27 hits in 162 starts (windows of 6 and 8 s, two seeds) before and after, 566 and 565 swings.
- *Hits with a row up.* Seen: he dashes across a blade that is just passing him to get out of the way of the second one, and is touched in the first 0.05 s of the dash. Rare, left. The other hits left over have no row: the blade starts beside him, or the window begins with it on the way.
- *One window of live117 is worse with rows* (0 and 2 hits). Over all windows the rows gain clearly; see also Codex's count below.
- *He dashes where a walk might do*, at 175 to 350 units: with 0.1 s between decisions the walk is just too slow or nearly so; left.
- *Room 73 of live116 shows the blade in few crops*: its HP changes fit two clip offsets about as well (0.85 and 0.84), so those crops prove nothing either way.
**Codex** ran out of usage before its report; its last note: over three seed pairs 68 hits without rows, 15 with them, swings 469 and 471.
**Antigravity (`ce79a5b9`, in Codex's place): merge after fixes.** All six gates held over 1,944 rows of live116 to live120, the live check's numbers came out the same, and with the visits split up rows gave fewer hits at every window length from 5 to 60 s (for example 25 and 11 hits at 5 s, 21 and 6 at 20 s).
- *The arrival at the wrong speed, high*: the same finding as Grok's, fixed after `ce79a5b9`. Its four scenes, in which a walk seemed to be in time and was not, are now tests; they fail with the old arrival.
- *The rounding of the direction is left out behind the blade's middle* (up to 13 units sideways, against 16.5 to spare together with the place's rounding): left, low.
- *A window of `closed.py` can run on into the next visit*: the same for both sides; its own runs with split visits show the same gain.
- *D_Mini13 has saws too* (among the eight visits, no hits).
**Codex (`ce79a5b9`, its report came after the merge, 27 December 2026): merge after fixes.** 68 to 15 hits in its replays, no row early, out of the box or after a blade's end.
- *A dash's landing was checked against where the blade's tail is now, so a dash behind a blade that flies on was given up for a walk* (live118, frame 102803, out of a Snakestone's beam): fixed in 298, with a test. In the closed loop (57 windows of 6 s) 8 hits before and after.
- *The arrival at the wrong speed*: as above, fixed before.
- *The handoff's replay did not name its seeds*: it is seeds 0 to 2 with windows of 6 s in Codex's count; the lead's own settings were not kept.
