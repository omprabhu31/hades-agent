# 037: Combat heuristic - beams, ranged enemies, heavy attack, trap guard at speed
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium), in its own worktree and branch `037-combat`

## Goal
Make the heuristic teacher (`agent/policy/heuristic.py`) take less damage from ranged enemies and use the heavy attack where it helps, so BC and PPO can learn both. Covers STATUS tasks 031, 032 and 033 (offline part only; live validation comes later from the lead).

## Context
- Read `AGENTS.md` (hard rules), `collab/STATUS.md` rows 029, 031-033, `docs/knowledge/enemies_bosses.md` (Brimstone, Doomstone, Witch, Inferno-Bomber rows and the beam section), `docs/knowledge/synthesis.md`.
- Damage ledger from live029+030 (`runtime/analysis/damage_by_attacker_029_030.txt`, git-ignored, read only): Brimstone beams 625 damage (most of any source), elite Witch 480, elite Inferno-Bomber 476, Doomstone 289. Per 1000 frames in view: elite Witch 76, Bomber 86, Brimstone 39, against Numbskull 16, Thug 17.
- Live bridge logs: `runtime/logs/live0*.jsonl` (0.3-1.7 GB each, one JSON per line; stream them, keep memory well under 4 GB). Obs lines look like `{"k": "obs", "d": {"obs": {...}}}`. Use them to see which fields already carry enemy shots (`AB.RecentShots` in `mod/AgentBridge.lua`: owner, name, origin x/y, angle, age) and whether `HeavyRangedWeapon` / Doomstone beam fires show up there.
- The heuristic already handles Meg's beam (`_BEAM_CUES = {"FuryBeamCharge"}`, `_BEAM_REACH`, dash-through logic). Reuse that pattern where it fits.
- The heuristic never presses SPECIAL (`agent/env/actions.py`: IDLE, ATTACK, SPECIAL, CAST, DASH), so BC and PPO never learn the heavy attack.
- Task 033: the heuristic's trap filter uses `_STEP = 60` and the navigator `SAFE_STEP = 70` (`agent/env/navigation.py`); at the fastest walk with boons (760 units/s) one 0.1 s decision walks 76 units, more than either. The macro already sizes its step from speed (`guard_step` in `agent/macro/driver.py`); do the combat side consistently, using only the walk speed visible to the agent (boons shown) or the worst case.
- The user (2026-11-28): ranged enemies (Numbskulls, Witches, Brimstones) hurt most; only light attack and cast are used, heavy attack never (a nitpick, fine if not optimal).

## What to do
1. **Beams (031).** Find out from the logs and the mod what a Brimstone/Doomstone beam looks like to the agent today. If the beam line is not exported, add it to the mod as a visible telegraph: the drawn `EnemyLaserPreview` line (origin, angle, length, age/phase), read-only, no game state writes, no hidden AI timers. Rule 5: only what is drawn on screen. Plumb it through `agent/env/observations.py` into the hazard rows the heuristic sees (and the encoder, if the encoder has a fixed layout, extend it and bump any schema version so old checkpoints fail loudly rather than silently). The heuristic steps out of the line (perpendicular), never walks along it, and closes in on the Brimstone from the side (60 HP, dies fast).
2. **Ranged closing (031).** For Witches, Bombers and Numbskulls, prefer closing the distance and killing over trading at range, within the existing safety checks. Base any thresholds on the docs and logs; cite them in comments.
3. **Heavy attack (032).** Situational SPECIAL: e.g. several enemies within the special's reach, or an armoured target. Get reach and timing for the starting weapon (Stygian Blade) from the docs or game scripts (`Contents/Resources/Content/Scripts/WeaponData.lua`, read only; quote at most short excerpts). Keep it behind a `HeuristicConfig` flag so the lead can compare light-only against with-special on the same rooms.
4. **Guard step (033).** Size the combat trap guard from walk speed as above; add a test with the quantised fixture showing the old step misses a trap at 760 u/s and the new one does not.
5. Offline evidence: where possible, replay logged frames through the new heuristic to show it would have stepped out of beams the old one stood in (count frames hero-in-beam before vs after the decision rule, on logged geometry). Label it as offline replay, not a live result.

## Scope
- May edit: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/observations.py`, `agent/env/navigation.py`, `agent/env/combat.py` (only if the new obs field needs it), `agent/learn/network.py` / `dataset.py` (only for the obs layout), `mod/AgentBridge.lua` (read-only export only), tests under `tests/`, `docs/knowledge/` notes.
- Must not touch: `agent/macro/*` (another agent owns it now), `scripts/run_agent.py`, `agent/runs.py`, `AGENTS.md`, `collab/STATUS.md`, `collab/handoffs/017*`. Append to `collab/LOG.md` only at the end, one entry.
- No game launch, no input to the game, no mod install, no network. Never touch saves. Never commit game files, logs or derived data (`runtime/` is ignored). No absolute home paths in committed files.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests` clean.
- Tests: beam row parsed and placed in hazards; heuristic steps out of a beam perpendicular and approaches from the side; special pressed in a crowd case and not in a lone-target case (with the flag on), never with the flag off; guard step test as in 4; mod test in `tests/test_bridge_mod.py` style for the new export (no writes to game tables).
- Commit on branch `037-combat` in your worktree with clear messages. Do not merge to main.

## Report
### Offline implementation

- `c7d7493`: `mod/AgentBridge.lua` records the start of a visible Brimstone or Doomstone beam fire as `enemies[].beamFiredAgo` for 0.15 game seconds. The debug shot rows remain in `info`. The new state lives in a bridge-owned weak table keyed by the enemy and is cleared on load. The Lua fixture checks visibility, expiry and that the event and enemy tables keep their original fields.
- `agent/env/observations.py` and `agent/learn/network.py` accept optional, independently supplied `obs.beams` rows with `x`, `y`, `angle` in degrees, `length`, `age` in game seconds and `phase` of `preview` or `active`. Up to eight rays are encoded, ordered by distance to the line. The 489-feature layout also encodes the short fire cue, Numbskull class and SPECIAL press recency. Checkpoint version 4 rejects version 3, and old raw recordings still encode with empty beam slots.
- `agent/policy/heuristic.py` walks across a supplied ray when exposed and closes from a clear side. With the current bridge it sidesteps relative to the single-beam Brimstone's visible position at fire onset. Witches, Inferno-Bombers and Numbskulls are closed on without cast taps during the approach. The existing Bomber close-range strafe is retained.
- Opt in with `HeuristicConfig(use_special=True)`. The Stygian Blade uses Nova for two nearby enemies or one with visible armour when the blast is clear of fuse hazards. `Game/Weapons/PlayerWeapons.sjson` and `Game/Projectiles/PlayerProjectiles.sjson`, both under `SwordParry`, give a 0.3 s full charge, 0.5 s cooldown and approximately 446 by 213 world-unit blast radii. The teacher uses a conservative 300 by 150 targeting ellipse, a four-decision hold and nine decisions between SPECIAL presses. The default is off pending live firing verification.
- `agent/env/navigation.py` and the heuristic use a 105-unit combat trap lookahead. This covers 76 units at 760 units/s for the default 0.1 s game-time hold, plus one 120 Hz game update at 3x and 10 units of margin. The quantised regression places the plate 174 units ahead. The previous 60- and 70-unit guards allow the east step, which ends 98 units from the centre. Both new guards turn clear. Longer custom holds and stalls beyond the margin need a separate timing check.
- Tests changed in `test_bridge_mod.py`, `test_history_encoder.py`, `test_learn_network.py` and `test_policy_heuristic.py`.

### Beam visibility and replay

`Game/Projectiles/EnemyProjectiles.sjson` marks `HeavyRangedWeapon` and `HeavyRangedWeaponSplitter` as drawn beams with `EnemyLaserPreview` and `EnemyLaserPreviewSplitter` graphics. The fire event identifies these projectile types. There is no verified read of the rendered segments in the inspected Lua API. `docs/game_state_reference.md` section 3 documents the exposed callbacks and their fields. Brimstone's projectile tracks independently of owner pose and checks obstacles. The Doomstone weapon in `Game/Weapons/EnemyWeapons.sjson` emits eight staggered rays. Matching a fire event to its graphic is enough to export the firing cue from a visible enemy, while shooter pose and configured maximum range cannot supply the rendered segments. The Lua bridge therefore exports only the single-beam Brimstone firing cue (as narrowed in review round 4). Real ray export and Doomstone ray avoidance remain open.

The read-only scan covered 336,074 observations in live029 and live030. It found 11,326 observations with beam-related shot rows and zero with drawn ray rows. The regular Brimstone projectile was present in 7,689 shot rows and Doomstone's splitter in 1,708, with repeated rows as the logging window aged. The rest were splitter fragments. From 196 combat frames with a regular Brimstone shot at age 0.05 s or earlier, 75 had the hero within 45 units of an 840-unit ray reconstructed from logged shooter pose. Each policy was reset for each frame. The projection moved 54 units per walk and 300 per dash in the quantised action direction.

| Projected to remain inside the proxy after one decision | live029 (12 initially inside) | live030 (63 initially inside) | Total |
| --- | ---: | ---: | ---: |
| Baseline at `8ea7057` | 11 | 55 | 66 |
| Current heuristic with firing cue only | 6 | 35 | 41 |
| Drawn-ray avoidance with synthetic geometry | N/A | N/A | N/A |

Review round 3 reran the cue-only row. Supplying synthetic ray rows now gives the same projection as the cue alone, so the separate drawn-ray avoidance row no longer applies. These are counterfactual movement projections against a launch-pose proxy. The logs do not support a replay of actual beam exposure or a damage estimate.

Commands, run from the worktree. The replay scripts and outputs are under this worktree's ignored `runtime/`.

```sh
python3 runtime/037_scan.py "$HOME/projects/hades-agent/runtime/logs"
git show 8ea7057:agent/policy/heuristic.py > runtime/037_baseline.py
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/037_replay.py
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

Pytest passed 528 tests and skipped one because the local agent3 bridge log is unavailable. Pyflakes and the diff check passed. Work was offline.

### Open for the lead

- Find a verified rendered-line source for Brimstone and all Doomstone rays, including tracking, stagger, clipping and disappearance. Until then, validate the Brimstone firing-cue strafe against the timing-corrected baseline at speed 1.0. The mod exports the cue for the single-beam Brimstone projectile.
- Confirm the four-step SPECIAL hold produces one `SwordParry` fire and compare damage and clear time against light-only on comparable rooms. The live runner's CLI is outside this handoff, so use the Python config when wiring the comparison.
- Measure the trap guard with fast-walk boons at 1x and 3x and calibrate the beam clearance when rendered rays can be sampled. Record fresh demonstrations before training the version 4 learner.

### Review round 1

- Regular and elite Brimstones try both perpendiculars, then adjacent sectors, with trap and lit-fuse clearance checked before selecting a movement. Drawn-ray escape uses the same clearance, permits outward movement from inside a trap and keeps its direction along a blocking ray while the intended step crosses it. Clear intended walks leave Unstick active.
- Nova tests an ellipse rotated to the emitted aim sector and shifted 80 units along it. The charge keeps that aim. The bridge clears the firing cue on death and destruction, and observation decoding accepts null beam rows.
- All 16 new regression cases failed on `e6ab72d` and passed with the fixes. Full pytest passed 544 tests with one skip for the unavailable local agent3 bridge log. Pyflakes and `git diff --check` passed. Verification was offline.

### Review round 2

- Drawn-ray detours start toward the nearer endpoint and keep that direction while the target is across the ray, even when the ordinary action would walk parallel or stand and swing. The policy walks past the padded endpoint, clears the ray on the target's side and resumes combat. If every forward detour step stalls or is unsafe, it holds clear of the ray and suppresses attacks until the route or target changes. It does not reverse to try the farther end.
- The firing-cue sidestep applies to `HeavyRanged` and `HeavyRangedElite`. Doomstone and fragments use their ordinary approach with the cue alone. If the sidestep fan has no clear move while the hero is inside an armed trap's trigger, the policy tries the existing trap exit and accepts it only if it stays off the beam axis and clear of lit fuses.
- Multi-decision tests update hero position and facing from the emitted movement. Six regression cases failed against `822185f` and passed after the fixes. The Nova boundary tests passed on `822185f` with its existing 80-unit barrel offset. Setting the offset to zero failed three of those tests, covering the forward and rear boundaries.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs` passed 556 tests and skipped one for the missing local agent3 bridge log. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests` and `git diff --check` passed. Verification was offline. Rendered-ray export and live checks remain open.

### Review round 3

- Removed drawn-ray evasion, detour state and suppression of melee across a ray. The inspected bridge cannot supply rendered ray segments, so avoidance is deferred until a visible ray exporter exists. Encoder v4 still accepts optional ray rows and leaves their slots empty when absent. A multi-decision test checks that supplying rows yields the same actions and reflex state as omitting them.
- Future ray avoidance needs multi-decision regression tests with updated position and facing. Grok found a reversal loop with the hero at (100, 254), a nearby HeavyRanged at (100, 244) and a horizontal ray starting at (-400, 200) with length 1200. Antigravity found a two-decision oscillation with the hero at (-100, 310) and a same-side target at (350, 210). Review also found that a moving ray origin invalidated the stored detour before the endpoint turn, and that two stalled decisions could blacklist the only forward steps.
- During the regular or elite Brimstone firing cue, a blocked strafe fan now falls back to exits checked against true trap triggers and lit fuses. A lateral exit takes priority when available. A parallel exit can get the hero off an armed plate during the 0.15 s cue. Both review layouts are covered by tests that advance position and facing.
- All three new regression cases failed against `6c87fff`. The full offline suite passed 550 tests and skipped one for the unavailable local agent3 bridge log. Pyflakes on `scripts agent tests` and `git diff --check` passed. The offline replay above uses the cached live029 and live030 launch frames. Live validation remains open.

### Review round 4

- Keep the side chosen by the first clear Brimstone sidestep or trap exit for the current cue and enemy. Rank movement against the initial visible source-to-hero bearing. A clear step that stays off the bearing takes priority over a crossing or parallel exit on the line. The three-plate regression advances the hero's position and facing by the chosen 54-unit walk at cue ages 0, 0.05, 0.10 and 0.15 s.
- The bridge exports `beamFiredAgo` for visible `HeavyRangedWeapon` shots. The encoder and teacher share the regular and elite Brimstone name check. Doomstone's splitter shots stay in debug shot rows, and older raw Doomstone cues encode zero for `beam_fire`. The eight-ray volley still needs its own treatment.
- The movement, encoder and Lua regressions failed at `4e2fb08` and passed with the fixes. Full offline pytest passed 551 tests and skipped one for the unavailable local agent3 bridge log. Pyflakes on `scripts agent tests` and `git diff --check` passed. Live validation remains open.
