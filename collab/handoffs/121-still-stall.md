# 121: Standing still for minutes with enemies in the room
Status: DONE (merged; live check pending)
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

Replay of the visit (1,998 logged decisions, frames 44389 to 48433, logged movement written back so the stall memory follows the live inputs): 1,517 decisions from frame 44965 onwards chose a heading and then stood, with `stall_origin` set and `reflex_movement` true. 76 of the 1,998 sent moves differed from the log.

A 50-unit step north would leave the notch, and 105 units enters the plate (`runtime/analysis/121/pose_check.py`). That short step is not taken. Recorded 35 ms pulses travel a median of 18 units, 95% under 22.6, and about 1% past 54, so the step that is clear at 50 is not clear for the pulse's overshoot. Holding the key for a whole decision walks further still. The room retry clears `stall_origin`, which is why episode 45 then cleared the room. The 12 s recovery does that same clear without a new kind of step.

### Recovery
12 seconds, from the still-span scan below: the longest clean stand that was not one of the two step-limit stands was 11.2 s. The check runs after this decision's threats are built. It needs a hittable enemy (`hpFrac` > 0, not invulnerable, not a hazard) and no drawn threat: boss patterns still inside their own window (the Alecto saw field is not enough once 6 s have passed), released bolts, beams, waves, blasts, lobs, splitter zones, mapped lava under the hero, an armed trap zone, a spawn wait, or a route or search still in hand. (Changed in the last round, see below: route legs no longer count, and a drawn threat pauses the window.) Armour and shield loss, a kill, and a bar reaching 0 restart the window, as does petrify (which also clears `stuck_recovery`, because that path returns before the check). It cannot fire again for another 12 s.

It drops stall headings, failed moves, the walk cue, lava-unreachable targets, crusher retry memory, the skirt and the adjacent-turn blocks, and replaces the combat approach with `fresh_attempt` (island search budgets stay spent). It does not drop the certified trap exit, the lava-contact timer, `_crush_no_search` (zeroing it postpones the only cast left once searches are spent), or `_island_stuck_decisions` (handoff 112's 240-decision narrow pulse). The navigator drops its detour only, and keeps the trap exit, lava alignment and gap-dash recharge.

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
- `nice -n 19 conda run -n hades python -m pytest -q` on `test_still_stall`, `test_narrow_bank`, `test_petrify_escape`, `test_unstick`, `test_spawn_circles`, `test_navigation`, `test_combat_approach`, `test_bc03_combat_approach`, `test_bc05_combat_approach`: 197 passed, 16 skipped.
- Pyflakes on the edited agent and test files: clean. `tests/test_narrow_bank.py` still reports the pre-existing unused `harness` import.

### Open
The B_Combat02 stand can trigger the reset once no route or search is left in hand. The reset keeps the island search budget, matching a room retry. live078 episode 43 is that retry and still stood for the whole limit, so this does not by itself get that room moving. The notch itself is unchanged: there is no certified short step out of it.

### Lead follow-up after the Codex review of ecaf15e
- Codex, medium: taken. An armoured foe's row has `armorFrac` and no `hpFrac`, so a room of armoured foes never armed the window and an armoured windup did not block it. Both fixed and tested; any visible windup now blocks, whoever owns it.
- Codex, high (no proven escape from the recorded pose): answered from the live log, no code change. The retry in live080 cleared the same memory with the hero still at (5758, 6077). It sent down_right at frame 48020, was at (5809, 6053) by frame 48029, then left up_left and up, reaching (5713, 5722) at frame 48051 (health 46 at the step limit and 46 at the clear). The replayed recovery also starts with down_right. So the game floor allows a step the map rejects there, and forgetting the failure was enough. It is one case, and the recovery itself has not run live.

### Lead follow-up after the Claude review of 9a8b23e (approve; Claude stood in for Antigravity, out of quota)
- Medium, taken: a held route leg reset the window, and a leg whose steps are all vetoed is never retired. Replaying live078's B_Combat02 stand, the reviewer saw three resets (frames 50923, 51566, 53532) and then none for the last 195 s. Legs no longer hold the window. The table's "then every 12 s" for live078 came from the still-span scan, not from the policy, and was wrong for the code it described.
- Low to medium, taken: a drawn threat now pauses the 12 s instead of restarting it, so a far windup every few seconds cannot hold recovery off for good.
- Codex and Claude have not re-read this last round.
