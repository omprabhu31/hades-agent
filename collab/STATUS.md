# Status

Phase 3: training. Live session 030 ENDED 2026-11-28 12:35 UTC (game quit through its menus, mod uninstalled, no scripts running, Profile1 untouched). Results at speed 1.0, 32 combat rooms each: heuristic baseline (live029) 29 cleared (0.91), 22.1 HP lost/room, max depth 14 (Meg); BC v11 28 (0.88), 28.2, max depth 9; PPO cycle 2 from BC v11 (`ppo-v11-c2`, 40 training rooms at 3x, trap 0.016 / dash 0.01 costs) 29 (0.91), 26.7, max depth 11, no mini-boss deaths. Macro fixes this session (shop close, forced boon pick, trail-first walks, pickup tries per visit) are validated by two reviewers; the walk_to trap-safety chain (near-trap confirmed steps, SETTLE_LATENCY 0.12 s best-effort bound, press-latency telemetry) is in its last review rounds (Codex on 55a86cf; Antigravity signed off up to dddb73c). Next: PPO cycle 3 from ppo-v11-c2 (longer), measure walk_latency live, Meg. Updated 2026-11-28 by Claude (lead).

## Decisions
- 2026-11-27 ~21:45 the user went to sleep and granted 6-7 h of autonomous work, including live sessions; goal: beat Tartarus (Meg). Keep STATUS, LOG and the Grok handoff current after every milestone so a usage cut-off loses at most one step.
- Perception through a read-only Lua mod (user approved 2026-11-26), limited to on-screen information.
- Mod loading: copy `mod/AgentBridge*.lua` into the game's Scripts folder and append one `Import` line to `RoomManager.lua` (`mod/install.sh`, reversed by `mod/uninstall.sh`, original in `backups/game-originals/`).
- Lua -> Python: the game's Lua has no `io`/`os`, but `print` reaches the process's stdout when the game binary is launched directly (not via Steam). Lines are prefixed so they can be filtered.
- Python -> Lua: `loadfile` works on absolute paths outside the game, so the mod polls `runtime/cmd.lua` (verified: spike returned "hello from python 42").
- Engine C functions available to Lua are listed in `docs/engine_cfuncs.txt` (416), including `AdjustSimulationSpeed`, `GetLocation`, `GetVelocity`, `GetTopScreenName`, `GetIds*`, `ProjectileExists`.
- Rosetta 2 was missing and has been installed (user approved, 2026-11-26). Steam Cloud stays on (user choice).
- Input: synthetic keyboard + mouse via Quartz CGEvent (Accessibility granted). Verified live 2026-11-26: menu clicks work; WASD moves the hero. `focus_game()` needs the `osascript` System Events fallback because macOS ignores activation requests from background processes.
- Only one Hades instance at a time (user hard rule). The game ignores SIGTERM/SIGINT; `GameBridge.launch` refuses if one is running.
- Game audio muted via Options > Settings > Master Volume = 0 (user request; stored in `Profile1.sjson` as `MasterVolume`).
- Training save: slot 2 (Profile2), created 2026-11-26, Hell Mode off. The first run started in `RoomOpening`.
- The game keeps simulating when not frontmost (obs keep arriving at ~20 Hz).
- Background input via `CGEventPostToPid` is unreliable: occasional key-downs moved the hero while Finder was frontmost, most did nothing. Treat training as needing Hades frontmost (Mac taken over). Possible later options: virtual gamepad, separate macOS user session.
- Bridge v2 (from `docs/game_state_reference.md`) live-verified 2026-11-26: hero HUD fields, room (name/biome/depth/combat), lit door rewards; enemies, traps, boon menu not yet seen live.
- Calibration `runtime/calib/20261126-140046.json` (git-ignored; numbers copied here): cursor at screen angle theta around the window centre gives hero facing theta minus 2-7 degrees (8 angles), so world angles match screen angles: aim at a target with theta = atan2(-(ty-hy), tx-hx), world y grows downwards. Speed 3.0 gives 46.5 bridge frames per wall second vs 19.6-20.0 at 1.0, i.e. about 2.3x real speed-up (frames are per 0.05 s of game time).
- Possible leak to check: door `reroll` (CanBeRerolled) was true on a brand-new save with no Fated Persuasion; the sparkle may not be drawn. Drop or gate it before training.

- 2026-11-26 save corruption root cause: the mod's global `AgentBridge` table (contains functions) was serialised by `Save()` (Main.lua:1020-1035) and luabins failed, so every slot-2 save was a ~160-byte stub and the game showed "Corrupted Save Data". Fixed with `SaveIgnores["AgentBridge"] = true` (+ test). Corrupt slot-2 files moved to `backups/corrupt-profile2-*`; slot 2 restarted. Profile1 was never loaded with the mod; its files match the backup.
- Clean shutdown: `python -m scripts.quit_game` (Esc > Quit > OK > main-menu Quit). Never hard-kill during play.
- Dialogue advances with a left click on the text box; boon cards are clicked at their UI coordinates mapped with `agent.macro.ui_to_window` (verified live).
- House: bridge `house` section (map + exits). Route: DeathArea -> courtyard (RoomPreRun) -> NewRunDoor. Hero `dead` stays true in the House.
- Runs: every run gets `runs/<stamp>-<name>/` (meta.json with command/configs/seed/git/hardware/game build/mod hash, code.tar.gz, episodes.jsonl, summary.json, clips/ep_NNNN.mp4). Compare with `python -m scripts.compare_runs` (user instruction 2026-11-26: record clips of each iteration; save every training run with its results and parameters).
- 2026-11-27 (night): the user authorised the lead to implement the reviewed plan (`docs/knowledge/synthesis.md`) once all four reviewers sign off, then to train, including live sessions, while the user is away. Hard rules still apply: Profile2 only, saves backed up first, one Hades instance, quit through the menus, mod uninstalled at hand-back.
- First agent results (heuristic, speed 1.0, Stygian Blade): cleared RoomSimple01 (10 kills, 25 HP lost), A_Combat04, A_Combat24 (after adding the unstick wrapper), A_Combat15; died at depth 6. See runs/.

## Results so far (combat rooms, opening room excluded; `python -m scripts.compare_cycles`)
| group | speed | rooms | clear rate | dmg taken/room | kills/room | deaths at depth |
|---|---|---|---|---|---|---|
| baseline-heuristic-eval | 1.0 | 10 | 0.60 | 21.3 | 3.9 | [3, 3, 3, 4] |
| ppo-cycle1 | 3.0 | 7 | 0.71 | 22.1 | 6.3 | [4, 4] |
| eval-ppo-cycle1 | 1.0 | 7 | 0.71 | 14.3 | 5.6 | [5, 4] |
| ppo-cycle2 | 3.0 | 6 | 0.50 | 21.3 | 3.7 | [3, 3, 3] |
| eval-ppo-cycle2 | 1.0 | 7 | 0.57 | 21.0 | 8.3 | [2, 5, 3] |
| heuristic-live015 (no Mirror upgrades yet) | 1.0 | 3 | 0.67 | 25.0 | 7.7 | [4] |
| heuristic-live015c (Mirror + Old Spiked Collar) | 1.0 | 19 | 0.84 | 19.6 | 7.5 | [6, 7, 7] |
| heuristic-025 v1 (runs live025b-f pooled: synthesis heuristic, fixed special/cast binding, same Mirror state) | 1.0 | 34 | 0.82 | 28.3 (sd 44.0; 10.7 per cleared room) | 11.3 | [7, 7, 7, 3, 7, 4]; 3 at the elite Inferno-Bomber mini-boss |
| heuristic-025 v3 (runs heuristic-v3-live025 + v3b pooled: v1 + bomber-lob sidestep, spawners first, plate skirting; same Mirror state) | 1.0 | 30 | 0.90 | 21.3 (sd 18.5; 20.8 per cleared room) | 10.5 | [9, 12, 9]; furthest depth 12 (v1: 8) |
| bc-v8 sampled + unstick (`eval-bc-v8-sample`, `-sample2`; BC v8 on live025 logs, v3 labels) | 1.0 | 36 | 0.81 | 30.1 (sd 23.1) | 8.4 | [3, 7, 7, 8, 5, 6, 8]; 3 in A_Combat16; furthest depth 8. Greedy decoding stalled into walls (2 step-limit rooms the heuristic cleared) |

Reading: samples are 6-19 rooms per group, so these differences are within noise. heuristic-live015c ran with permanent upgrades bought during the session (Death Defiance 1, Chthonic Vitality 3, Shadow Presence 5, Old Spiked Collar), so its better depth reflects the upgrades as much as the policy; compare policies only under the same Mirror state. PPO cycle 1 looked better than baseline at evaluation, cycle 2 did not; treat both as "no reliable change". BC accuracy was low (see docs/plan.md 3a).

## Task board
| # | Task | Owner | Status |
|---|------|-------|--------|
| 001 | Input driver (`agent/input`) | Codex | DONE (live-verified; lead patched focus) |
| 003 | Bridge mod + Python reader (`mod/AgentBridge.lua`, `agent/bridge`, `scripts/run_game.py`) | Claude | DONE v1, in review by Codex |
| 004 | Bridge v2 from 002 (HUD, enemy bars, traps, doors, screens, speed upkeep) | Claude | DONE (live partly verified) |
| 002 | (Grok) state reference | Grok | DONE |
| 005 | Gymnasium env + heuristic combat baseline (`agent/env`, `agent/policy`) | Codex | DONE (lead-reviewed; lead added UnstickPolicy, screen gating) |
| 006 | Macro layer + `scripts/run_agent.py` (combat, boons, dialogue, pickups, doors, House) + run recorder | Claude | DONE (live-verified) |
| 007 | Review of bridge v2 + macro | Grok | DONE (fixes applied) |
| 008 | Learning pipeline (BC + PPO + eval) | Codex | DONE (lead-reviewed; 2 PPO cycles run live) |
| 009 | Observation history (`HistoryEncoder`, 183 floats) + more BC data + best-epoch BC | Claude | DONE offline (results in docs/plan.md 3a); live eval pending |
| 010 | Larger evaluations (>=30 combat rooms per policy) before claiming improvement | Codex (handoff 037) | IN PROGRESS (offline) |
| 011 | Mirror of Night: bridge `obs.house.mirror`/`obs.mirror` + `agent/macro/mirror.py` (`spend_darkness`), called once per bedroom visit in run_agent | Codex (impl), Claude (review, integration) | DONE, live-verified 2026-11-26 (after live fixes) |
| 013 | Gifts (Nectar to Cerberus first) and keepsake equip in the House: bridge `house.characters`/`nectar`/`keepsakeRack`/`awardMenu`, `agent/macro/house.py`; wired into run_agent (Hall: gift once per visit after a rack survey; courtyard: equip) | Codex (impl), Claude (review, integration) | DONE, live-verified 2026-11-26 (after live fixes) |
| 014 | Enemy attack events in the bridge + attack block in the encoder | Claude | DONE, live: firedAgo present on enemy rows |
| 015 | Live session: House flows verified, heuristic data recorded (22 combat rooms), BC v6 trained (`runs/20261127T031200Z-bc-attacks-v6`, held-out 84.7/92.4/94.1%) | Claude | DONE |
| 018 | Eval BC v6 vs heuristic: superseded. BC v6 is on the old observation layout; the new baseline and BC come from 025 | Claude | SUPERSEDED by 025 |
| 019 | PPO cycle with `--whiff-penalty` (e.g. 0.02) vs without; compare clear rate and damage taken (user question on weapon spamming, 2026-11-27) | Claude | LATER |
| 021 | Cross-provider review of the session-015 changes | Grok, Antigravity, Cursor | DONE (in review 026) |
| 022 | Wiki digest: 15 digests (Grok, Codex, Antigravity) in `docs/knowledge/`, synthesised into `docs/knowledge/synthesis.md` | Grok, Codex, Antigravity (digests), Claude (synthesis) | DONE |
| 023 | Hazards: folded into the synthesis plan (A1 hazard rows, C3 reflexes, B1 walker, D1 ledger) | Claude | MERGED into 025 |
| 024 | Review of the synthesis: four reviewers (Codex, Grok, Antigravity, Cursor), four rounds, all SIGN OFF (`collab/handoffs/024-synthesis-review.md`) | reviewers | DONE |
| 025 | Implement the synthesis plan: steps 1-4 DONE (merged, reviewed, live-verified; heuristic v3 baseline); step 5 in progress (BC v8 evaluated; PPO cycle 1 trained, evaluation 9/30 rooms) | Claude (lead) | IN PROGRESS |
| 028 | Independent review of the live-session-027 fixes (87ca1d8..HEAD), two sign-offs per fix | Codex, Grok, Antigravity | DONE 2026-11-28 |
| 020 | Mod: export the Mirror's use prompt (like NPCs) so `spend_darkness` stops on the prompt instead of `_REACH`; needs a game restart | open | LATER |
| 012 | Stage B skills (NPC talk/gifting, Fated List, weapons, Contractor, fishing, Codex, ...) | open | LATER |
| -- | Projectile perception (no API; consider OnWeaponFired tracking or vision) | open | LATER |
| 029 | User feedback 2026-11-28 (watching runs): (1) pathfinding round walls, corners, stones and tables is poor, and gap dashes are used in combat but not after it; (2) clips should cover the whole room visit; (3) skip Bloodstones after combat; (4) the heavy attack is never used; (5) ranged enemies (Numbskulls, Witches, Brimstones) hurt most | Claude (lead) | IN PROGRESS: (2) and (3) DONE and signed off (Codex and Grok, 60ac88d..098e188: one segmented capture per run, room clips between confirmed boundaries, strict checks, budgets finish the room); (4) cause found: the heuristic teacher never presses SPECIAL, so BC and PPO never learn it; (5) confirmed from the damage ledger, live029+030: Brimstone beams 625 damage (most of any source), elite Witch 480, elite Inferno-Bomber 476, Doomstone 289; per 1000 frames in view elite Witch 76, Bomber 86, Brimstone 39, against Numbskull 16, Thug 17 (runtime/analysis/damage_by_attacker_029_030.txt). The Brimstone beam (EnemyLaserPreview) is not exported and the heuristic never steps out of it. (1) cause: the macro has no wall map (walks straight, sidesteps on stalls); room geometry is in Content/macOS/Maps/*.thing_bin, research handoff 030 |
| 030 | Room geometry for path planning (`collab/handoffs/030-room-geometry.md`, `docs/knowledge/room_geometry.md`): offline parser `scripts/room_geometry.py` (34b3db9, ee203e9). Combat rooms: 1.17% of logged hero samples inside candidate blockers after door alignment (70% of those at room exits, 2% dashes, 27% unexplained). Pots, lava and traps are not in the export. Signed off by Antigravity and Grok. Follow-up walk planner: handoff 038, merged ddbf182 (signed off by Grok and Antigravity at 72c4b89; offline replay 123/123 exit stances pressable, 167/179 grounded doors with a sight goal; needs live check and a planner-map rebuild before the session) | Codex (research), Antigravity + Grok (review) | DONE |
| 031 | Brimstone and Doomstone beams: export the drawn laser line (EnemyLaserPreview, visible) and have the heuristic step out of it and close in (Brimstone has 60 HP); then retrain BC/PPO | Codex (handoff 037), Grok + Antigravity (review) | DONE offline, merged a239ad2: Brimstone firing cue (beamFiredAgo, HeavyRangedWeapon only) + committed lateral sidestep; closing on ranged enemies. Rendered rays are not readable from Lua, so drawn-ray avoidance and Doomstone's eight rays are deferred (failure cases in handoff 037). Live check pending |
| 033 | Combat-side trap guard at speed boons: the heuristic filter (stride 60) and the navigator guard (SAFE_STEP 70) cover a 0.1 s decision at base walk (540 u/s) but not at the fastest (760 u/s, 76 per decision), nor two 60 Hz updates at 3x; check against the quantised fixture and size the step from the walk speed shown | Codex (handoff 037), Grok + Antigravity (review) | DONE offline, merged a239ad2: 105-unit combat guard (heuristic and navigator). Live check at speed boons pending |
| 034 | Live check of walk_to's movement model (live031, `scripts/measure_pulses.py`, runtime/analysis/pulses-*.json): with a movement key held, time.sleep in our process wakes up to ~100 ms late (busy-wait accurate), so every pulse, hold and combat poll ran long; fixed with agent/input/timing.wait (df26695). With accurate waits the game moves in ~120 Hz updates; walk_to constants set from it | Claude | DONE: Codex and Antigravity signed off (512ed11, 13cf78f; follow-up dc in later commit) |
| 036 | Next live session, before the re-baseline: `python -m scripts.measure_pulses --diagonal` to validate the 5 ms release allowance on two-key presses (Codex review of df26695) | Claude | DONE live032: diagonal presses move no further than cardinal (16.7 ms at 3x: 24.9-39.6 vs 25-39); guards hold (runtime/analysis/pulses-20261129T061329Z.json) |
| 035 | Re-baseline after df26695: combat decisions and dodges ran up to ~100 ms late in every earlier live run (env polling slept with keys held; measured decision spacing 0.125 s vs 0.1 s designed). Earlier BC/PPO data and results were collected with that lag: re-run the heuristic baseline and PPO evaluation before drawing conclusions (ranged-enemy damage, user point 5, may partly come from it) | Claude | Heuristic DONE live032 (40 rooms: 35 cleared, 24.9 HP/room mean; 123 rooms over the session: 110 cleared, Meg reached 5 times, best bar 0.34). BC/PPO retrain waits for 039/040 teacher changes |
| 039 | Combat route to far enemies (live032: idle Lout in A_Combat15 and LightSpawner in A_Combat11 out of straight-line reach hit the step limit): CombatApproach on the room geometry, walls-only/projectile-aware attack release, deterministic resumable search, projectile flags in the map export | Codex (handoff 039), fresh Codex + Claude (review) | DONE, merged 43aecd0 (six review rounds); maps rebuilt; live check running (live032g) |
| 040 | Ranged killers: elite Witch volleys, Doomstone rays, Inferno-Bomber clusters (all live032 deaths before Meg) | Codex (handoff 040), fresh Codex + Claude (review) | IN PROGRESS |
| 041 | Meg: HarpyLightning (5 ticks of strike slots at 0 and 425 units, 0.5 s FuryLightning pose) and HarpyLunge did most damage in live032 Meg fights | Claude (brief) | NEXT after 040 |
| 042 | Door use: walk to 120 before pressing, refused press counted, retry closes to 130 (live032 A_Combat09) | Claude, Grok + Antigravity (review) | DONE 64b1545, 0662ad2, 474563a, 8901276 |
| 032 | Heavy attack: the heuristic teacher never presses SPECIAL; add situational use (e.g. several enemies within the special's reach, armour) so BC and PPO can learn it; measure against light-only on the same rooms | Codex (handoff 037), Grok + Antigravity (review) | DONE offline, merged a239ad2: opt-in charged Nova, HeuristicConfig(use_special=True), off by default. Live: confirm one SwordParry per hold and compare against light-only |

## Blockers
- None.

## How to resume (keep this current)
1. Read `AGENTS.md`, this file, `docs/plan.md` (esp. "Status and next steps"), the last entries of `collab/LOG.md`, `runs/report.html`.
2. The mod is uninstalled between sessions (game is stock); run `mod/install.sh` first. `pgrep -x Game.macOS` must be empty. `pkill -x "Problem Reporter"` if a crash report is open. Install the mod (`mod/install.sh`), then launch it detached so no tool time limit can kill the game: `nohup /opt/miniconda3/bin/conda run --no-capture-output -n hades python -m scripts.run_game --session <name> --obs-every 1 > runtime/logs/<name>.launcher.txt 2>&1 & disown` (2026-11-27: a harness background task's 2-hour limit killed the launcher and the game with it).
3. Ask the user (interactive question tool) before any input session unless they have granted a time window. Load the training save: `python -m scripts.menu_click 0.089 0.481` (Play) then `python -m scripts.menu_click 0.437 0.45` (slot 2, one click when it has a save). Screenshots: `python -m scripts.shot`.
4. Play: `python -m scripts.run_agent --runs N --rooms 80 --max-minutes M --name <run-name>` (heuristic+unstick, records to `runs/`). Learned policies: `python -m scripts.train_bc LOGS...`, `python -m scripts.train_ppo <ckpt> --episodes N --speed 3`, `python -m scripts.eval_policy <ckpt> --episodes N` (speed 1.0). Report: `python -m scripts.make_report` then open `runs/report.html`; table: `python -m scripts.compare_runs`.
5. Stop the game only with `python -m scripts.quit_game` (from play or House) or `--from-menu`.
6. Checks: see AGENTS.md "Verification".
