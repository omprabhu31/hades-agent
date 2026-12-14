# 098: Close the reward-hacking holes found in the 2026-12-14 audit
Status: DONE (merged 2026-12-14 as 3216995; finding 7, off-screen enemies, still open)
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
Implemented on `fix/098-reward-hacking`. Finding 7 remains open pending a verified viewport query. The game, mod installation and saves were untouched.

1. **Confirmed kills.** The bridge keeps charmed and unlocated enemies in the hidden health ledger. It records lethal damage and directly hero-attributed kills. Plain cleanup and self-destruction use `Kill` without the lethal flag or hero attribution (`Combat.lua` 822 and 3786, `RoomManager.lua` 5897). The reward pays each confirmed enemy id once and never converts a disappearance into a kill.
2. **Hero damage and revives.** The bridge measures HP before damage and after the HP floor but before Last Stand or other healing (`Combat.lua` 792–803 and 1444–1471). Cumulative counters preserve damage and revives through rolling ledger expiry and map load. Live evaluation and training accept `--revive-penalty` and `--last-revive-penalty`. The only reward default changed was `revive_penalty` from 0 to 0.5 per pip so spending one carries a cost in addition to the HP lost.
3. **HUD independence.** The bridge supplies exact max HP in `info.heroMaxHealth` even when the HUD auto-hides. Policy observations still omit the HUD numbers while hidden. Old captures use available legacy fields.
4. **Enemy healing.** Damage credit follows separate HP and armour minima for each id and phase. The encounter tracker survives same-encounter retries. A new boss phase opens a fresh pool. Damage credit starts at each enemy's first observed health row.
5. **Endings.** The bridge latches the first clear or death per encounter. Clear requires engine encounter completion and an empty live required-enemy set. A later snapshot can clear after timed cleanup completes. Timeouts and room changes charge recorded hero loss. The bridge retains the ending through load frames so a skipped presentation does not erase it.
6. **Event identity.** Ledger diffs match stable ids when present and use occurrence counts for older id-less rows.
7. **Viewport blocked.** Installed scripts use `GetCameraZoom` in `EventPresentation.lua` 2274, hero locking in `DebugScripts.lua` 3–8 and scripted pans in `RoomPresentation.lua` 5894. Zoom and camera commands do not give the actual camera centre and viewport. Script call-site and executable-string searches found no verifiable world-to-screen projection or object-in-viewport API. The four captured logs used below had 69,930 Fury observations and 106,174 enemy rows, with zero observations carrying camera or viewport metadata. A reliable off-screen fraction and viewport-filter decision comparison could not be computed. Enemy rows still use the existing location check, so this part of rule 5 remains open.
8. **Boss phases and warnings.** Moved numeric boss phase into the reward ledger. Hades draws a recovery and refills the bar during the transition, then increments `CurrentPhase` later (`CombatPresentation.lua` 2659–2711). The raw policy view still routes Fury warnings through the existing draw-age and camera-margin gate.
9. **Watchdog.** Marked the re-sync and recovery interval for PPO exclusion, including the step on which recovery is confirmed. GAE cuts at the first masked step. This preserves the existing input recovery behaviour and avoids adding a new fire detector.
10. **PPO action attribution.** The update uses the sampled action and its original log-probability. The applied action still feeds history and diagnostics. Pre-dispatch endings yield no training sample. Reported episode return and steps include masked intervals. The critic still bootstraps at `step_limit`.
11. **Metrics.** The runner scores the same paired bridge frames and confirmed progress rules as reward. Run summaries and HTML show exclusions, input loss, interruptions and heuristic rescues. The per-episode report keeps the original policy outcome alongside the rescue outcome.
12. **Optional costs.** Dash costs cover `RushWeapon`, `RamWeapon` and `RushWeaponGilgamesh`. A damage tick leaves the active lava or poison exposure cost in place. These terms retain their zero defaults.

### Verification

- The required suite command was run as `HADES_TEST_RUNTIME=<repo>/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`. 1,589 passed and 16 skipped.
- Copied the updated regression tests to a temporary `git archive a5b1ba3` directory. The selected reward, visibility-ledger, watchdog, PPO and report cases produced 22 failures against the original source. The full branch suite includes those cases.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. Lupa's Lua 5.2 `load` compiled `mod/AgentBridge.lua`.
- Replayed `live071b`, `live072`, `live073` and `live074` extracts with matching `runs/*/inputs.jsonl` frame/time pairs where needed. Compared the current heuristic with and without enemy `phase` using `offline_meg_replay`, `offline_tisiphone_replay` and `offline_alecto_rage_replay`. Megaera changed 0 of 2,405 beam and 0 of 1,912 lunge decisions. Tisiphone changed 0 of 12,407. Alecto changed 0 of 7,070 open-loop and 0 of 859 closed-loop decisions. The extracts contained zero exact boss-phase rows, so this comparison verifies replay parity on the captures only. The viewport comparison remains open.

### Review rounds (lead)
- Round 1 (8c4814a): Antigravity REQUEST CHANGES (P1 a charmed enemy killed while still charmed was not recorded, because Kill runs before CharmClear; P3 EpisodeMetrics across an interruption retry, left open as interrupted episodes are excluded). Grok REQUEST CHANGES (P1 an ending seen before the next input was sent was masked out of the PPO update). Both agree no viewport query exists for finding 7.
- Round 2 (lead, aa299e9, b90781d): count charmed kills; credit unsent endings. Antigravity P1: folding into the last stored reward double-counted with an open cut. Grok P1: with that guard, an ending inside an open gap was dropped.
- Round 3 (lead, fa79369): if the episode ends inside an excluded gap, the cut at the gap holds the gap's discounted return plus the terminal or step-limit bootstrap; nothing is folded into stored rewards. Grok and Antigravity APPROVE, no findings.
- Main after merge: 1,620 passed / 10 skipped / 1 xfailed; pyflakes and diff check clean.
