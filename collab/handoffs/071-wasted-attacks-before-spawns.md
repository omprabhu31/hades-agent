# 071: Wasted attacks and casts before a wave spawns
Status: DONE (merged 413d21e; live check pending)
Owner: Claude subagent (Opus 5.5, medium), standing in for Codex

## Goal
Zagreus should not spend attacks or casts on empty floor while the next wave is still spawning. The game draws a spawn circle where each enemy will appear, but the enemy only spawns some time later. The agent should treat a drawn spawn circle as a cue: get into a good position for it and hold attacks and casts until an enemy is really there.

## Context
- User report (2026-12-06): "Zagreus firing the cast ability/attacking enemies before the next wave spawns in. The spawn circle is shown on screen, but it takes a while for the enemy to actually spawn in, so we are wasting some attacks and casts."
- Evidence to check first: the live069 run in `runs/20261206T055929Z-heuristic-live069/` (clips per room, `episodes.jsonl`), and the observation log `runtime/logs/live069.jsonl`. Find cases where the hero attacks or casts with no live enemy in `obs.enemies` (or only enemies that are not yet active) between waves. Count how often this happens and how many casts are lost (casts are a limited resource until they are picked up again).
- The mod (`mod/AgentBridge.lua`) does not export spawn circles today. `info.remainingSpawns` is hidden (future spawns) and must stay out of the policy.
- Game scripts (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/`. Look for how encounters draw the spawn telegraph (for example `SpawnEnemies`, `EnemySpawnPresentation` or a spawn-point animation in `EncounterData.lua`, `RoomManager.lua`, `CombatPresentation.lua`) and the delay between the drawn circle and the enemy becoming active.
- Policy: `agent/policy/heuristic.py` chooses attacks and casts. Read how it decides to attack with no enemy present, and how casts are fired.

## Scope
- May edit: `mod/AgentBridge.lua` (read-only export of the drawn spawn telegraph: position and time since drawn), `agent/policy/heuristic.py`, any `agent/` helper it needs, `tests/` (new and updated tests), `docs/knowledge/` (what you learned), and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`. Do not launch the game or install the mod.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input. The circle is drawn, so its position and the time since it appeared are visible. The number of remaining spawns, which enemy type will appear (unless the circle itself shows it), and the exact spawn timer are hidden: use them only for logging or reward, never as policy input.
- The mod stays read-only: no change to gameplay, damage, drops, RNG or difficulty. Any new global table must be listed in `SaveIgnores`.
- Public repo: no absolute home paths, secrets or personal details in committed files. Quote game scripts only as short cited excerpts.
- British English, no em-dashes. Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Acceptance criteria
- Evidence: counts from live069 of attacks and casts made with no active enemy while a wave was pending, with a few frame or clip references.
- The mod exports drawn spawn telegraphs (and stops exporting each when the enemy appears or the circle is removed), with a Lua fixture test in `tests/test_bridge_mod.py`.
- The heuristic holds attacks and casts while the only targets are spawn telegraphs, and moves to a sensible spot for them (not on top of them). It still dodges, still attacks real enemies at once, and still collects casts lodged in walls or enemies as before. Tests cover these.
- Each new test fails before the change and passes after (show both).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` are clean; `git diff --check` is clean.
- Commit on branch `fix/071-spawn-telegraphs` only. Do not push.

## Report
Owner: Claude subagent (Opus 5.5, medium), 2026-12-06. Branch `fix/071-spawn-telegraphs`, not pushed.

### Evidence: the problem is real, but not in the form the brief describes
The brief expected attacks and casts with **no** enemy in `obs.enemies`. That is not what happens. In live069 (223 room visits) every combat fire with nothing listed came within 0.4 s of the last enemy dying (206 fire events, 131 of them sword or cast fires: combo follow-through and inputs already sent). No fire came later than that on an empty list.

The real cause: an encounter spawn calls `SpawnUnit` with `DoActivatePresentation` (`RoomEvents.lua` `HandleNextSpawn`), and `SetupEnemyObject` puts the unit in `ActiveEnemies` at once (`RoomManager.lua`). The engine then draws the spawn circle and only afterwards raises `OnActivationFinished`, which sets `ActivationFinished` and starts the AI. The bridge listed the unit as an enemy, with name and health, from the moment the circle appeared, so the heuristic targeted the circle. `info.remainingSpawns` was `null` in all 227,100 observations (the field is not set on `room.Encounter`), so "wave pending" was measured from new unit ids instead.

Method (scripts kept out of the repo): stream `runtime/logs/live069.jsonl`, match each primary fire (`SwordWeapon*`, `SwordParry`, `RangedWeapon`) in `info.heroFires` to `info.heroHits` (through child fires), and track each enemy id's first listing and first movement.
- Mid-room units first moved a median 2.03 s after being listed (n = 1902; a separate cluster at 0.05-0.2 s is units spawned without a circle).
- Fires while every listed enemy was a fresh, unmoved mid-room unit listed under 1.75 s earlier: **268 fires in 105 of 223 room visits, 63 hit (24%)**. Sword: 187 fires, 40 hit (21%). **Casts: 81 fires, 23 hit, 58 missed** (about 5% of the run's 1200 casts). Hit rate by age of the oldest such unit: 10-28% below 1.75 s, then sword 63-100% and casts 78-100%. Baseline at drawn enemies: sword 90% (n = 6247), casts 67% (n = 1088).
- Example references (clip offsets from wall time against `clips.jsonl` start, so approximate to about a second): missed casts at `room_0001.mp4` ~110.8 s (B_Combat03, frame 2548), `room_0008.mp4` ~20.3 s (A_Combat09, frame 10031), `room_0009.mp4` ~15.4 s (A_Combat12, frame 10631), `room_0013.mp4` ~19.0 s (A_Combat19, frame 15531); missed swings at `room_0001.mp4` ~104.2 s and `room_0006.mp4` ~14.4 s. A frame of `room_0008.mp4` at 21.6 s shows a magenta spawn ring under a Wretch rising out of it.

### Changes
- `mod/AgentBridge.lua`: a pass-through wrapper on `SpawnUnit` records units spawned with the presentation (`DoActivatePresentation ~= false`; arguments, returns and errors untouched). In `Sections.units`, such a unit without `ActivationFinished` goes to `obs.spawns` as `{id, x, y, age}` instead of `obs.enemies`. The name is logged in `info.spawning` (hidden, log only) and health stays in `info.enemyHealth` (reward only). A circle stopped on activation, death, `Destroy`, a 4 s cap and on every map load. **Superseded in Rounds 2 and 3.** The current rune cue uses a nominal two-second window, and the forked Brimstone cue follows its drawn burrow pose. Cue expiry alone leaves a pending unit diagnostic. Units placed in the map or spawned with `DoActivatePresentation = false` are never circles. No new global table: the state lives in `AgentBridge`, already in `SaveIgnores`.
- `agent/policy/heuristic.py`: with no drawn enemy, `_choose_combat` calls `_await_spawns`, which never presses attack or cast. It aims at the nearest circle and walks to a 200-320 band from it: it closes in from further out and steps away when nearer, pushing away from every circle inside 200 so the step does not end on another. Two new `HeuristicConfig` fields: `spawn_standoff_min`, `spawn_standoff_max`. With any drawn enemy, behaviour is unchanged (circles are not targets), and dodges, lava and fuse logic all run before this branch.
- `tests/test_bridge_mod.py`: `SpawnUnit` stub plus 3 tests. `tests/test_spawn_circles.py`: 9 policy tests.
- `docs/knowledge/enemies_bosses.md`: new "Spawn circles" subsection with the evidence.

### Verification
- Fail before (new tests run against the `1c398c8` mod and heuristic): 9 failed, 3 passed. The 3 that pass before are labelled regression guards (real enemy attacked at once despite a nearer circle, an appearing enemy attacked on the next decision, wind-up dodge unchanged by circles); the old policy never read `obs.spawns`, so they could not fail before.
- Pass after: all 12 pass.
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1211 passed, 16 skipped.
- `conda run -n hades python -m pyflakes scripts agent`: clean. `git diff --check`: clean.
- The game was not launched and the mod not installed (per brief).

### What the next live session must check
1. **Superseded by the Round 3 live checks.** The Round 1 check expected `obs.spawns` rows to turn into `obs.enemies` rows after about 1.5-2.5 s and used the then-current 4 s cap to flag a missing `ActivationFinished`.
2. No enemy that is drawn and fighting is missing from `obs.enemies` (for example bosses, Megaera's summons, Doomstone or Skullomat spawns, and first-wave pre-spawns).
3. Rerun the hit-rate count: sword and cast fires at units under 1.75 s old should drop from 268 per 223 visits to about zero, and the cast miss count should fall.
4. Watch that the waiting walk does not walk into traps or lava between waves; it goes through the usual trap, lava and unstick filters but is a direct walk, not a planned route.

### Open issues
- Lodged casts: no in-combat cast pickup exists in the policy today (AmmoPacks are left alone per the 2026-11-28 user rule), so there was nothing to preserve or change there.
- The unit may be drawn rising out of the ring before `ActivationFinished`. The export hides its name until activation, which is conservative. A later change could show the type once the body is drawn, if that is confirmed.
- The learned-policy encoders (`agent/env/observations.py`) do not encode `obs.spawns` yet, and now no longer see spawning units as enemies. A BC/PPO run would need a spawn feature to learn the same waiting behaviour.
- `info.remainingSpawns` is always `null` (the bridge reads `room.Encounter.RemainingSpawns`, which the game does not set). It is log-only, so not fixed here.

### Round 2

- `mod/AgentBridge.lua` checks the resolved `ActivateFx` against the four rune assets in `Game/Units/Enemies.sjson` and limits the cue to the nominal two-second rune animation in `Game/Animations/Fx.sjson`. The bridge reuses the shop label's settled hero-camera check and also requires native player tracking, gameplay UI, and an inset within the 1920 × 1080 reference view. The inset spans ±480 world units in X and ±270 in Y at 1×, shrinks with zoom-in, and leaves a margin for camera lead and clamping. Lua exposes no viewport projection, so the inset can omit visible cues near the edges. Cue age starts when first observed in view.
- Off-screen and unsupported entrances stay in `info.spawning` and the reward health ledger while activation is pending. The forked Brimstone uses the pre-071 enemy path when its `HeavyRangedForkedBurrow` pose is observed in view. A missing activation callback leaves the pending unit diagnostic after the rune expires. A timeout by itself gives no evidence that the body is drawn. House snapshots clear the cue list.
- `agent/policy/heuristic.py` projects each of the eight headings over the existing 105-unit guarded walking pulse. A walk cannot cross the 200-unit standoff of a circle it starts outside or move deeper into one it already overlaps. Inside the standoff it chooses the heading with the best minimum endpoint clearance, or holds when no heading improves it. The 200-unit circular margin conservatively covers the large Styx rat's activation blast, which has a 0.6 Y scale and a 0.02 s fuse (`Game/Projectiles/EnemyProjectiles.sjson`).

The six targeted regression cases produced `6 failed, 131 deselected` on `7a99880` and `6 passed, 131 deselected` with this change. They cover the off-screen rune, three unsupported FX cases, the retreat across a second circle and the equal opposing circles. The full runtime-backed pytest suite produced `1217 passed, 16 skipped`. Pyflakes and `git diff --check` exited successfully.

In the next live session, align `info.spawning` and `obs.spawns` with recorded Tartarus and Styx footage. Check that the native FX and camera queries return the expected values, a tracked rune's appearance and expiry agree with the nominal animation window, and the inset rejects cues beyond the view during panning and at room edges. Check that the Brimstone enters `obs.enemies` when visibly emerging and that every active enemy appears after its presentation. In a Styx rat wave, check the applied movement and confirm that an overlapping retreat increases clearance without crossing a second activation radius. The game and mod were left untouched during Round 2 verification.

### Round 3

Implementation commit `13b7515` on `fix/071-spawn-telegraphs`.

- `mod/AgentBridge.lua` drops the hero-centred camera inset. The four recognised runes keep their nominal two-second window. The drawn `HeavyRangedForkedBurrow` pose emits the same `{id, x, y, age}` cue while pending. The native activation asset sets `OwnerInvulnerable` and `OwnerUntargetable` during the burrow, and `RoomManager.lua` calls `CreateLevelDisplay` from `OnActivationFinished`. The previous enemy row therefore exposed details before the display and offered an untargetable unit to the policy. Expired runes and unsupported entrance poses stay diagnostic until activation or removal.
- `agent/policy/heuristic.py` and `agent/env/navigation.py` share a guarded walk check for spawn waits. The two-circle repro held on the old chord veto. The new check uses endpoint gain for existing overlaps, and picks the best improvement to minimum clearance when no heading improves every overlap. It checks the whole chord against every new circle. The plate repro restored a circle-only movement in the policy and replaced it with a circle-unsafe step before input. The wait now uses ordinary navigation, with the final heading rechecked against the current circles, trap and fuse zones, lava and aligned terrain. A hazardous hold steps out when these checks admit a heading.
- `tests/test_bridge_mod.py` and `tests/test_spawn_circles.py` cover the burrow, camera pan, both overlap cases, a plate during retreat and standoff, a pit with an input-time plate update, and a dry lava edge. `docs/knowledge/enemies_bosses.md` records the actual cue lifetime and wait behaviour.

The eight targeted cases produced `8 failed, 135 deselected` with the final fixtures on `adbaae1` and `8 passed, 135 deselected` after the fix. The full runtime-backed `python -m pytest -q tests` suite produced `1223 passed, 16 skipped`. `python -m pyflakes scripts agent` and `git diff --check` were clean.

Next live session, line up footage with `obs.spawns` and `obs.enemies` during a camera pan, at clamped room edges, and through a forked Brimstone's burrow and activation. Check cue appearance and expiry, viewport clipping (the bridge has no viewport projection), and whether the enemy appears on the same decision as the bar. In Styx and Asphodel, compare intended and applied movement around rat activation circles, spike plates, pits and lava edges, and check for attacks or casts before activation. This round used offline checks; the game and mod were untouched.

### Round 4

- Confirmed both reports on `0265363`. In the death-lob scene, adding a circle changed the policy and applied action from `[0, 0, 0]` to `[1, 0, 0]`, walking into the lob. In the plate scene, navigation changed move 7 to move 1 and ended 25 units from the circle centre, down from 80.
- `agent/policy/heuristic.py` clears the spawn walk whenever ranged evasion replaces it. For an accepted spawn walk with a live ranged guard, the live runner and combat environment tell `Navigator.adjust` to recheck the circle and hazards against the latest observation while routing remains paused. The checked heading can stand or be vetoed. Any new direction waits for the next policy decision.
- `tests/test_spawn_circles.py` covers both sequences through the policy and navigator, including a new circle veto while an enemy activates. The same two tests reported `2 failed, 17 deselected` on `0265363` and `2 passed, 17 deselected` with the fix. The episode flag tests cover propagation and cleanup on return and step-limit exit.
- The full runtime-backed `python -m pytest -q tests` suite reported `1225 passed, 16 skipped`. `python -m pyflakes scripts agent` and `git diff --check` were clean.
- The optional immediate-hazard exit when every exit reduces circle clearance remains open. Live verification remains with the lead.

### Round 5

- Confirmed both spike plate stalls on `8fe923f`. A newly drawn circle vetoed the original southward step and produced move 0. When the circle disappeared, the same action also produced move 0 even though the plate guard had chosen east.
- A guarded wait now chooses the nearest heading to its intent from the input-time spawn, plate, fuse, lava and terrain checks, filtered by the policy's ranged footprints at the latest hero pose. If no circle remains, a plate or lava adjustment that passes the ranged check stands. The ranged evasion decision still takes priority before a spawn wait.
- `python -m pytest -q --tb=short tests/test_spawn_circles.py -k live_lob` produced `3 failed, 18 deselected` on `8fe923f` and `3 passed, 18 deselected` with the fix. The expected moves are south-east (8) after the new circle veto, east (1) after the circle disappears, and south-west (6) in a synthetic input-time pose where the live lob rules out south-east. The episode tests check that the ranged predicate is forwarded and cleared on exit.
- The full runtime-backed `python -m pytest -q tests` suite produced `1227 passed, 16 skipped`. `python -m pyflakes scripts agent` and `git diff --check` were clean.
- Verification used offline fixtures. The game and mod were untouched. The optional immediate-hazard exit from Round 4 remains open, and the next live session remains with the lead.

### Lead notes (2026-12-06)

- Merged 413d21e after five rounds. Final: Antigravity APPROVE and Grok APPROVE at c14dedc. Main after merge: 1,285 passed / 10 skipped / 1 xfailed.
- Lead decision (round 3): no camera inset, because the mod has no camera reading and obs.enemies is not camera-gated; spawn rows still require a drawn recognised rune or the visible Brimstone burrow.
- Follow-ups (P3, not blocking): a vetoed heading picks the closest to intent even when its chord dips nearer a circle than another safe heading (Grok); the input-time predicate ignores `_failed_moves` for one pulse (Grok); every hazard exit reducing circle clearance still holds (Antigravity).
