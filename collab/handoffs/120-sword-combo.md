# 120: Use the whole sword
Status: DONE (merged, off by default; second review and live check pending)
Owner: Codex
## Goal
Raise the agent's damage per second against enemies it can safely hit, so that fights are shorter.
## Context
- Hits landed, from the bridge's measurement ledger (`info.heroHits`): live080 `SwordWeapon` 1,381, `SwordWeapon2` 3, `SwordWeapon3` 1, special none. live078b: 3,595, 403, 0. Sword hit 1 is 20 damage, hit 2 is 25, hit 3 is 30.
- Cause (lead's reading, check it): `attack_cooldown_steps = 5` allows one press per 0.5 s and each press is released after 0.1 s. Hit 2 needs about 0.17 s of hold inside a 0.425 s window, hit 3 about 0.3 s (`PlayerWeapons.sjson`; `docs/knowledge/weapons_combat.md` sections on commitment and the sword). The press limit dates from a time when faster taps wasted swings.
- The charged special (Nova, 50 damage, wide area) exists behind `HeuristicConfig.use_special`, off since task 032 and never tried live.
- Hammers change the timing: Flurry Slash, World Splitter, Cruel Thrust, Massive Thrust, Piercing Wave.
- 119 (branch fix/119-uptime) found that the press spacing covers about half of the idle decisions in Tartarus.
## Work
1. From the weapon data, work out the press and hold timing for hit 1, hits 1+2 and the full combo on the 0.1 s decision grid (measured spacing is slightly longer), with damage per second, movement locks and what a threat can interrupt. Use recorded holds (Flurry Slash fights in live078b landed 403 second hits) to check the model where possible.
2. Implement a combo behind `HeuristicConfig.sword_combo` (off by default): hold through the hits that pay, break off for any threat, dash or reflex as now, stay out of a rooting hit when a threat is drawn, and fall back to the tap when a hammer makes it wrong.
3. Add `--sword-combo` and `--use-special` to `scripts/run_agent.py` and `scripts/run_baseline.py`, recorded in the run's config.
4. Add an offline script under `scripts/` that reads a bridge log and prints hits by weapon, damage per combat second and health lost per room, so the lead can compare batches with and without each switch.
## Scope
`agent/policy/`, `agent/env/` where a hold needs it, the two scripts' options, the new script, tests, this handoff. No mod changes. Branch fix/120-combo from fix/119-uptime.
## Acceptance criteria
With both switches off, decisions are identical to the parent in replay. Tests cover the hold, each interruption and the hammers. Report the expected gain and exactly what a live A/B must show.
## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report

### Timing and implementation

I inspected the installed `PlayerWeapons.sjson` sword entries and `TraitData.lua` hammer overrides. The base sword is non-automatic and requests a trigger release on each swap. The first attack charges in 4 frames, so releasing on the next decision is enough. Its movement is slowed and its attack/rotation lock is 11 frames, with 5 uncancellable. The second attack charges in 10 frames and cancels on release. It has a charge grip and a 14-frame movement/rotation/attack lock, with the first 3 frames uncancellable. The third attack charges in 0.3 s, roots during charge and lunges at 600 on fire. After firing it enters recovery, with 12 uncancellable frames and attack and rotation locks of up to 25 and 33 frames respectively. Releasing the button drops an unfinished second or third charge. Once a swing fires, the engine's recovery locks apply even if the policy reads a cue and immediately requests a dash.

| Base sword at nominal 0.1 s/decision | Down edges, seconds from first press | Release edges | Next first press | Ideal single-target base damage per game second |
| --- | --- | --- | --- | --- |
| Existing single tap | 0.0 | 0.1 | 0.5 | 20 / 0.5 = 40.0 |
| Through hit 2, with thrust skipped | 0.0, 0.3 | 0.1, 0.5 | 0.9 | 45 / 0.9 = 50.0 |
| Full combo with clear thrust path | 0.0, 0.3, 0.7 | 0.1, 0.5, 1.1 | 1.6 | 75 / 1.6 = 46.9 |

Those rates assume every swing lands, exact decision spacing, and the engine accepting new edges in the 0.425 s and 0.35 s control windows. The model gives +25% through hit 2 and +17% for the full combo on that grid, before dodges, misses, hit-stop, enemy movement, armour and boons. The full combo trades sustained output for a third hit in the opening. The exact engine treatment of charge crossing the swap deadline, input buffering during hit-stop and effective cancel frames require a live trace.

`HeuristicConfig.sword_combo` defaults off. The policy uses calibrated elapsed game time, a stationary in-range target with visible line of sight and a consistent target and aim across the chain. Ordinary taps remain available where a combo opening is absent. Threat, damage, evasion, movement and applied-button overrides interrupt the hold. It checks the lunge path before committing. Flurry Slash changes the first two swings to automatic and loops them, so a safe Flurry opening holds continuously. World Splitter, Massive Thrust, Piercing Wave and Arthur keep the established tap. Cruel Thrust runs the combo (lead, after the report): it triples the third hit and adds 40% crit without new timing. Both runners expose and record `--sword-combo` and `--use-special`. Nova uses the existing opt-in policy and its 0.4 s charge hold.

`python scripts/sword_combat_metrics.py LOG.jsonl` streams a bridge snapshot and prints each room visit and a total. It deduplicates rolling hit rows, uses the logged world clock for combat time where available and reads gross HP lost from the bridge counter. Damage is the sum of positive ledger amounts, which can include overkill and damage from sources besides sword swings. Combat seconds are measured within visits.

### Verification

- `python -m pytest -q --tb=short tests/test_sword_combo.py tests/test_sword_combat_metrics.py tests/test_policy_heuristic.py` and `python -m pyflakes scripts agent` ran in the `hades` environment. The first focused run exposed a required fuse-helper argument, and a subsequent run exposed interruption cases for an applied dash and recent damage. The fixes are covered by the final clean run (286 tests). Both runners list both switches under `--help`. The full suite was skipped under the live-batch rule.
- The metrics CLI streamed `live078b.jsonl` and counted 3,595 first hits, 403 second hits, one third hit and zero Nova hits. These are ledger hit counts and can include multiple victims per swing.
- With both switches off, 33,355 live078b decisions matched parent `8cc717a` before and after navigation with recorded applied-input feedback. The same joined inputs had median wall spacing 0.1025 s. In visible Flurry builds, 652 measurable attack holds had median duration 0.1065 s, 87 reached 0.133 s and 17 reached 0.2 s. A separate bridge-clock join found 419 second-swing fires in Flurry frames, 29 within a matched hold and 3 at least 0.133 s after its observed edge. The other 390 fires were outside matched holds. The joins use sampled frames and cannot establish the engine edge or charge deadline. Flurry confirms the second hit exists in recorded play. Base-sword full-chain timing remains a model.

### Live A/B acceptance

Use normal speed and the same starting save, controls, other policy settings and route strategy. Repeat comparable rooms and encounter types. Group base sword, Flurry and other hammers by build. Run neither flag, combo only, special only, and both. For combo only, require more landed second hits per first hit on the base sword and repeatable third hits where the lunge path is clear. With Flurry, require alternating first and second swings during uninterrupted holds. For special only, confirm actual `SwordParry` fires and hits after the charge. Compare the treatment arms with their corresponding controls for sustained damage per combat second, room clear time, gross HP lost per room and Death Defiance use. A worthwhile gain needs more damage per combat second and shorter fights without higher damage taken or additional revives. Inspect the first logged frames of new wind-ups and the next applied input to confirm release or an existing dodge, then inspect any damage taken during post-fire lock. No live validation was performed.
