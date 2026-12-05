# 060: Leave the Tartarus post-boss room promptly
Status: DONE (merged; Grok and Antigravity signed off after one fix round; verified live (session 059))
Owner: Codex

## Goal
After beating the Fury, the agent should cross A_PostBoss01 and take the stairs to Asphodel within a few seconds of the exit lighting, instead of shuffling near the stairs for minutes.

## Evidence (session 058, heuristic-live058b, 2026-12-05, after the first Megaera win, episode 94)
- Boss room cleared, exit taken in about 5 s. A_PostBoss01 entered at t=1796459699.4; the exit door (id 430000, anchor (7156, 3376.3), reward "Story") lit at 702.4.
- From 706.9 to 846 (about 140 s) the hero moved back and forth inside roughly (6920-7135, 3620-3720), 250-350 units from the door anchor. At 846.9 it reached (7248, 3486.8), a press opened a `Generic` screen at 847.3, and B_Intro loaded at 855.2. Total post-boss room time about 156 s, of which about 140 s was spent near the stairs.
- The run log shows only `door Story`, then `screen open ['Generic']`.
- Earlier, live032 stood 240 s after beating Meg here; the fix then (comment in `agent/macro/driver.py` near "Biome exits: the stairs out of A_PostBoss01") added a far press from up to `DOOR_LAST_RESORT` (450) that runs only after every walking fallback has used its timeout.
- Evidence file in the main checkout's git-ignored runtime: `runtime/analysis/postboss058-obs.jsonl` (3,087 bridge observation lines for this visit; each line is JSON with `t` and `d.obs`: `room`, `hero`, `doors`, `interactables`, `screens`). Walk map: `runtime/geometry/A_PostBoss01.json`. `runtime/door_routes.json` has no A_PostBoss01 entry. The lead gives the absolute path of the main checkout in your task message.

## Context
- `agent/macro/driver.py` `take_door` (line ~2087): straight walk, planner walk, ring points, recorded door route, then the far press for region exits (`region_exit`, `MAX_FAR_PRESSES`, `DOOR_LAST_RESORT`). Each fallback has its own timeout, so the far press only comes after all of them fail.
- `scripts/run_agent.py` calls `take_door` and counts presses that change nothing.

## Hard rules (repeat)
- Visible information only (positions, drawn prompts, door icons). No hidden values.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input to it.
- No absolute home paths in committed files.
- Keep the review of 0d99100 / fa2a05e: a far press must not open the Well, Pool or fountain by mistake (the HealthFountain here is at about (5182, 4161)).

## Scope
May edit: `agent/macro/driver.py`, `agent/macro/planner.py`, `agent/macro/walkgraph.py`, tests under `tests/`. Must not touch: `mod/`, `agent/policy/`, `agent/learn/`, saves, the game, `runtime/` (read only; if a regenerated geometry or route file is needed, put the generator change in code and say what the lead must run).

## Task
1. Establish from the evidence and the geometry why the walks stall 250-350 units from the stairs' anchor (stairs collision, anchor inside unwalkable stairs, planner goal unreachable, ring points off the map, ...). Show it.
2. Fix it in the general mechanism so region exits are taken promptly: for example walk to a reachable goal on the stairs' approach rather than the anchor, or try the guarded far press as soon as the hero is within reach of a region exit and no other use target is nearer, instead of after every fallback times out.
3. Tests replaying this visit against the real A_PostBoss01 geometry (skip cleanly without `runtime/`), showing the exit is pressed within a few seconds of simulated walking, and that the fountain or other interactables are not pressed.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/060-postboss-exit` only. Fill in the Report below.

## Report

The door anchor (7156, 3376.3) lies inside three impassable tile footprints
(486039, 486041 and 486755). From the first lit observation at (5079.4,
4450.3), the room's geometry planner returns no route within 120, 260 or
320 units of the anchor. At 380 units it yields a walk ending at (6937.5,
3662.5). The recording reaches (6982.3, 3648.6), 323 units from the anchor,
4.53 s after lighting. At 20.03 s the hero is still 346 units away. No
recorded door route exists for this room. The old walk kept aiming for a
120-unit radius before trying the far press, so it rejected the reachable
approach and spent time on the remaining fallbacks.

Region exits now use a mapped first approach within 395 units, based on
live032's accepted press at 394 units. The press checks the current lit
door, competing prompts and nearby use targets. The post-boss map also
excludes the Well and Pool bases and the keepsake rack, which the bridge
does not export as use targets. A post-boss far press requires an aligned
map. Close retries and the two-far-press cap still apply.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed
  with 1,049 passed and 25 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  exited cleanly.
- With `HADES_TEST_RUNTIME` set to the main checkout's runtime,
  `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_postboss_exit.py tests/test_walk_planner.py tests/test_bc06_door_route.py`
  passed all 54 tests. The real-map simulation presses within 6 s of the
  first lit frame and checks suppression beside a fountain prompt, a
  nearer pickup, and the Well and Pool bases.
- `git diff --check` passed.

Branch `fix/060-postboss-exit` started from main at `6795654`. Live
transition timing and the game's target selection still need a live check
by the lead. All checks here used recorded observations or simulated input.

### Fix round 1

- The first 395-unit approach and early press now require an aligned map
  in a post-boss room. Other BiomeExit doors use their established approach,
  with a capped far press after walking fallbacks. Real-map simulations
  press the A_Boss01 and C_Boss01 exits within 120 units.
- The far-press guard checks shown use prompts, nearer lit doors and nearer
  blocking pickups. It skips AmmoPack. The ordinary in-range press goes
  through its existing path before the far-press fallback. Tests cover
  in-range presses with pickups, the stairs replay with dropped Bloodstones
  or a passive drop, and far-press suppression beside a prompt or service.
- Real-map simulations cover the mirrored B_PostBoss01 stairs and the
  C_PostBoss01 stairs from the mapped entrances. All three post-boss
  HeroStart cells are blocked in the geometry. From those markers the
  planner finds no route within 450 units, and the straight segment to each
  mapped entrance fails the terrain check. If the door lights while the
  hero is still on the marker, recovery still relies on the existing
  walking fallbacks. Live input and transition timing remain unverified.

Verification used offline tests and read-only geometry.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
  passed with 1,056 passed and 31 skipped.
- The same command with `HADES_TEST_RUNTIME` set to the main checkout's
  runtime passed with 1,071 passed and 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check` both passed.

## Live check (lead, session 059)
Verified live in session 059: two A_PostBoss01 visits, pressed 8.9 s after entry, room left by 16 s.
