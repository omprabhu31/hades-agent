# 121: Standing still for minutes with enemies in the room
Status: DONE
Owner: Grok
## Goal
The hero never stands still for long in a combat room while enemies are left and nothing threatens it.
## Context
- live080, episode 44, A_Combat15 depth 9 (`runtime/logs/live080.jsonl` frames about 44900 to 48100, run `runs/*live080`): the hero stood at (5760, 6078) from about frame 44964 to the 1,800-decision limit. Two idle `ThiefMineLayer` at (6188, 6684) and (6155, 6728), line of sight reported true, took no damage. 1,605 of 1,800 steps are counted as paused by the navigator. After the limit, `retrying the room` reset the policy and the room was cleared in 21 s of game time.
- Earlier stalls had the same shape: handoffs 094, 106, 108, 112 (an island in B_Combat02, whose fix waits 240 decisions and only covers banks). Each fix so far was for one room.
## Work
1. Find which rule, guard or remembered failure held the hero here (replay the recorded frames through the policy, Unstick and Navigator; planner maps are in the main checkout's `runtime/`).
2. Fix that cause.
3. Add one general recovery: after a bounded time (propose it from the data) with the hero still, no damage dealt or taken, at least one hittable enemy and no drawn threat, clear the remembered failures and route state that a room retry clears. Bound how often it can fire. It must not lift any lava, pit or trap guard, and must not fire in legitimate waits (spawn waits, boss phases, invulnerable enemies).
4. Replay all step limits and long stalls in live076 to live080 and show when the recovery would fire, and that it never fires in fights that were going normally.
## Scope
`agent/policy/unstick.py`, `agent/policy/heuristic.py` (stall state only), `agent/env/navigation.py`, `agent/env/combat.py`, `scripts/run_agent.py` if the runner must trigger it, tests, this handoff. Branch fix/121-still from the local branch `integration`. Others are editing attack code in heuristic.py: keep changes local.
## Acceptance criteria
The named cause with evidence, the replay table, tests that fail on the old code.
## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report
### Cause
Stall recovery had already taken over, and it only accepts a step of `COMBAT_GUARD_STEP` (105). At frame 45200 the hero is at (5760.2, 6077.8) on an aligned `A_Combat15` map. Of the eight headings, only north clears the walls, at strides 30, 50 and 105. The spike plate at (5839.5, 5933.4), radius 110, is 164.7 units north: the 105-unit step enters it and the 50-unit step does not. With no legal 105-unit heading, `_recover_movement` returned stand-still and set `reflex_movement`, which is why the navigator counts the steps as paused. `stall_origin` then stays set, so the combat approach is not asked again.

Replay of the visit (1,998 logged decisions, frames 44389 to 48433, logged movement written back so the stall memory follows the live inputs): 1,517 decisions from frame 44965 onwards chose a heading and then stood, with `stall_origin` set and `reflex_movement` true. 76 of the 1,998 sent moves differed from the log. On the same frame the new recovery returns north.

A 50-unit step north from that pose opens other headings (`runtime/analysis/121/pose_check.py`). The room retry clears `stall_origin`, which is why episode 45 then cleared the room.

### Recovery
12 seconds, from the still-span scan below: the longest clean stand that was not one of the two step-limit stands was 11.2 s. While the hero stays within 5 units, a hittable enemy (`hpFrac` > 0) is on screen, and there is no drawn threat, the policy drops stall headings, failed moves and the combat route via `fresh_attempt` (island search budgets stay spent, as on a room retry). The runner resets the navigator. It cannot fire again until another 12 s. Spawn lists, a guarded spawn wait, a windup, a blast that reaches the hero, lava, petrify, an active boss pattern, or an enemy with no health bar skip it. The plate, pit and lava checks still apply to every step, including the short one.

### When it would fire (live076 to live080)
Frame lengths below use 0.05 s per bridge frame (the nominal frame in `agent/env/combat.py`). Clean means no hero hp drop, no enemy `hpFrac` drop, no windup, no blast reaching the hero, and an empty spawns list.

| log | room | clean still | frames | would fire |
| --- | --- | --- | --- | --- |
| live080 | A_Combat15 d9 | 153.75 s | 44951-48026 | yes, from frame 45191, then every 12 s |
| live078 | B_Combat02 d17 | 338.10 s | 50677-57439 | yes, from frame 50917, then every 12 s |
| live076 | A_Combat21 d7 | 11.20 s | 112598-112822 | no |
| live079 | A_Combat07 d4 | 10.10 s | 4441-4643 | no |
| live078b | A_Combat15 d6 | 8.55 s | 69201-69393 | no |
| live076-080 bosses and other rooms | | at most 4.50 s | | no |

The two "yes" rows are the step-limit visits in `episodes.jsonl` (live080 episode 44, 1,800 steps, 1,605 paused; live078 episodes 42 and 43, both `step_limit` on B_Combat02). No other clean stand reached 12 s, including the boss fights.

### Verification
- `nice -n 19 conda run -n hades python -m pytest -q tests/test_still_stall.py tests/test_policy_heuristic.py`: 266 passed, 1 failed. The failure was the test's dummy Meg volley (`object` has no `origin`), not the policy. After that assertion used a beam hold, `tests/test_still_stall.py` passed 7 tests. Together that is 267 tests, and the heuristic file was not edited again after its passing run.
- `nice -n 19 conda run -n hades python -m pyflakes` on the edited files: no output, exit 0.
- Tests cover the short step, a plate that still blocks it, the 12 s reset, and skips for a windup, `hpFrac` 0, spawns, lava, a beam hold and a hit.

### Open
The B_Combat02 stand would trigger the reset, and the reset keeps the island search budget, matching a room retry. live078 episode 43 is that retry and still stood for the whole limit, so this does not by itself get that room moving. The notch fix is the A_Combat15 cause.
