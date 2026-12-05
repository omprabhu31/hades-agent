# 064: Alecto, round 2: find what still kills the agent and avoid it
Status: OPEN
Owner: Codex

## Goal
Win the Alecto fight (A_Boss02, `Harpy2`) at Heat 0 more often. After task 058 the heuristic survives longer but is 0 of 5. Find from the post-058 fights what deals the damage now, and change the heuristic so those hits are avoided, using visible information only.

## Evidence (all heuristic, speed 1.0, after 058 merged)
`runs/*/episodes.jsonl` (main checkout, git-ignored):
- heuristic-live058b (`runs/20261205T065224Z-heuristic-live058b/`): episodes 35, 58, 82, all `dead`; damage taken 193, 172, 209; damage dealt 3188, 4805, 4329 (Alecto has 4600 HP, so at least two fights came close); reflex (`navigation.paused_steps`) 278/593, 247/586, 357/670.
- heuristic-live059 (`runs/20261205T095423Z-heuristic-live059/`): episodes 75, 87, both `dead`; taken 119, 139; dealt 2270, 1285; reflex 185/434, 156/326.
- Bridge observation logs: `runtime/logs/session058.jsonl` (live058b) and `runtime/logs/session059.jsonl` (each line is a prefix then JSON with `t`, `k`, `f`, `d.obs`; `d.info` is the hidden ledger, e.g. `heroDamage` rows with the weapon that hit). Run logs `runtime/logs/heuristic-live058b.txt`, `heuristic-live059.txt`. Clips per room under each run's `clips/` (`clips.jsonl` maps episode to clip).
- 058's cause table (`collab/handoffs/058-fury-fights.md`, Report) is the pre-058 baseline: rage blast 473, chase lightning 324, homing saw 205, lunge 126, whip arc 118 raw damage.
The lead gives the absolute path of the main checkout in the task message.

## Context
- 058 (merged) added point-blank spacing, wider spacing after the rage-start pose, whip-arc, saw-lane and lunge guards using Harpy2's 0.65 wait multiplier. Its lightning step-off is dormant: the warning export (task 050) is log-only `info.groundWarnings` until a live check passes, so the policy may not read it (rule 5). Chase lightning that is drawn on screen as a decal is visible in principle, but the policy must not use the 050 rows until the lead moves them into `obs`; say how much damage this costs instead.
- 059, 061 and 062 (Doomstone, island search, timed bank pulses) merged into the same files since; keep their behaviour and tests.
- `HADES` game scripts (`WeaponData.lua`, `EnemyData.lua`, `EnemyAI.lua`, `EnemyWeapons.sjson`, `EnemyProjectiles.sjson`) may be read to learn what a visible cue means and its timing; quote only short cited excerpts.

## Hard rules (repeat)
- Policy input is visible information only (AGENTS.md rule 5). `d.info` (hit ledger, shot ledger, groundWarnings) is for analysis and offline scoring only, never policy input.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input.
- No absolute home paths in committed files. Keep every earlier reviewed Meg, Tisiphone, Doomstone, lava, pit, trap, fuse and 059-062 behaviour and test.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, tests under `tests/`, `docs/knowledge/enemies_bosses.md` (Alecto notes). Must not touch: `mod/`, `agent/learn/`, `agent/macro/`, `agent/env/combat.py`, `agent/input/`, `scripts/`, saves, the game, `runtime/` and `runs/` (read only).

## Task
1. For the five fights, attribute every hero damage row to its source (weapon/projectile), with what the hero was doing and which visible cue preceded it. Table of causes with counts and raw damage, compared with 058's baseline. Also: how often the hero was attacking versus dodging, and Alecto's HP fraction at death (the two close fights: what finally killed the hero).
2. Fix the top avoidable causes in the general Fury mechanism. If the top cause is chase lightning, quantify it and propose (do not implement) what a visible-decal response would need.
3. Offline tests from recorded frames for each new response, plus a replay of the five fights that reports damage-exposed decisions and attack presses before and after (state that a fixed-position replay does not model hits or kills).

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes, also with `HADES_TEST_RUNTIME` set to the main checkout's runtime; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` are clean.
- Commit on branch `fix/064-alecto-round2` only. Fill in the Report below.

## Report
