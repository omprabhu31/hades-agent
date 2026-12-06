# 070: Blocking reward pickup never reached
Status: OPEN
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
(owner fills in)
