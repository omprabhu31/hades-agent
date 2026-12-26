# 266: Dash out of a Splitter's burst
Status: DONE (Codex: merge after fixes; Grok: do not merge; answered below; live check open)
Owner: Claude (lead)

## Goal
Zagreus no longer stands still while the ten shards of a Splitter's orb go through him.

## Context
- Splitters (`SplitShotUnit`, elite) cost 696 HP in live113 to live116. Of 121 hits with a known burst in live113, live115 and live116, 101 (550 of 652 HP) came from orbs that burst within 100 units of him (`runtime/analysis/266/hits.py`).
- The orb hits him (10 HP) and bursts. Its hit stuns him for 0.2 s. The ten shards (5 HP each) wait 0.2 s where it burst (`EnemyProjectiles.sjson:2756`, `StartDelay`), then go. They all start on him, so one orb costs up to 60 HP, and no step can help: the stun stops walking. The dash is allowed (`RushWeapon` has `CanCancelDisables`).
- The burst is drawn and already in `obs.splitShotEvents` (149). It reached the policy 0.01 to 0.05 s after the burst. The policy answered with a step.
- In three recorded bursts on him he happened to dash 0.04 to 0.08 s after the burst. No shard hit him.

## Change
- `SplitterThreat.shards_in`: when the shards of a burst within 110 units (0.65 scale in y) go through him, and whether the orb itself hit him.
- `HeuristicPolicy._dash_out_of_burst`, before `_splitshot_step`: a dash 0.03 to 0.24 s before that (221 measured that a dash protects from 0.05 to 0.29 s after its decision). It leaves an emergency walk alone unless the orb hit him.
- The safe-heading search of the Longspear dash (221) is now `_safe_dash`, used by both. The spear's ranking is unchanged.

## Not changed, for the user
More than half of the launches he sees are never told to the policy (49 of 79 in live115, 42 of 64 in live116; `why.py`). The launch notice wants the caster within 800 by 400 of the picture's centre, and most of the others stood 400 to 1,000 units above or below it. In Elysium the picture reaches 1,199 by 674, so some of those casters are in plain view. Widening that box is close to the question the user decided for estimated shots (other weapons' boxes stay as they are), so it waits for the user.

## Acceptance criteria
- Replay of live113, live115 and live116 (`PYTHONPATH=. python runtime/analysis/266/replay.py LIVE`): the dash is chosen in time at the bursts that cost him, and little else changes.
- Tests, whole suite, pyflakes; two reviews.
- Live: see the row in `collab/STATUS.md`.

## Report
Replay of the recorded decisions in Elysium, with and without the dash:

| Session | Decisions | Changed | Bursts within 110 units | HP by their shards | Covered by the dash |
| --- | ---: | ---: | ---: | ---: | ---: |
| live113 | 3,415 | 4 | 4 | 150 | 150 |
| live115 | 11,760 | 5 | 7 | 159 | 159 |
| live116 | 8,764 | 2 | 3 | 80 | 80 |

"Covered" means that the first dash is chosen 0.05 to 0.29 s before the shards reach him. The replay is open loop: it can't show where he lands or what the dash is missing for afterwards.

## Reviews
Codex: merge after fixes. Grok: do not merge (as it stood). The lead fixed these; tested, not reviewed again.

- The dash's window had the same name as the bombs' (247), so the bombs' 0.06 to 0.28 s was in force (both). It is `_SHARDS_DASH` now, and both ends are tested.
- The dash could land in a Flame Wheel's blast (Codex) or against a Chariot (Grok). Headings that end there come last. They stay possible: the shards are certain, the ram is not.
- A burst whose shards can no longer be dashed hid a second one (Codex), and the nearer of two bursts decided alone whether an orb had hit him (Grok).
- The input log kept the reason of the walk that the dash replaced (Codex).

Not changed:
- Brimstone beams (Grok): the dash only runs in Elysium, where no Brimstone stands (`EnemySets.lua`).
- A dash at 64 to 110 units, where the orb has not hit him and a step might do (Grok). The two recorded bursts at 93 units, answered with steps, cost 36 and 20 HP. None was cheap, so the dash stays.
- Headings that are only ranked, not refused (Grok): with nothing safe he still takes the least bad dash. All ten shards cost more.
