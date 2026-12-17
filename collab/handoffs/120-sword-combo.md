# 120: Use the whole sword
Status: OPEN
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
Fill in a Report section in this handoff (changes, verification with commands and results, open issues) and return its summary plus branch and head commit as your final message.
