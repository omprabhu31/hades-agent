# 257: stuck behind a pillar on the way to an enemy (C_Combat06)
Status: DONE (Codex and lead; Antigravity: merge after fixes, done below; Grok twice: do not merge, answered below)
Owner: Codex
## Goal
On the way to an enemy he has seen, he goes round an obstacle instead of walking to and fro on one spot.
## Context
- live115, C_Combat06, depth 33, his last 16 s (from about 109 s after the start of the room): one enemy left, an ordinary Soul Catcher (`FlurrySpawner`) at about (9900 to 10270, 12690 to 12890). He stayed at about (9050 to 9350, 13540 to 13670) behind the pillar at (9100, 13480), alternating up-left and up-right, and lost his last 90 HP to its butterflies (52 hits by then).
- There is a way, and he had walked it earlier in the same visit: left round the pillar by about (8950, 13400), then up the passage by (9200, 13200) and (9450, 13000). The floor between him and the enemy in a straight line is a gap without floor.
- The Soul Catcher is out of the picture there, so the policy has its last seen place (`agent/env/last_seen.py`, 234) or a `SearchPlace` row.
- `runtime/analysis/256/map.py LIVE ROOM DEPTH TAIL OUT.svg` draws the map with his path; `runtime/analysis/256/catcher.py LIVE ROOM DEPTH ROOT` shows whom the policy goes for on the recorded frames. `runtime/analysis/249/poolwalk.py` is a closed loop with recorded enemies, walls and the real policy that you can adapt (put yours under `runtime/analysis/257/`, git-ignored).
- The routes: `agent/env/navigation.py`, `agent/macro/planner.py`, and the combat route code in `agent/policy/heuristic.py` and `agent/policy/unstick.py`. 206, 207, 212 and 214 are earlier faults of this kind.
## Rules
- Only what a player can see (hard rule 5): a wheel, Shade or Soul Catcher out of the picture has no present place, only the one he last saw. No hidden values.
- Find the cause first (which code chooses up-left, which up-right, and why neither keeps the way round), then fix the cause, not this one room.
- Dodges keep going before the way; no change to dashes over gaps or lava.
## Scope
`agent/`, one test file, this file. Not `mod/`, `scripts/`, STATUS, LOG or other handoffs.
## Acceptance criteria
- Closed loop from at least five recorded frames of those 16 s: before the fix he stays within 300 units, after it he comes within 600 units of the Soul Catcher in under 6 s.
- Replay of live114 and live115 (applied inputs, `runtime/analysis/256/replay.py` shows how): the share of decisions that change, by region, and an explanation of any change where he was not stuck.
- Decision time: mean and 99th percentile in that room before and after.
- `python -m pytest -q` on your tests and `tests/test_elysium.py`; pyflakes clean on `scripts agent`.
## Report
### Cause and change

In live115 at frame 106627 (108.729 s into combat), `CombatApproach.move` abandoned a valid walking route after two applied up-left pulses made under 8 units of projected progress. The map accepted the heading near (9074, 13552), but the observed hero stopped there. The route already led left through (9037.5, 13537.5), (8987.5, 13487.5) and (8987.5, 13412.5). The suppression interval gave control back to `_choose_combat`, which walked up-right towards the remembered Soul Catcher across the gap. `UnstickPolicy` then rotated that intent left at frame 106641 and right at frame 106671 in the next cycle. At frame 106683 the planner again had the left-hand route. Every repeated stall discarded the route before a different checked heading could take it round the pillar.

`CombatApproach` now keeps a dry walking route at this stall threshold and excludes the stalled heading near the observed stopping point. It tries the existing terrain- and hazard-checked alternatives, including after a partial sidestep. The exclusion expires beyond one nominal walk step from the stopping point. If no viable heading remains, the existing fallback and suppression apply. Dodges still take precedence. Asphodel, mapped lava and routes containing a takeoff retain their original stall behaviour. The change uses the previous applied heading and visible hero displacement. Target selection still uses the existing last-seen and search rules.

### Closed-loop check

`runtime/analysis/257/closed.py` warmed the policy with recorded observations and applied inputs, then ran both revisions from each frame below. It integrated the policy and navigator's own chosen inputs. The map alone let the baseline walk through the spot, so near the pillar the model used the nearest recorded response for the same applied heading within 18 units and at least 1 s apart. Elsewhere it used map collision and a held-input model. The recorded moving enemy's current coordinates below were used only as a scoring reference. Observations still go through the policy's on-screen and last-seen filters.

| Start frame | Baseline maximum displacement over 6 s | Baseline closest to recorded enemy | Updated time within 600 units of recorded enemy |
| --- | ---: | ---: | ---: |
| 106633 | 239.8 | 991.6 | 3.781 s |
| 106667 | 238.1 | 991.7 | 2.816 s |
| 106687 | 245.8 | 1040.0 | 3.038 s |
| 106713 | 237.0 | 1045.5 | 4.931 s |
| 106775 | 199.6 | 1046.0 | 4.269 s |

The model reuses the recorded enemy and HP timeline. It verifies simulated movement and access around the pillar. Live collision response, damage and survival remain open.

### Applied-input replay

Both revisions used the same recorded observations and geometry. The replay fed back the movement and button actually sent after each decision. The table counts any change in the policy and Unstick result, before the live navigator applies it. Regions come from the recorded biome.

| Region | live114 changed / compared | live115 changed / compared |
| --- | ---: | ---: |
| Tartarus | 392 / 12,361 (3.17%) | 135 / 14,154 (0.95%) |
| Asphodel | 0 / 14,567 (0%) | 0 / 12,527 (0%) |
| Elysium | 315 / 7,097 (4.44%) | 459 / 11,760 (3.90%) |
| Styx | 20 / 895 (2.23%) | |
| Total | 727 / 34,920 (2.08%) | 594 / 38,441 (1.55%) |

In live115 C_Combat06 at depth 33, 181 of 1,160 decisions changed, including 114 of the 152 decisions in the final 16 s. Across both runs, all changes followed a route stall in the same room visit. Of these, 278 decisions in live114 and 283 in live115 followed an applied step that had already gained at least 8 units along its heading. The retained route was still steering those later decisions, or the different route and input history had changed the subsequent fallback.

There were 19 button changes in live114 and 14 in live115, all casts or normal attacks. For example, after the hero made 55.37 units of forward progress at live114 frame 31608, the retained route kept him walking instead of trying the fallback cast. At live115 frame 36934 the route kept the upward heading and deferred the swing after a 28.2-unit step. It then chose a stationary swing at frames 36938, 36940 and 36942, where the old replay still walked. The recorded input history is shared by both sides, so these identical follow-on attack recommendations are separate replay decisions. Per-visit and per-button output is in `runtime/analysis/257/comparison.txt` and `runtime/analysis/257/attributes.txt`.

Neither replay changed any dash decision or aim sector. A separate, sequential room-only pass timed the policy and Unstick on the same 1,160 C_Combat06 decisions. Mean and 99th percentile were 0.602 and 3.464 ms on 4720cbd4, and 0.623 and 3.497 ms on this branch. In the final 152 decisions the mean and 99th percentile went from 0.586 and 5.381 ms to 0.652 and 6.573 ms.

Run `python runtime/analysis/257/replay.py TAG live114` and the same command for `live115`, then `python runtime/analysis/257/closed.py`. Use `PYTHONPATH=runtime/analysis/257/baseline` for 4720cbd4 and `PYTHONPATH=.` for this branch. Append `room` to the live115 replay for a room-only timing pass.

### Checks

- `python -m pytest -q tests/test_combat_approach.py tests/test_elysium.py tests/test_held_walk.py` passed all 114 tests. The new dry-route regression fails on 4720cbd4 when the route is dropped after the stall.
- The first full-suite run found three Asphodel stall-timing failures on test maps with no baked lava. After preserving the Asphodel stall rules, the full suite ran in three file groups and finished with 4,835 passed, 13 skipped and one expected failure.
- `python -m pyflakes scripts agent` and `git diff --check` passed.

## After Antigravity's review (lead)

- **An endless loop:** a sidestep is longer than the radius within which a stalled heading stays out, so he could go to and fro between two spots without the old fallback ever running (500 ticks in the reviewer's room, where main got there in 37). After six headings tried within 200 units (`MAX_DETOURS`, `DETOUR_PROGRESS`) the route is given up as before. With three, one of the five starts below stayed stuck.
- **Stalls that are no walls:** 123 of 140 stalls in live114 and 82 of 110 in live115 followed a cast, special or attack that held him. Within 0.5 s of the first decision after a press the old rule applies. A hit does not count as such: with it, two of the five starts stayed stuck, because the butterflies hit him all the time.
- A new target forgets the headings left out, a dodge keeps them, and a route with a dash over a gap ignores them.

| | live114 | live115 |
|---|---:|---:|
| decisions changed, Codex's version | 727 of 34,920 | 594 of 38,441 |
| now | 76 | 267 (most in Elysium: 243) |

The five starts of the closed loop give the same times as in the report above (2.82 to 4.93 s to within 600 units of the Soul Catcher).

## After Grok's review (lead)

Grok read Codex's version (6e4e1b31), before the fixes above, and said "do not merge". Its cases on the version now, over the decisions that still differ from main (`judge.py` and `worse.py` in `runtime/analysis/257/`):

| Finding | Now |
|---|---|
| later steps of a kept route go into pits and walls | headings that a wall or pit blocks at the 50-unit step: live114 14 on main, 0 now; live115 114 on main, 2 now (at the guard's reach 21 and 134, now 0 and 11). The test `test_no_heading_tried_after_a_stall_leads_into_a_pit` fails if the route does not know the pits |
| a kept route holds back swings in melee | the live114 frames no longer differ from main. In live115 (Theseus and Asterius, frames 36934 to 36942) one swing goes and three come; over both runs two go and five come |
| casts dropped | none of the frames named still differs. Three casts go in C_Combat06 at depth 27 (24859, 24863, 24877), pressed on main while he stood at the pillar |
| any two short steps count as a stall | not within 0.5 s of the first decision after a press |
| headings left out are not forgotten on a new route | forgotten with a new target and after 200 units, ignored on routes with a dash |

## After Grok's second review, of 064bbecd (lead)

Grok still said "do not merge". Each point looked at on the recordings (`why.py` prints who chose an action):

- **Swings held back (live115 36934, live114 77828): right, fixed.** Both swings hit; at 77828 the Shade went from full health to 3%. The map has a wall there that the game does not see (`los` was true). A stall with the enemy in reach and in the game's line of sight now drops the route as on main. Test: `test_a_stall_beside_an_enemy_in_sight_lets_him_swing`.
- **Casts (live115 24859, 24863, 24877): nothing lost.** No enemy lost health in the 1.5 s after them.
- **Headings (25005, 25163, 106871): not from the route.** At 25005 and 25163 the combat code chooses the same on both versions and Unstick puts a sidestep in its place; it changes sides each time, so an earlier difference turns its side round. 106871 is the direct way to the enemy, which main also takes three decisions before. Over all changed decisions far fewer headings are blocked than on main (table above). Unstick asks only the pit guard, not the walls; a separate task.
- **The cap starts anew after an excursion of 400 units:** intended, 200 units are progress.

## Live check

No stand of over 10 s on one spot (within 300 units) with an enemy left, no dodge and no hit landed, outside Asphodel (`runtime/analysis/212/stands.py`); revert if two rooms outside Asphodel run out of time with him walking to and fro.
