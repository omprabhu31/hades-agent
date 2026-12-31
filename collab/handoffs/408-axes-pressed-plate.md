# 408: to a cure pool past axes whose plate somebody stands on
Status: DONE (live check open)
Owner: Codex (measurement), Claude (lead, the change)
## Goal
Poisoned, he reaches a full cure pool in the Styx's axe rooms also while a brute stands about on their plate, and is not hit by the axes for it.
## What happened
live149, second attempt, D_Combat02 (depth 44): 261 HP lost to an elite brute's poison, left with 20. In the costliest spell (114 HP in 7 s) a full pool was 600 to 900 units off all the time. `runtime/analysis/397/noway.py live149 D_Combat02` shows why he did not go: `_way_to_pool` found no way, and it was the trap zones alone that shut it (without them a way of about 500 to 800 units; puddles did not matter). `walkgraph._axes_rest` was false: somebody stood within 110 of the plate, or an axe had swung in the last 2 s, so each of the twelve axes had its circle of 160.
The same gap was seen in live123 (44 HP) and live126 (82 HP) and left alone (309, 324), as an axe takes 30 HP.
## What may be wrong with the rule
- In that visit somebody stood at a plate in 333 of 2,054 looks, but the axes swung only four times in 108 s (`runtime/analysis/397/axes.py`, 7.3, 38.0, 61.9 and 81.5 s). So a plate seems to set them off once when it is stepped on, and not again until everybody has left it (`AIResetDistance = 110`, EnemyData.lua:26335-26365; plate 0.2 s, axe 0.3 s before the blow, plate cooldown 2.0 s).
- If so, the danger is about 0.5 s after somebody steps on, and the time just after a swing is the safest of all, while the rule now treats it as the most dangerous.
This is the lead's reading of one visit, to be tested, not assumed.
## Wanted
1. Measure over every recorded visit to a Styx room with an `AxeTrapTrigger` (logs up to live149; older ones are `.zst`, see AGENTS and handoff 250): each swing, the time since somebody stepped on the plate, whether anyone had stood there since the last swing, gaps between swings, and swings that nobody seen explains (somebody out of the picture). How often is a swing not preceded, within about 0.7 s, by a step onto the plate that he could see? Hits of him by an axe, and where he stood.
2. Only if that bears it out: the axes also count as at rest while whoever is on the plate has been there longer than the wind-up (with a margin from the data), and after a swing until it can come again. What needs memory (how long somebody has stood there) must reach both callers that matter, the policy's way to a pool and the guards that turn his steps (the navigator), and must give them the same answer. The plates keep their circle. Rooms whose axes swing by themselves stay as they are.
3. Tests; a replay of the recorded poison spells in axe rooms: with a way before and after, and changed orders in the looks where he is not poisoned (there should be few, or a reason).
4. Live check with pass and revert marks.
## Hard rules
Visible information only: feet and swings count only as drawn in the picture; nobody unseen may be used, also not that somebody unseen presses a plate. If a plate is out of the picture its state is unknown and the axes are not at rest on its account (state how it is today and keep it).
## Scope
`agent/macro/walkgraph.py`, `agent/policy/`, tests, this handoff's Report. Not `mod/`, `scripts/`, STATUS, LOG, README, AGENTS. "No change, and here is why" is a full result.
## Report

**Finding: keep the existing guard.** The records support a usual wind-up, but a plate can remain visibly occupied for longer than that and still be followed by a swing. A recent sweep also does not certify the state of the other plate. The few poisoned looks where both plates could be judged gave no sustained opening for the 114 HP spell.

### Archive measurement

`runtime/analysis/408/cut.py` scanned 104 archived live logs through live149, streaming the compressed files. It found 60,824 looks in 37 visits across 26 sessions: 20 visits to D_Combat02 and 17 to D_Combat06. The separate capture check covered the other archived observation logs. Its only additional match, `clear126`, is identical to the live126 cut (`check_cases.py`). live150 was excluded.

`measure.py` and `report.py` date each axe from the game clock minus `firedAgo`, deduplicate by axe ID and group fires within 0.15 s. A swing counts as visible when at least one firing axe's centre is in the recorded picture within 0.15 s of the timestamp. For an observed entry the whole 110-unit plate disc must be inside the camera rectangle with a further 25-unit inset, and successive looks must be at most 0.15 s apart. An entry is the first sampled empty-to-occupied transition. A new visible foot on an occupied plate is counted separately. Camera bounds and sampled feet are proxies for what was drawn, so a missed entry gives an unknown trigger. No plate row carried a fire timestamp.

- 38 swing groups, of which 35 were visible. There was a visible empty-to-occupied transition in the preceding 0.7 s for 23 of 35. Of the other 12, four had a new visible foot on an already occupied plate and eight had neither cue. For none of the 35 did the camera cover every plate throughout that window.
- Among the 20 visible swings with an earlier swing in the same visit, somebody was seen at a plate in the interval before 18 and nobody was seen at one before two. The 20 recorded inter-swing gaps overall were 2.313 to 30.972 s. The shortest was live135 D_Combat02:44, with a fresh visible entry on the same plate before both swings. That minimum is an observation, with no guarantee about another plate or a future gap.
- In live123 a swing followed the hero's last observed entry by 0.716 s. In live133 a plate had been visibly occupied for 2.167 s when its nearby axes swung. A second Rat Thug joined 0.543 s before the swing and the hero lost 30 HP. Continuous occupancy is insufficient evidence for a release. These timings cannot assign which exact foot triggered a swing.
- In live149 the four swing groups began at 7.082, 38.054, 62.174 and 81.793 s of game time from the first recorded look in the visit. Two had recent visible entries, 0.650 and 0.510 s before the swing. At the last swing, a Rat Thug Elite was visible on a plate, but its continuous occupation could not be dated. This is the costly visit in the brief with long periods of visible occupation, so it supports investigating the guard but cannot certify a safe crossing.
- Five recorded `AxeTrapWeapon` hits cost 30 HP each. Hero positions below come from the closest look, within 0.026 s of the damage timestamp. Distances are to the nearest axe centre, which need not be the one that struck. Two hits were sampled beyond the 160-unit sweep circle of even the nearest axe.

| Visit | Game seconds into cut | Hero position | Distance to nearest axe | Poisoned |
| --- | ---: | --- | ---: | --- |
| live127 D_Combat06:49 | 51.477 | (10811.1, 10270.2) | 186.6 | No |
| live133 D_Combat02:44 | 47.291 | (9595.7, 12235.0) | 152.3 | No |
| live135 D_Combat02:44 | 65.359 | (10321.1, 12204.8) | 198.4 | Yes |
| live143 D_Combat02:43 | 42.321 | (11168.2, 12497.0) | 138.8 | No |
| live148 D_Combat02:44, second visit | 66.957 | (10509.1, 12159.4) | 82.1 | No |

### Cure-pool replay and decision

`routes.py` and `route_report.py` replay pool visibility, puddles, gas and `_way_to_pool` on the recorded path, with a fresh plan for each sampled pool. The comparison removes only the axe sweep circles and keeps plates and poison hazards. It gives the geometric benefit available from an opening, without predicting movement, damage or a cure.

- 113 poison spells. At the first look with an eligible pool in each spell, the current code found a route in 80 of 112, versus 81 of 112 with the sweep circles removed. Only live123 gained a route in this first-look comparison. All four first looks in live126 had a route in both conditions. The trap guard was active for just one poisoned look in that visit, and no swing was logged.
- In live149 the current planner found ways in 55 of 89 quarter-second samples with an eligible pool, compared with 85 of 89 with the sweeps removed. For the 114 HP spell (`check_cases.py`, spell 9), the corresponding counts were 10 of 24 and 23 of 24.
- Across the archive the current guard was active in 597 poisoned looks. Both plate discs could be seen in only ten of those. Eight showed continuously observed occupation of at least 0.7 s on a plate, all in live149. Five of those eight had an eligible pool and removing the sweeps opened 980 to 1,028-unit routes during a span of just 0.222 s in spell 6 (21 HP). The three such looks during the 114 HP spell had no eligible pool. All ten full-visibility guarded looks were at least 7.124 s after a swing, so they provide no opening immediately afterwards.

There is no policy or navigator change and no changed order to attribute to this handoff. Today `_axes_rest` ignores an out-of-picture plate's disabled flag and uses its existence as map knowledge. The flag therefore cannot by itself open or shut a way. This investigation did not treat an out-of-picture plate as empty or use its state to justify a new opening.

### Checks and live gate

- Archive extraction, timing and route replays ran under the shared lock. Scripts and outputs are in `runtime/analysis/408/`.
- `-m pytest -q -p no:cacheprovider tests/test_resting_axes.py` with the Styx geometry: 22 passed.
- `-m pyflakes scripts agent`: clean.
- No live check is due for this report-only result. For a future candidate, first show a sustained way to an eligible pool during an affected poison spell, with both plates accounted for by visible cues. Then apply handoff 250's live marks to the affected opportunities: pass if at least half of the doses with an eligible pool within 900 and a way end at a pool, with at most one axe hit in ten plate rooms. Revert if those marks fail over that same sample, or if a hit is traced to a sweep the new rule removed. The geometry outside the 160-unit guard and the trigger identities behind the unexplained swings remain unverified.

## The lead's change after that
Codex's finding stands: no rule can tell from the plate that the axes will not swing. What the same records do give is how seldom they do: 39 swings in 3,346 s of these rooms, 7 of them in the 334 s in which he was poisoned (`runtime/analysis/408/rate.py`), and five hits on him in 37 visits, 30 HP each. The change only acts while the old guard was up, 32 s of that poison, and swings cluster there: within the next 2 s of 14% of it (Claude's review, `review-claude/cond.py`). So a crossing of 2 s costs at most about 4 HP on average, if every such swing caught him; poison takes 8 a second and more, 16 in the same time, and 114 in the spell of live149. (The first version of this text had 1.3 HP, from the rate over all poisoned time.)
- `walkgraph._axes_rest`: while he is poisoned, axes that wait for a plate count as hanging still, whoever stands on it and whenever they last swung. The plates keep their circle; axes without a plate stay as they are. It needs no memory and reads only his own poison, which the HUD shows, so the policy and the navigator agree.
- Tests: the rule, its two exceptions, and a way to a pool while they swing. The test for a new plan when the zones change now shuts the way by itself.
### Checks
`runtime/analysis/408/poolwalk.py` (the tool of 250 on the cuts: from each start of poison the policy walks by itself for up to 8 s; enemies and swings as recorded, they do not react to him), code before and after, 23 sessions with such rooms since live121, 19 of them with spells:
- At a pool within 8 s: 72 of 87 spells before, 74 of 87 after. Of the spells whose start is the same in both, four now reach it (live123 3729.4, live132 2059.0, live139 5215.5, live149 4611.0) and one no longer does (live141 2339.5: a way of 570 units in place of 1,320, on which the recorded enemies' dodges push him back). live149 4625.2 takes 1.7 s, before 7.3.
- An axe swung within 200 units of him in three spells, before in one.
- The costliest spell of live149 is not helped from its start in this model (4588.2: brutes, not axes).
So the gain is in few cases, those in which the room is shut; elsewhere it makes no difference on average.
### Live check
`runtime/analysis/408/live.py LIVE`: per visit to a room with a plate, the axe hits, those while poisoned or up to 1 s after, and the spells with a pool within 900 that ended at one. Base (live121 to live149): 84 of 99 such spells ended at a pool; one axe hit while poisoned in 24 rooms with poison. After ten rooms with poison: revert at three such hits or more; at two go on to twenty and revert at four; else pass if at least eight of ten spells with a pool near ended at one. Look at each such hit, and at each spell of over 40 HP.
### Reviews
Codex and Claude (fresh sessions): both merge after fixes. Taken by the lead, tested, not re-reviewed: the test of a way while they swing showed a swing the policy did not count, so it passed without the change (now after a look at rest, and a second one with a brute on the plate; both fail without it); the cost of a crossing; the live marks and a script that can score them.
Not taken: Codex's narrower rule (the exception only for a planned way to a pool, the guarded way first). By Claude's count it would change 3 of the 32 s, the policy's way and the navigator's guard would disagree again (the fault of 250), and a guarded way first would have been 750 units longer in live141, over a second of poison for an axe worth at most 4 HP. Known and accepted: he may also fight inside a sweep while poisoned, and when the poison ends inside a circle he steps out of it, back in with the next dose.
