# 070: Blocking reward pickup never reached
Status: DONE (merged 2318aee; live check pending)
Owner: Codex

## Goal
After combat, the agent must actually pick up a blocking reward (here a Chthonic Key, door reward LockKeyDrop) instead of pressing interact out of range until the 240 s out-of-combat watchdog ends the batch.

## Context
- Live session live069 (2026-12-06, run dir `runs/20261206T055929Z-heuristic-live069`, obs log `runtime/logs/live069.jsonl`, batch log `runtime/batch_live069.log`; git-ignored). Episode 223, A_Combat09 depth 2, cleared at about 09:24 UTC. Then the batch log shows `collected [('consumable', None)]` six times and `stuck in ('A_Combat09', 2, None, (), False, 1, 0) for 240 s out of combat; stopping`.
- Final obs: one pickup `{'kind': 'consumable', 'blocking': True, 'x': 5410.8, 'y': 5189.4}`; hero at (5413.3, 5148.6), about 41 units away; both doors unlit, `exitsUnlocked` False. The game refused Quit ("Collect reward to safely quit!").
- The lead then sent one 0.12 s down_left walk pulse plus Interact (E): the hero moved to about (5310, 5193) and the key was collected at once; doors lit.
- Relevant code: `agent/macro/driver.py` `collect_pickups` (`MAX_BLOCKING_PICKUP_TRIES` = 6, `collectable_pickups`), the walk/approach helpers it uses, and the caller in `scripts/run_agent.py` around the `collected` print (which prints after `collect_pickups()` returns > 0, even if the pickup is still there).
- Find why the approach stops about 41 units short (e.g. arrival radius, walk-graph/door mesh near the pickup, the pickup sitting next to a door), why each try counts as collected, and what happens after six tries.

## Scope
May edit: `agent/macro/driver.py`, `agent/macro/planner.py` (only if needed), `scripts/run_agent.py`, tests under `tests/`, `docs/knowledge/*.md`, this handoff's Report. Must not touch `mod/`, saves, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `docs/blog-draft.md`, `docs/meg-fights.png`. Do not launch the game.

Hard rules: visible information only as policy input (pickup positions and kinds shown on screen are fine). Per the user, the agent does not walk to dropped Bloodstones after combat. No absolute home paths or personal details in committed files. British English, no em-dashes.

## Acceptance criteria
- Root cause with evidence from the logs.
- The approach reaches interact range of a blocking pickup (including one next to a door), confirms collection by the pickup disappearing, and after exhausting tries it falls back (e.g. different approach headings or a nudge) rather than standing still; "collected" is only printed when something was actually collected.
- Regression tests reproduce the live069 geometry/pose (A_Combat09 if runtime geometry is available, skip cleanly otherwise) and the fallback.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` clean with and without HADES_TEST_RUNTIME.

## Report

Episode 223 cleared A_Combat09 at 09:28:06 UTC according to the run's `episodes.jsonl`. In `live069.jsonl` frame 222481, the hero settled at (5413.3, 5148.6), 40.9 units from the key at (5410.8, 5189.4) and 32.9 units from the nearest door. The exact key ID (2000210) remained at the same coordinates through frame 227918. The A_Combat09 geometry aligned to the two observed doors, accepted the hero's position within the 60-unit arrival radius and returned an empty plan from that pose. The old macro consequently treated every subsequent approach as complete at the same position, pressed interact, and incremented the collection count without checking the pickup. Batch log lines 1283–1289 record six false collections followed by the 240-second watchdog stop. At the six-try cap the pickup was filtered out of the macro's attempts while remaining visible and blocking the exits.

The manual step reached (5310.3, 5193.3) in frame 227922, about 100.6 units from the key. The key disappeared in frame 227932 after the manual interact, `exitsUnlocked` became true in 227936, and both doors were lit by 228124. The map gives sight from both poses, and the successful press came from farther away. The trace establishes that the initial pose failed, but it does not identify which engine interaction check rejected it.

- The driver keeps the close approach for the first attempt. If it fails to collect a blocking item, it tries up to eight distinct poses around the visible pickup using the existing guarded walker and capped walk budgets. It reads the settled pose before pressing and checks that the target is still present and within nominal use distance. Attempt and pose order reset on the next room visit.
- Collection now requires the target ID to disappear on a newer observation of the same visit. The runner logs the confirmed count and preserves the shop's separate handling of a press and its retry. Dropped Bloodstones continue to be excluded.
- The runtime replay uses the recorded key and door positions, the aligned room map and the delayed movement simulator at 1×. It reproduces the stationary failed press and confirms collection when the simulated hero reaches the side used by the manual recovery. Other tests cover bounded attempts, stale or incomplete observations, room transitions, shop retries and runner logging.

Verification, with `HADES_RUNTIME_DIR` denoting the main checkout's runtime directory.

| Command | Result |
| --- | --- |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | `1151 passed, 72 skipped in 16.26s` |
| `HADES_TEST_RUNTIME="$HADES_RUNTIME_DIR" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | `1207 passed, 16 skipped in 31.40s` |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0, no output |
| `HADES_TEST_RUNTIME="$HADES_RUNTIME_DIR" /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0, no output |
| `git diff --check` | Exit 0, no output |

Live game confirmation and independent review remain open. If all eight alternate approaches fail on a still-blocking pickup, the existing room watchdog remains the final stop.

### Lead notes (2026-12-06)

- Codex implemented 1567bb8. Review rounds: Claude (APPROVE with P2s) and Antigravity (P1 god boons stay in the loot list about 1.8 s after the press), fixed by the lead in 1fc3f94; Antigravity (P1 wait not scaled by speed, P1 any screen confirmed) and Grok (P1 ring stop nearer the door counted as collected, P2 a missed press left by a lit door), fixed in 40d913c, 0ba5d13 and 6fd62c6; Antigravity (P2 retry unpinned, P3 door gate only for blocking pickups), fixed in 7c1da1a. Final: Grok APPROVE (6fd62c6), Antigravity APPROVE (7c1da1a). Main after merge: 1,250 passed / 10 skipped / 1 xfailed.
- Next live session: confirm a blocking pickup next to a door is collected from a side where it is nearer than the door; confirm boons confirm through their presentation without a second walk; watch for ordinary pickups skipped because a door is nearer.
