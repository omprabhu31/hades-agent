# 234: enemies out of the picture are where he last saw them
Status: IN PROGRESS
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
(owner fills in)
