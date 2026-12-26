# 234: enemies out of the picture are where he last saw them
Status: DONE, review findings fixed (234b), awaiting re-review
Owner: Claude sub-agent; lead: Claude
## Goal
The policy no longer uses the present place, facing, health or existence of an enemy of which nothing is in the picture (hard rule 5). It uses what a person would: where it was last seen, and after that a search of the room.
## Context
- `CueView` (`agent/env/camera_view.py`, handoff 162) already takes away the attack cues of such enemies, and `CueView.off_screen(id)` (233) says whether nothing of an enemy can be in the picture. "Positions stay", its header says: that is the gap. The scorer of dodges, the escape from lava and Megaera's orbit no longer use them (233); walking towards a target, choosing one, routes across lava, and everything else still does.
- How often it matters, live111 and live112 (share of the time in fights): some enemy in the picture 86 to 100%; only enemies out of it 2.2% in Tartarus, 3.9% in Asphodel, 0.9% in Elysium, none or next to none in boss rooms. Of that, enemies never seen yet: 0.9%, 0.5%, 0.5%. When only unseen ones are left, they are off the last seen place by 148 units in the median, 362 in the upper quarter, 623 at 90%, 1.7 s after he last saw them. In 5 to 19% of the time some are in the picture and others are not.
- The user allows any computation an average person can make from what is on screen: remembering a place and carrying a seen movement on for a short while are fine.
- Enemy ids are reused, and a row that is gone means the enemy died (or the room changed). A person sees an enemy die only in the picture. A death out of the picture may be used only as far as the screen shows it: the fight ends (doors, reward) or, for bosses, the bar.
## Wanted
1. One place where it happens, before anything decides on the observation: the heuristic, the navigator, `Unstick`, and whatever else gets the enemies' rows during a fight (find them all; list them in the report). The logging, the reward and `info` keep the true rows.
2. An enemy out of the picture keeps a row with its last seen place, facing left out, health as last seen, and a mark. If it was seen moving, its place may be carried on for a short time (justify the time).
3. If that place is in the picture and it is not there, or it was never seen: it has no known place. While other enemies are in the picture, or have a known place, it is left out. If none is left, he searches: the reachable part of the room he has not had in the picture for longest, near first. The room's map is fair knowledge (a player learns the rooms). Find the simplest way that works with the existing walking and lava routes, and that can not get stuck: a search that fails must move on to another part, and it must never stand still under fire.
4. Code that reads "row gone" as dead, or keeps clocks by id, must go on working: look at each use of ids of enemies not in the view (`lost_sight`, `off_screen`, spawners across lava, rooted enemies, the Hydra's heads, `_spawner_deferred`, the walk graph's targets).
5. Enemies that do not move (spawners, traps with a health bar, the Hydra's heads) keep their last seen place without a limit.
6. A short spell at the picture's edge must not make targets flicker: use the box of `off_screen`, which is wide.
## Scope
`agent/env/camera_view.py` or a new module beside it, `agent/policy/heuristic.py`, `agent/env/navigation.py`, `agent/env/combat.py`, `agent/policy/unstick.py`, `scripts/run_agent.py` only where the rows are handed over, tests, this handoff. Not the mod, AGENTS.md, STATUS.md, LOG.md, README.md.
## Acceptance criteria
- Tests that fail without the change: an unseen enemy's true place changes nothing in the decision; the last seen place is used; the place is in view and empty; never seen; the search moves on and ends; reused ids; a spawner across lava; without `obs.view` everything is as before.
- With every enemy in the picture the decisions are the same as before (compare old and new over made-up fights with a fixed seed).
- `python -m pytest -q tests` (in three or four parts) and `python -m pyflakes scripts agent` pass.
- Honest numbers only. The lead replays recorded sessions afterwards.
## Report
Branch `fix/234-remembered-places`, from 60a7cfbd. Not run in the game or on recordings.

### Design
`LastSeen` (`agent/env/last_seen.py`) rewrites the enemies' rows once per decision in `HeuristicPolicy.act`, straight after `CueView`. A replay through `act` therefore includes it. The bridge's rows, the reward, the logs and `info` are untouched.
- **In the picture** (the wide box of `off_screen`): the row as it is. If that holds for all, the same `obs` object goes on.
- **Left the picture:** a row with the last seen place and health, `lastSeen: True`, `los: False`, no facing and no cues, whatever has become of the enemy. A boss's health is current. See 234b for when it goes.
- **The place is empty:** once it is in the picture proper, or he stands within 240 units, the row goes. The gap between the two boxes (165 units, 200 below) stops flicker.
- **Never seen:** no row.
- **Falls:** a row that is gone counts as a fall only if its last place is in the picture proper. In the strip beyond the edge a fall and a step out look alike, so the enemy stays remembered.
- **Search:** with no row left, one made-up row (`SearchPlace`) stands at a part of the room. The ordinary approach walks there, over lava too. The part is the one longest out of the picture less the way to it, near where he last found nobody, his own bank first. It starts at once if somebody got away, or after 1.5 s if all fell before his eyes. It never starts while a spawn circle is exported.
- **It ends:** a part is left after 6 s within 150 units (6 s more for each failure in a row, at most 18) or after 20 to 36 s in all. A known place is set aside after 18 s, or 45 s in all, for 10 s, doubling each time. It is not forgotten, so spawners need no list of names.
- **Its own `CombatApproach`** for each part, so that a search spends none of the enemies' route budgets.
- **No picture from the bridge:** before the first one of a visit all is as before. Later both the last picture and one of its size round the hero count (234b).

Different from the brief: seen movement is not carried on. The brief left it open, I have no measurement to justify a time, and the search starts near the last place anyway.

### Readers of enemy rows
| Reader | Gets now |
| --- | --- |
| Everything in `HeuristicPolicy` from `_observe_frame` on: target choice, routes, dodges, `_petrify_shots`, Splitter, saws | The rewritten rows |
| `lost_sight`, `off_screen` | Also true for `LastSeen.lost`: enemies seen before and not since, dead or not. Bow Shades, bolts, blades, spears and Rakers keep their clocks by it |
| Bombers' death blast (`_death_lob_sources`) | No blast for a row that went because its place was empty |
| Casts: `can_cast`, the cast from a stall, the far Crush Shot, `_reachable_lava_target` | Never at a remembered place |
| `_spawner_pursuit`, `_spawner_deferred`, island progress, stuck recovery, `_leave_ledge` | The rewritten rows. A remembered spawner stays the target |
| `Navigator.adjust` (is there any enemy, for spawn circles) | `known_enemies`, handed over by `Unstick`, `run_agent.py` and the env. None means the bridge's rows, as before |
| `Unstick` | Reads no enemy rows |
| `agent/learn/dataset.py` (teacher) | Through `act` |
| `HistoryEncoder` (learned policies) | **Still the true places.** Out of scope, and it would change the trained networks' input |
| `run_baseline.py`, `eval_policy.py` | The policy is covered, but their navigator still gets the bridge's rows |
| Reward, `_outcome`, metrics, `ShotView` | True rows, on purpose or by their own gates |

### Checks
- Suite in two parts (two processes were the limit): 1,552 passed, 94 skipped; 2,351 passed, 116 skipped. The skips include tests that need the room maps in `runtime/`, which I was not to read. pyflakes clean.
- `tests/test_last_seen.py`: 39 tests. With the view switched off in the policy 15 fail; the others test the view itself or things that also held before.
- **Old against new**, 150 made-up fights with a fixed seed: 12,000 decisions with every enemy in the picture and 12,000 without `obs.view`, all identical (movement, button, aim, flags, path).
- **What he can't see:** two policies got the same picture and different enemies out of it (moved, gone, winding up, or one more). 178,200 decisions in made-up Tartarus, Asphodel and Elysium rooms, none different. A short version is in the tests.
- **Walks in made-up rooms** (54 units a step, camera centred on him, 0.1 s decisions). The longest stand was 1.6 s, the wait before a search. No step ended in lava.

| Room | Result |
| --- | --- |
| 5000 x 2000, enemy 4400 away, never seen | in the picture after 11.8 s |
| 2000 x 5000 | 8.6 s |
| Wall with a gap | 15.4 s |
| One lava channel; two | 12.2 s; 15.3 s |
| Lava too wide to cross, enemy beyond | not found in 160 s; he keeps moving on his own bank |
| Remembered spawner over lava | 3.9 s |
| No map, open room; no map, wall with a gap | 66.7 s; not found in 90 s |

- Cost: 13 microseconds for an ordinary frame with 8 enemies. The slowest whole decision during a search was 51 ms.

### Open
- **Only recordings can show** how often he now goes to a last place or searches, and how decisions change. **Only a live run can show** whether he finds enemies as fast as before, on the real maps with a clamped camera.
- **One change with no enemy anywhere:** after 1.5 s without a known enemy or a spawn circle he starts to walk, also between waves. Waiting only when there really is none would use hidden knowledge. The 1.5 s fits the lead's measurement: in live110 to live112 no enemy row was left with `combat` on 243 times. A spawn circle came within 1.25 s at most (median 1.0), an enemy without one within 0.71 s, the end of the fight within 0.22 s. The other times above are guesses.
- Without a room map the search is poor. I could not check which rooms lack one.
- `obs.spawns` is not gated by the picture: a circle out of it still tells him where an enemy will come, and holds the search back.
- An ordinary enemy that turns invisible in the picture counts as fallen, as before. A boss does not (234b).

### 234b: the review's findings
Branch `fix/234b-boss-bars`, from c67a6b81 (230 and 234 merged). Not run in the game or on recordings.

1. **Boss bars.** `boss_bars` takes id, name and health of every boss from the bridge's rows before `LastSeen` rewrites them, with no place or facing. The Call's forecast reads those. A boss's place still comes only from a row in the picture. He counts as dead when his bar is gone beside another boss's, not because his last place is empty.
2. **A moving camera.** `pictures` in `camera_view.py` is the one convention for `CueView.off_screen` and `LastSeen`. Without `obs.view`, an enemy is out of the picture only if it is out of both the last picture and one round the hero. Taking a drawn enemy near him for an unseen one is the dangerous error, and the wider answer avoids it. `cue_box` stays the stricter of the two, since there the error is to use a wind-up that was not drawn. No place counts as empty without a picture, unless he stands at it.
3. **A boss gone unseen.** The bridge sends no row and no other sign of the bar. So a boss whose row goes while `combat` is on lives, unless another boss has a bar. He looks for him at once, also while spawn circles are drawn. If the whole room is in the picture he walks about in it. Ordinary enemies are as before.
4. **The Call with `obs.view`:** new tests in `tests/test_call.py`.
5. **Remembered and search rows as targets:**

| Use | Result |
| --- | --- |
| `_surge` | Excluded now |
| `_call_press` | Already excluded |
| Casts | Already excluded |
| `_leave_ledge`, `_observe_stuck` | Kept on purpose: he must also get free while he searches. A row that goes restarts the stuck clock, no more |
| `_nova_worthwhile` | Needs `los`, which these rows do not have |
| Sword | Reach is 240, and a place that near is dropped |
| `_safe_to_fire` | Kept: a remembered enemy inside an urn's blast can still justify a shot at someone else that hits the urn. Its check of the hero's own safety does not use the targets |

Checks:
- Suite in two parts: 1,808 passed, 132 skipped; 2,259 passed, 78 skipped. pyflakes clean.
- With one fix undone at a time, the related tests fail: bars 3; the two boxes 1 in `LastSeen`, 2 in `CueView`; the unseen boss 4; the walk in a room in sight 1; the surge 4. Finding 4 is tests only.
- c67a6b81 against this branch: 12,000 decisions with all in the picture, 12,000 without `obs.view` and 4,800 with a Call and a boss in the picture, all identical.
- Different hidden (ordinary) enemies: 238,000 decisions, none different.
- The walks above give the same times. 24,000 decisions beside remembered places the picture had just left and 2,775 during searches, with five loadouts: no button pressed.

Open:
- A boss who turns unseen beside another boss with a bar counts as dead until he shows again. The bridge would have to send the bar.
- After the last boss dies he starts to search until `combat` goes off (0.22 s at most in the lead's data).
- Only a live run can show how the search does against Hades.

### 234c: the second review
On the same branch, after 6f2cfca9. Each point was checked against that commit first.

1. **Boss bars: already fixed** in 234b. The bars carry id, name and health. Armour and shields are left out, because `_observe_bosses` does not read them.
2. **The search row as an enemy: right** for `_evade_ranged` (its aim) and the way out of lava (the source of danger). Both now skip `lastSeen` rows; `_surge` already did. `_leave_ledge` and `_observe_stuck` keep it: without it he neither tries to leave a ledge nor forgets failed routes while he searches (two tests).
3. **The cast reach for remembered places: right.** `cast_range` and `reach` use the attack range there. The Crusher retry in `_retry_lava_approach` had the same fault and is fixed too.
4. **Clocks: right.** Under a screen or while loading they stand, a missing row says nothing, and unseen places stay hidden. A fight is on only if `room.combat` is true. If a frame lacks the field, he forgets what he knew.
5. **Search without a map: the fault is real, the remedies did not help.** With the camera held at the room's edge he found nobody in any of seven made-up rooms (100 s or more each).
   - Tried: 300 or 600 units beyond the pictures, a cone of 60 or 90 degrees, lapsing after 400 units or never. At best one of the seven was found. With the camera centred on him, a narrower or lapsing cone was worse (open room: 66.7 s, then 115 s or not found), and the distance made no difference.
   - Now: if he is more than 150 units off the picture's middle, the camera no longer follows him, so the room ends on that side. Places straight beyond it come last. Found in five of the seven with the camera held (8.7 to 42.5 s). With the camera centred, five of seven as before.
   - The distance is 300 now, so that fewer places lie outside. The cone is unchanged.
6. **The shared clock: left as it is.** A new id can not reset it: an enemy enters the list only by being in the picture, which restarts everything anyway. A timeout does put all places aside, but the target choice has gone round them by then, and one at a time would hold him up to 18 s for each.

Checks:
- Suite in two parts: 1,822 passed, 132 skipped; 2,259 passed, 78 skipped. pyflakes clean. `tests/test_ledge_exit.py` is among the skips where it needs the real map.
- `tests/test_last_seen.py` has 58 tests. Each change undone alone fails at least one.
- c67a6b81 against this branch: the same 28,800 decisions as in 234b, all identical.
- Different hidden enemies: 219,800 decisions, none different. The walks with a map give the same times.

Open:
- The rule for the room's edge assumes that the camera follows him wherever it can. In an L-shaped room it may put a reachable part last, never out of the list.
- Two made-up rooms with walls across them are still not found without a map.
- The first decision after a screen counts whatever `elapsed_frames` it brings.

### 234d: the lead's fixes after the last re-check
Antigravity's re-check of 234c said merge after fixes. Taken, tested, not re-reviewed:

- The first decision after a screen adds no time (the open point above).
- The side on which the camera was held costs as much as 40 s out of the picture (12,000 units of way), no longer 100,000: the camera may have been held for another reason, so that side is not left out for good.
- An enemy counts as fallen only if its place is well inside every picture of the decision, not just one of them.
- Of a boss out of the picture only the bar's share (`hpFrac`) is current, not armour or shields.
- Not taken: a frame without `room.combat` forgets what he knew. The bridge always sends that field.

Checks: suite in four parts, 899, 1,140 (10 skipped, 1 xfailed), 1,236 and 1,045 passed, pyflakes clean; one test sharpened after it (63 passed in its file; with the old 100,000 it fails). Real maps, two seeds: the enemy on his own ground found every time (58 in Tartarus, 16 in Asphodel, 36 in Elysium; medians 2.8, 6.6 and 3.7 s), across lava 12 of 12, no lava entries. Not found: 0 of 4 in Tartarus and 0 of 2 in Elysium, where the enemy stood on a part without a way for him. Replay of live113: 620 of 34,581 decisions differ, in 92 spells.
