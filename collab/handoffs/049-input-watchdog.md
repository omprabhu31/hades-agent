# 049: Detect and recover lost game input during a run
Status: DONE (merged 0ae2999; signed off by Claude and fresh Codex)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
When the agent sends input but the game shows no response for a few seconds, the run notices. It recovers if it can (re-sync key state, re-focus the window); otherwise it stops cleanly and reports, instead of losing a room or standing idle for minutes.

## Context
- **live033b, A_Combat04 at depth 2 (2026-11-29 ~19:06 UTC):** from frame 4461 until death, the hero's position and facing stayed exactly (4263.8, 3293.4, 90°) for 1,299 observations. `heroFires` shows no SwordWeapon or RushWeapon, only Death Defiance. Meanwhile:
  - enemies moved and damage landed;
  - the game ran at speed 1, with no screens open;
  - the hero was not petrified or poisoned.

  The policy kept requesting moves, attacks and dashes (offline projection). Earlier in that same visit (RoomOpening) input worked: 7 sword, 2 dash and 1 cast fires.
- **The same session had two more episodes that may share the cause:**
  - **House freeze:** in the House after a death, movement keys did nothing while Escape opened the pause menu (`hero.dead` stayed True). A quit to the main menu and reload fixed it.
  - **Hammer card:** a hammer menu where every click on one card was refused although it highlighted.
- **Clip evidence:** the run clip shows a macOS dialog over the game, "T3 Code (Beta) would like to access files on a network volume". It was visible during RoomOpening too, while input worked, so it is not proven to be the cause.
- **Controller behaviour:** `agent/input/controller.py` presses a key only when it is not already marked held. A lost key-down is never re-sent while the policy keeps wanting that key.
- **What the bridge offers:** it logs observations (hero position and facing, `info.heroFires`, HUD) but not the inputs actually sent; see agent/input/ and scripts/run_agent.py.

## Scope
- **May edit:** agent/input/ (controller, quartz backend), scripts/run_agent.py (the run loop and watchdogs), agent/env/combat.py (if the detection lives there), tests/.
- **Must not touch:** mod/, agent/policy/ (a parallel task is editing heuristic.py and navigation.py), collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.
  - Rule 8: stop the game only through its menus; the watchdog may stop the agent run, never kill the game.

## Acceptance criteria
- **Input telemetry:** each decision's sent action (movement, buttons, aim) is logged to the run directory, with the frame, so a future freeze can be diagnosed from logs.
- **Detection:** if movement or attack inputs are sent for N seconds (justify N, about 2-3 s of game time) and the observations show no change in hero position, no change in facing, and no new hero fire events, while the game clock advances (enemies move), declare input loss. Rule out legitimate cases: wall-blocked walking still changes facing, and attacking produces fire events; check these against the logs.
- **Recovery, in order:**
  1. release every held key and mouse button, then re-press the current action (re-sync the controller's held set);
  2. re-focus the game window (`focus_game`);
  3. if still unresponsive after M more seconds, stop the run cleanly with a clear message and leave the game as it is.

  Log each step.
- **Tests:** unit tests with a fake bridge and controller (unresponsive, then responsive after a re-sync; and permanently unresponsive leading to a clean stop), failing on the parent.
- **Offline replay:** of live033 A_Combat04 showing that detection would have fired, and at which frame.
- **Checks:** pytest and pyflakes are clean.

## Report

- Implemented on `049-input-watchdog`. The runner writes the decoded combat actions after navigation adjustment to `inputs.jsonl`, with their decision frame, movement, buttons and aim. The same log records re-sync, refocus, recovery and stop events.
- The watchdog requires 50 advancing bridge frames (2.5 game seconds) of movement or combat requests with no hero position, facing or input-driven fire response. It requires a second requested heading or a new combat-button press to distinguish the stall from holding a single direction against a wall. Enemy movement or visible HUD damage confirms the scene is active. Menus, petrification, idle decisions and gaps in observations reset the evidence. The 2.5 s window gives ordinary animation and brief interruptions time to clear.
- The watchdog releases held inputs and replays the current action, then refocuses after another 40 qualifying frames (2 game seconds). It releases inputs before refocus and resumes through the environment's normal scene check. If the next 40 qualifying frames still show no response, the runner releases inputs, records the interrupted episode and returns status 5. The game remains open. A failed refocus also stops the agent.
- Offline projection used the branch's heuristic, Unstick and Navigator at the default two-frame decision cadence. In live033 A_Combat04 at depth 2 the hero's fixed pose begins at frame 4461. The last projected neutral decision before detection was frame 4555. Re-sync fired at **4607**, after 50 frames of qualifying input from 4557. Refocus followed at **4647** and simulated stop at **4687**. The earlier RoomOpening visit did not trigger. Its frame 4132 shows a facing change from 153.4° to 333.4° at the same coordinates, and frame 4153 records a SwordWeapon fire without translation. The A_Combat04 revive fire at 4886 is `LastStandMetaUpgradeShield` and is excluded from evidence of input response.
- Verification on this branch used `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` (728 passed, 14 skipped) and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` (clean). `git diff --check` was clean. On a worktree-local archive of parent `2ffcd2e`, the eight watchdog cases failed with the watchdog module absent (`python -m pytest -q tests/test_env_combat.py -k watchdog`).
- Replay command from the repo root was `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/offline_input_watchdog_replay.py runtime/live033-excerpt.jsonl --first 4117 --last 5782`. The excerpt is lines 4140–5805 of the main checkout's bridge log. The historical log has no sent-action telemetry, so the trigger and recovery frames are projected. Live Quartz recovery, House movement and Hammer clicks remain unverified. No game interaction was performed.

### Review fixes (round 2)

Claude (Opus 5.5) took over from Codex for this round. No game interaction.

1. **High, second freeze missed (live032n A_Combat02 depth 3, frames 829721-830263).**
   - (a) A neutral decision is no longer evidence or a response. `send()` applies and logs it, then leaves the window, the anchor and `_stage` alone. `check()` with nothing yet requested returns without resetting, so a refocus stage also survives neutral decisions. Only a hidden scene (menu, death, petrification, out of combat) or a gap in observations resets.
   - (b) Position is compared with `POSE_TOLERANCE = 8` units, measured from where the current stall began, not from the previous frame. In that freeze, hits moved the hero 0.2-1.6 units at a time, 2.7 units in total. Walking moves it 28-36 units per frame, and its first frame of motion moves it 5.4. So 8 units ignores knockback and still sees a walk within two frames. Facing is still compared exactly. A turn is a response.
   - Because time spent idle now counts, a new press or second heading must be at least `CHALLENGE_FRAMES = 20` frames (1 game second) old before the check may fire. Otherwise a press after a long idle stretch would trip it before its swing could show.
   - Tests: `test_combat_input_watchdog_stops_a_freeze_with_idle_decisions_and_knockback[idle_between|knockback]`. The recovery test now walks at 30 units per frame instead of 1.
2. **Medium, refocus was a no-op.** `focus_game(force=True)` now asks macOS to activate Hades even when it is already frontmost, so its window becomes key again. A dialog from another app can take key focus without becoming frontmost. The runner's `_refocus` then:
   - calls `QuartzBackend.retarget(wid)` with the window id macOS reports;
   - updates `env.window_size` and `macro.bounds` from the new bounds.

   This picks up a recreated or resized window. The `refocus` log row records the window id and bounds, or the error. Release-then-replay (stage 1) and the clean stop (stage 3, or a failed refocus) are unchanged. Test: `test_refocus_retargets_the_backend_and_updates_aim_sizes`. Whether forced activation restores input in the live failure is unverified (no game interaction).
3. **Medium, a cast with no ammo counted as a challenge.** A new `cast` press counts only when the HUD does not show `castAmmo` as 0. I applied the same rule to `call` with `callPips` below 1, which is the same false-evidence case. When the HUD is hidden, the value is unknown and the press counts. Test: `test_combat_input_watchdog_ignores_presses_the_hud_shows_cannot_fire`, with 0-ammo and 0-pip cases that must not stop and 1-ammo and 1-pip controls that must.
4. **Low, `input_lost` scored as a failure.** The episode record now carries `input_lost: true`. `summary.json` counts all episodes in `episodes` and these in a new `input_lost` field. It leaves them out of `cleared`, `deaths`, `clear_rate` and the means. Test: `test_an_input_lost_episode_is_counted_but_left_out_of_the_scores`.
5. **Nit.** `INPUT_LOST = 5` has an exit-status comment.

All six new tests fail on 82288fd, checked by running them against `git archive 82288fd` in scratch: 6 failed, 75 passed. The 1-ammo and 1-pip controls pass on both.

**Sweep.** The reviewer's sweep script projects heuristic decisions with Unstick and Navigator every two frames. It continues after each stop and was run unchanged over the full bridge logs. Counts are resync / refocus / input_lost (recovered):

| Log | Reviewer (82288fd) | Round 2 |
|---|---|---|
| live029 | 0 / 0 / 0 | 0 / 0 / 0 (0) |
| live030 | 28 / 10 / 4 | 40 / 16 / 5 (35) |
| live032 | 26 / 17 / 15 | 33 / 22 / 19 (14) |
| live033 | 3 / 3 / 2 | 4 / 3 / 3 (0) |

Stops were matched to `runs/*/episodes.jsonl` by room, depth and time. An episode's span is its end time minus its game seconds.

- **live033:**
  - The A_Combat04 freeze still fires, now earlier: re-sync at 4511 (50 frames after the pose froze at 4461), refocus at 4551, stop at **4591**, compared with 4687 before. A second stop at 4721 is the sweep restarting inside the same freeze.
  - The RoomOpening stop at 3992 is unchanged from the reviewer's table. It falls at 19:04:54 UTC, one second before the live033b run directory was created and after live033a had ended on SIGINT, so no agent episode was running.
  - `tests/offline_input_watchdog_replay.py` on the excerpt gives the same 4511 / 4551 / 4591.
- **live032:**
  - The live032n freeze now stops at **829851**, before the first Death Defiance at 829982, inside live032n episode 36 (dead). It then fires again at 829989, 830119 and 830249 as the sweep restarts within the same freeze.
  - The other 15 stops are the reviewer's own, with 770765-771155 shifted by 2 frames. All 15 came before their run started, so no agent was running:
    - 10322: 5 s before live032b episode 1;
    - 52193-52453: before the live032d run directory, 06:54:30;
    - 59674: before live032e, 07:01:01;
    - 618442-619092: no matching episode;
    - 770765-771155: before live032l, 17:46:41.
- **live030:** all 5 stops fall inside ppo-v11-c2 episodes, under projected heuristic actions.
  - 107298, 107428, 119086 and 129403 are the reviewer's 107300, 107430, 119086 and 129405 (frame shifts of up to 2).
  - **New: 107652** (A_Combat13 depth 6, episode 26, which cleared). The pose was static over 107542-107657 (5.75 s) with HP unchanged at 15, castAmmo 0 and enemies moving. A SwordWeapon fire followed at 107660. The log has no record of the actions PPO sent, so whether this was lost input or a policy that stood still cannot be decided. Under this watchdog it would have stopped that episode.
  - The higher re-sync and recovered counts are transient re-syncs that the next movement answered. Each costs one release-and-replay.

Commands, from the worktree:
- `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python <scratch>/sweep.py <main checkout>/runtime/logs/live0NN.jsonl`, for each of live029, live030, live032 and live033.
- `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/offline_input_watchdog_replay.py runtime/live033-excerpt.jsonl --first 4117 --last 5782`
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 760 passed, 13 skipped, 1 xfailed. `runtime/geometry` was copied from the main checkout and not committed.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

Open:
- Live Quartz recovery, including whether forced activation helps, is unverified.
- The live030 107652 stop shows that a learned policy that holds still for more than 2.5 s while issuing presses would be stopped. Logging PPO's sent actions (now in `inputs.jsonl`) will settle this on the next live run.
- The sweep's per-log counts depend on the projected heuristic, not on what was actually sent.

### Review fixes (round 3)

Claude (Opus 5.5). Addresses the Codex review of 82288fd (points still open at 62a943e) and the Claude lows. No game interaction.

1. **P1, held input after a first response (`watchdog.py` `send`).**
   - An attack held on an arm that repeats while held now challenges again after every response. A response clears the window. The next decision that still holds the attack re-arms the challenge, so a frozen hero must swing or move within `CHALLENGE_FRAMES` plus the detect window.
   - A single held heading still never counts by itself.
   - The repeating arms are `REPEATS_WHEN_HELD` = Sword, Shield, Fist and Gun. Shield, Fist and Gun are `FullyAutomatic = true` without `FireOnRelease` in `PlayerWeapons.sjson`. Bow fires on release and Spear charges while held, so holding either is ambiguous and is **not** counted. A new press still counts for them.
   - **Caveat (corrected in round 4):** the Sword was included on the lead's statement that its combo repeats while held, against its `PlayerWeapons.sjson` entry (`FullyAutomatic = false`, `ForceReleaseOnSwap = true`). That was wrong, and so was this caveat's consequence. A held base sword swings once, so each later decision that still held it re-armed the challenge and caused **repeated false re-syncs**, not a stop (Claude reviewer of 4c329f3). With the shield, a held attack charges a Bull Rush, and the re-sync's `release_all` fired an **unrequested Bull Rush**. Round 4 removes both arms (see below).
   - The equipped arm comes from `obs.hero.weapon` (it is on screen) and is used only by the watchdog.
   - **Codex's second point was still true at 62a943e.** `_world_active` was cleared at each stage change, so after one HP drop against stationary enemies, stage 1 waited for new evidence indefinitely.
   - Now, once a stage has started, the scene counts as active for the later stages. Recovery or a full reset clears it.
   - The sweep confirms the fix. In live033 A_Combat04, round 2's third re-sync at 4771 never escalated. It now refocuses at 4811 and stops at 4855, inside the same freeze.
2. **P2, automatic fires (`_sample`, `_input_fire`).**
   - `fire` (the newest ledger ID, not a count) now counts only input-driven fires. These are:
     - the equipped arm and its `WeaponSets.HeroWeaponSets` variants;
     - names starting with the arm's stem (`SwordWeaponArthur`, `SwordThrustWave`, which is the `AddOnFireWeapons` of the sword attack);
     - `RangedWeapon` (cast), `RushWeapon` and `RamWeapon` (dash, `HeroRushWeapons`);
     - `*ShoutWeapon` (call).
   - If the equipped arm is unknown, any arm's fires count.
   - Fire names in the four logs (grep of `heroFires`) were SwordWeapon, SwordWeapon2, SwordWeapon3, SwordWeaponDash, SwordThrustWave, RangedWeapon and RushWeapon, all counted. These were excluded:
     - `RubbleFall`, which `RoomPresentation.lua:5274` fires from the hero, and `ObstacleData` rubble;
     - `ChainLightning`, a Zeus `AddOnDamageWeapons`;
     - `LightningDash`, which Zeus's dash fires next to RushWeapon, so the dash still counts;
     - `AresKillBuff`, `DeathAreaWeakenAphrodite`, `HeroTouchdown`, `EncounterStartBuff` and `LastStandMetaUpgradeShield`.
   - An allow-list was chosen so that an automatic fire not yet seen cannot mask a freeze. `AUTOMATIC_FIRES` was removed.
3. **Claude low, a gap reset everything (`check`).**
   - A gap of more than `MAX_GAP_FRAMES` in the same room, still in combat, now clears only the evidence window and keeps `_stage`. The next request opens a new window at that stage.
   - A hidden scene, a room change or frames going backwards still reset fully.
4. **Refocus overrides (checked).**
   - The Hades-not-frontmost check (`QuartzBackend.window_bounds`, raised from `Controller._check_safety` on every apply) and the cursor-override check are unchanged.
   - `focus_game(force=True)` still raises `InputStopped` (and the run stops) when Hades cannot be raised.
   - One gap existed: a human who switched away in the ~0.1 s between the last apply and the stage-1 check would have had Hades pulled back by the forced activation.
   - The watchdog now calls `controller.ensure_safe()` before `focus()`. A human override therefore raises `InputStopped` as it does everywhere else, and is not relabelled `input_lost`.
   - `ReplayController` and the test `FakeController` gained `ensure_safe`.

**Tests** (in `tests/test_env_combat.py`):
- `..._stops_a_held_attack_after_a_first_swing`: resync 61, stop 141;
- `..._ignores_automatic_fires[RubbleFall|AresKillBuff|DeathAreaWeakenAphrodite|HeroTouchdown|ChainLightning]`;
- `..._keeps_the_stage_across_a_gap`;
- `..._escalates_after_one_hit_from_stationary_enemies`.

All eight fail on 62a943e (checked against `git archive 62a943e` with the new test file: 8 failed, 20 passed). Three more tests were added:
- the controls `..._does_not_count_a_held_charge_attack` (Bow) and `..._counts_input_driven_fires[...]`, which pass on both;
- `..._honours_a_human_override_before_refocus`.

**Sweep.** The reviewer's script was copied to scratch and given an `ensure_safe` no-op. It was run over the full logs. Counts are resync / refocus / input_lost (recovered):

| Log | Round 2 | Round 3 |
|---|---|---|
| live029 | 0 / 0 / 0 (0) | 1 / 0 / 0 (1) |
| live030 | 40 / 16 / 5 (35) | 40 / 16 / 5 (35) |
| live032 | 33 / 22 / 19 (14) | 32 / 22 / 19 (13) |
| live033 | 4 / 3 / 3 (0) | 4 / 4 / 4 (0) |

- **Stops:**
  - live030: the same five stops as round 2 (107298, 107428, 107652, 119086, 129403).
  - live032: the same 19 stops. The live032n freeze still stops at **829851**, before Death Defiance at 829982. Its restarts are now at 829987, 830117 and 830247, 2 frames earlier than round 2.
  - live033: RoomOpening 3992 (no agent running, as in round 2), A_Combat04 **4591** (unchanged; the replay also gives 4511 / 4551 / 4591), 4721, and **new 4855**.
- **The new live033 stop.** 4855 is the sweep's third restart inside the same A_Combat04 freeze. The pose is fixed from 4461 to past 4900 with no input fire and no gap. This was checked on `runtime/live033-excerpt.jsonl`. It falls in live033b episode 2 (A_Combat04, dead, 0 damage dealt, 58.9 game s), so an agent was running and the freeze was real. Round 2 missed it only because of the stage-1 stall fixed in item 1.
- **live029 re-sync.** The new re-sync at 15810 (A_Combat07 depth 4) recovered at 15858 and costs one release-and-replay.
- No new stop appears in a run that was not already explained.

**Verification**, from the worktree with `runtime/geometry` present and not committed:
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 775 passed, 13 skipped, 1 xfailed.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.
- `tests/offline_input_watchdog_replay.py` on the live033 excerpt: 4511 / 4551 / 4591.

**Open:**
- Whether the sword repeats while held is unverified (see item 1).
- Live Quartz recovery and forced activation are unverified.
- The live030 107652 question from round 2 still stands.

### Review fixes (round 4)

Claude (Opus 5.5). Addresses the fresh Codex and Claude reviews of 4c329f3. No game interaction; game scripts were read only.

1. **P1, sword and shield do not repeat while held (`REPEATS_WHEN_HELD`).**
   - The set is now Fist and Gun only. Both are `FullyAutomatic = true`, `FireOnRelease = false` in `PlayerWeapons.sjson`. No trait turns that off: `FistHeavyAttackTrait`'s `FullyAutomatic = false` is commented out in `TraitData.lua`, and the Lucifer beam (`GunLoadedGrenadeTrait`) keeps a 0.13 s `Cooldown` with `RefreshProjectileOnFire`.
   - The base sword is `FullyAutomatic = false`, `ForceReleaseOnSwap = true`. The shield's held attack charges a Bull Rush. Neither counts as a repeated request any more. The round 3 caveat is corrected above.
   - A held sword attack counts only with Flurry Slash (`SwordTwoComboTrait`) on the HUD's trait tray (`obs.hero.traits`, which the bridge sends only while the HUD is shown). That trait sets `FullyAutomatic = true` on SwordWeapon and SwordWeapon2, sets `ForceReleaseOnSwap = false`, and makes SwordWeapon2 `AddOnFire` SwordWeapon, so the combo loops.
   - Aspect of Arthur (`SwordConsecrationTrait`) also sets `FullyAutomatic` but keeps `ForceReleaseOnSwap = true`, so whether it repeats is unclear. It is left out, with a test.
   - A hidden tray counts as unknown, and unknown does not repeat.
   - **Still open:** a re-sync's `release_all` while a shield attack is held still releases a charged Bull Rush. Round 4 makes a held shield attack alone no longer trigger a re-sync, but other evidence (a new press, a second heading) still can.
2. **P1, a Call press before any Call boon (`_usable`).** A call press counts only when `callPips` is present and at least 1. The bridge omits `callPips` when there is no Call gauge or the HUD is hidden, so a missing field now means not usable.
3. **P2, the re-sync replayed a released button (`send`, `check`).**
   - `_applied` holds the action the controller holds now and is updated on every decision, neutral ones included. The stall evidence (`_since`, `_challenged_at` and the rest) stays separate.
   - New presses are measured against `_applied`. A neutral decision that released the attack therefore makes the next attack a new press.
   - At stage 0, if `_applied` is neutral, the re-sync is deferred until a current request arrives. Otherwise everything is released and only `_applied` is replayed. After `release_all`, `_applied` is cleared, so the replay counts as a fresh press.
4. **Claude low, prefix matching (`_input_fire`, `WEAPON_FIRES`).** The prefix rule is gone. Each arm has an explicit allow-list, checked against `WeaponSets.lua`, `TraitData.lua` (`AddOnFireWeapons`, `OnWeaponFired`/`OnWeaponChargeFunctions`), `Powers.lua` and `PlayerWeapons.sjson`:
   - **Added:**
     - `SwordThrustWave`, `SwordNovaWave`, `ConsecrationField` and `SwordSpecialMiniDash`, which fire with an attack, a special or a special charge;
     - `SpearRushWeapon`, Achilles' second special press (the throw's `SwapOnFire`);
     - `BowAreaRepulse`;
     - `FistNovaWave`, `FistSpecialMiniDash` and `FistSpecialVacuum`;
     - `GunSlowWeapon` and `GunVulnerabilityWeapon`, which fire with the grenade;
     - `RushWeaponGilgamesh`;
     - `NPC_*_Assist`. `DoAssist` (`AssistScripts.lua`) fires it from the hero with `FireWeaponFromUnit({ Id = CurrentRun.Hero.ObjectId })`, so the bridge ledger records it. It fires only on the `Assist` control.
   - **Excluded as automatic:** `FistDetonationWeapon`, `FistKillNova`, `FistKillBuff`, `GunReloadSelf`, `ShieldRevengeEmpower`, `ShieldBarrier` and `ShieldThrowEmpowerApplicator` (on a bounce).
   - **Excluded against the brief's suggestion:** `GunBombImmolation`. `SetUpGunBombImmolation` fires it every 0.5 s while a Lucifer bomb lives.
   - **Removed from round 3's `HeroWeaponSets` copy:**
     - `SpearThrowImmolation`, fired on a timer by `SpearImmolationThread`;
     - `SpearWeaponThrowInvisibleReturn`, fired by `RemoveSpearBase` cleanup.
   - `SwordWeaponArthur` and `FistWeaponGilgamesh` appear only in `WeaponData`/`ObjectiveData` objective lists. They are kept so that an aspect variant still counts.
   - **Inference:** I could not confirm from the binary `.ctrls` file which key is bound to `Assist`. Whichever key it is, an assist fire can only follow an `Assist` press, so counting it cannot mask a freeze.
5. **P2, a delayed `RangedWeapon` (`CAST_FIRE`).**
   - `UnloadAmmoThread` (`Powers.lua`) fires `RangedWeapon` from the hero with no cast press. It is reached from:
     - `TryUnloadAmmo`, when a Beowulf-loaded volley hits;
     - `ShieldFireClear`, after a Bull Rush.
   - Both follow an attack or special press, but they can land in a later window. `TryRetaliateAmmo` also calls it but has no callers.
   - It only matters with Aspect of Beowulf, but it is not negligible there. So `_sample` now keeps cast fires separate, and a cast fire clears a stage only when a usable cast was requested in the current window (`_cast`).
   - **Rule 5 (lead's decision):** the watchdog is run-safety infrastructure, not policy input. Using the hidden fire ledger to decide whether to recover or stop is allowed under rule 5, the same as reward computation and logging. Nothing the watchdog computes enters an observation; `_sample` reads `info.heroFires` only inside the watchdog. This is stated in the class docstring.

**Tests** (`tests/test_env_combat.py`). New and changed cases, 17 of which fail on 4c329f3 (checked with `git archive 4c329f3` plus the new test file: 17 failed, 34 passed):
- `..._stops_a_held_attack_after_a_first_swing[FistWeapon|GunWeapon|SwordWeapon+Flurry]` (was the sword). Re-sync at 61, stop at 141.
- `..._does_not_count_a_held_single_swing[base sword|sword+Arthur|shield]`. No re-sync and no release. Fails on 4c329f3.
- `..._ignores_presses_the_hud_shows_cannot_fire[call, no callPips]`. Fails on 4c329f3.
- `..._resync_replays_only_the_current_request`. Attack at 1, then neutral, then `left` from 151. The only re-sync is at 153 and replays `left` with no buttons. Fails on 4c329f3, which re-synced at 51 with the old attack.
- `..._ignores_automatic_fires[...]` gained FistDetonationWeapon, FistKillNova, FistKillBuff, GunReloadSelf, GunBombImmolation, SpearThrowImmolation, SpearWeaponThrowInvisibleReturn, ShieldRevengeEmpower, ShieldBarrier and RangedWeapon with no cast press. All fail on 4c329f3.
- `..._counts_input_driven_fires[...]` gained RushWeaponGilgamesh and NPC_Thanatos_01_Assist (both fail on 4c329f3), plus SpearRushWeapon and FistNovaWave. The RangedWeapon case now presses cast.

**Sweep.** The reviewer's script was copied to scratch, given an `ensure_safe` no-op and not committed. It streamed the full logs from the main checkout. Counts are resync / refocus / input_lost (recovered):

| Log | Round 3 | Round 4 |
|---|---|---|
| live029 | 1 / 0 / 0 (1) | 1 / 0 / 0 (1), identical events |
| live030 | 40 / 16 / 5 (35) | 39 / 16 / 5 (34) |
| live032 | 32 / 22 / 19 (13) | 32 / 22 / 18 (13) |
| live033 | 4 / 4 / 4 (0) | 4 / 4 / 4 (0), identical events |

- **live030 changes**, both from item 3:
  - The re-sync at 104209 moved to 104217. The heuristic sent neutral decisions at 104207-104213, so the re-sync waited for the attack at 104215 and replayed that, not a released attack.
  - The round 3 re-sync at 129859 (then recovered at 129863) is gone. Decisions at 129857-129863 were neutral, so the re-sync was deferred, and the hero answered before the next request.
  - The five stops are unchanged.
- **live032 changes:** all in the live032n A_Combat02 freeze, after its first stop.
  - The first stop is still **829851**, before Death Defiance at 829982.
  - The sweep's restarts inside the same freeze moved by 8-22 frames. Round 3 replayed a released attack during neutral stretches; for example, the heuristic sent neutral at 829905-829911, so the re-sync went from 829907 to 829915.
  - The restarted stops are now 829995 and 830137. The third restart re-synced at 830189 and refocused at 830229, but the room ended (last decision 830263) before its stop at about 830269. That is the one fewer stop.
  - Every other live032 event is identical to round 3.
- **live033:** stops at RoomOpening 3992, A_Combat04 **4591** (unchanged), 4721 and 4855, as in round 3.

**Verification**, from the worktree with `runtime/geometry` present and not committed:
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 797 passed, 13 skipped, 1 xfailed.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

**Open:**
- Whether Flurry Slash repeats while held is inferred from `TraitData.lua`, not seen live.
- Whether Aspect of Arthur repeats while held is unknown, so it is left out.
- The shield Bull Rush released by a re-sync's `release_all` (item 1).
- Live Quartz recovery and forced activation are unverified.
- The live030 107652 question from round 2 still stands.

### Review fixes (round 5, lead)
A fresh Codex review of a711e3b found three issues. The lead (Claude) fixed them.

- **Lucifer bomb.** `GunBombWeapon` has been removed from the gun's response list. `GunBombDetonate` fires it from the hero when a bomb dies, so it could log `recovered` during a freeze.
- **Held cast.** A cast fire now answers a window only after a *fresh* usable cast press. A cast held across decisions no longer lets a delayed Beowulf unload (`RangedWeapon`) clear the stall evidence.
- **Cast loading.** `LoadAmmoApplicator` (Hera) and `SelfLoadAmmoApplicator` (Beowulf) now count as cast fires. These aspects swap the cast press to them (TraitData.lua).

**Tests.** There are four new test cases:
- `GunBombWeapon` is ignored;
- two load-applicator cases count as responses;
- with cast held, a delayed unload does not move the re-sync.

All four fail on a711e3b. The suite gives 801 passed, 13 skipped, 1 xfailed, and pyflakes is clean.
