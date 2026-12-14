# 098: Close the reward-hacking holes found in the 2026-12-14 audit
Status: OPEN
Owner: Codex

## Goal
A learned policy should not be able to raise its return, or its reported metrics, without playing better. The policy input should carry only what a player can see on screen. Fix the findings below, in priority order, without changing how the heuristic plays except where the visibility fix requires it.

## Context
- **Audit:** `<repo>/runtime/analysis/reward_hacking_audit.md` (git-ignored; `<repo>` is the main checkout path you are given). It merges three read-only audits (Claude, Codex, Grok) of main at 0b18ebd, with file:line evidence. Read it first.
- **Reward code:** `agent/env/combat.py`: `RewardConfig`, `_enemy_health`, `_new_events`, `_survival_cost`, `_dash_cost`, `_combat_reward`, `HadesCombatEnv.step` and `_whiff_cost`. Metrics: `scripts/run_agent.py` `EpisodeMetrics`, `agent/runs.py`, `scripts/make_report.py`. PPO: `agent/learn/ppo.py`, `agent/learn/live.py`, `scripts/train_ppo.py`. Bridge: `mod/AgentBridge.lua` (`Sections.units` around line 320, hero section around 288, ledger hooks around 1490-1950).
- **Game scripts** (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/` (`Combat.lua` CharmApply/CharmClear and damage order, `RunManager.lua` Last Stand, `UIScripts.lua` and `UIData.lua` HUD auto-hide).
- **Decisions already made:**
  - Bootstrapping the critic at `step_limit` is correct (the time limit is not in the observation). Keep it.
  - The Hades urn heal only exists at Extreme Measures 4, so it is not a Heat 0 issue. The generic enemy-heal refarm still is.
  - Hidden values stay allowed in the reward and in logging; they must never reach the policy tensor or the heuristic's obs.

## Work, in priority order
### A. Reward (agent/env/combat.py, plus bridge fields if needed)
1. **Kill proxy.** Pay remaining HP and the kill bonus only on a confirmed death (e.g. a death event or `IsDead` in the bridge ledger, or health reaching 0 in the last snapshot). Charmed, unlocated, script-despawned, self-destructed and phase-cleaned units must not pay a kill. An id that leaves and returns must never pay twice. Charmed enemies stay in the reward health table (hidden, reward only).
2. **Hero HP cost.** Charge damage actually taken (the `heroDamage` ledger, clamped to HP available), so healing or a Death Defiance revive in the same interval cannot cancel it. Give spending a Death Defiance a non-zero default cost and expose the revive penalties in `agent/learn/live.py`.
3. **Max HP denominator.** The reward must not depend on HUD `maxHp`, which the mod strips when the HUD auto-hides. Use a reward-side max HP (hidden ledger field or the last known value). Keep stripping it from obs.
4. **Enemy heal refarm.** Each point of an enemy's HP and armour pays at most once per id per phase (a high-water mark). Boss phase refills (e.g. Hades phase 2) still pay as new progress.
5. **Endings.** Latch the first real clear or death per encounter. A `combat` flag going false with live required enemies must not pay the clear bonus. Timeout and room change must still charge hero damage recorded in that interval when data exists.
6. **Ledger diff.** `_new_events` should match events by stable id where the row has one, so an attribution update to an existing fire (e.g. gaining a `parent`) is not a new event.
### B. Visibility (rule 5)
7. **Off-screen enemies.** `Sections.units` exports every enemy with a world location. Export a unit to `obs` only when it is on screen (camera viewport, with any margin justified by evidence). Off-screen units may stay in `info` for reward and logging. Find the game's camera/viewport API in the scripts; ground it. If no reliable test exists, stop and report what you found instead of guessing.
   - The heuristic reads these rows. Measure how often recorded enemy rows would be off screen in recent run logs (`<repo>/runs/` and `<repo>/runtime/logs/`, read only) and how many heuristic decisions change in the offline replays (`tests/offline_tisiphone_replay.py`, `tests/offline_alecto_rage_replay.py`, and a Megaera equivalent). Report this; do not tune the heuristic to compensate in this task.
8. Boss `CurrentPhase` in obs: keep it only if the game draws the phase change for the player; otherwise move it to `info`. Fury warnings that reach the raw view must pass the on-screen gate.
9. **Watchdog.** `agent/input/watchdog.py` reads hidden `heroFires`. Either base it on visible responses or mark the affected transitions so PPO excludes them. Pick the smaller safe change and say why.
### C. Learning and metrics
10. **PPO actions.** Store the sampled action and its log-probability for the PPO update, and keep the applied action for the history encoder and diagnostics. Mask steps where no action was sent because the room had already ended.
11. **Metrics.** `EpisodeMetrics` should use the same confirmed kill and damage rules as the reward. Reports should show excluded attempts (input lost, interruptions) and rescues, and label rescued progress.
### D. Optional terms (off by default; low priority)
12. Dash cost covers every rush variant the watchdog recognises (`RamWeapon`, `RushWeaponGilgamesh`). Lava and poison exposure are not forgiven for a whole interval by one damage tick. Leave whiff alone unless it is a one-line fix.

## Scope
- **May edit:** `agent/env/combat.py`, `agent/env/observations.py`, `agent/env/lightning.py`, `agent/learn/*.py`, `agent/input/watchdog.py`, `agent/runs.py`, `scripts/run_agent.py`, `scripts/train_ppo.py`, `scripts/eval_policy.py`, `scripts/make_report.py`, `mod/AgentBridge.lua`, tests under `tests/`, and this handoff's Report section.
- **Must not touch:** `agent/policy/heuristic.py` (report decision changes, do not tune), `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- **Visible information only** for policy input (PPO/BC tensors and the heuristic's obs). Hidden values are for reward and logging only.
- **Mod:** read-only. No gameplay, damage, drop, RNG or difficulty changes. Any new global goes in `SaveIgnores`. Every change stays reversible by `mod/uninstall.sh`.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, no em-dashes.
- Commit only on your worktree branch `fix/098-reward-hacking`. Stage specific paths.
- Every number in the report must trace to a command you ran. Label inference.

## Acceptance criteria
- For each finding 1-6 and 10-12: a regression test that fails on main and passes after the fix (fixtures built from the audit's examples or recorded bridge rows), e.g. charm vanish/return/vanish pays no kill; 40 HP lethal hit with revive to 50 is charged; hidden HUD still charges damage; 100->20->100->20 pays 80 points once; a false `combat` flag with live required enemies pays no clear.
- For 7-9: evidence for the viewport test (game API, script lines), the off-screen fraction in recorded logs, the offline-replay decision changes (Megaera, Tisiphone, Alecto), and a Lua syntax check of the mod (`luac -p` or equivalent if available; say what you used).
- Default reward magnitudes otherwise unchanged; list every default you changed and why.
- Clean: `HADES_TEST_RUNTIME=<repo>/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, `git diff --check`.

## Report
(Codex fills in: changes per finding, verification commands and results, decision changes, open issues, disagreements with this brief.)
