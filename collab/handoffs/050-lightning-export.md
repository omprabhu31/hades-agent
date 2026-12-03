# 050: Export Meg's lightning strike warnings from the mod
Status: DONE
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
The bridge observation shows where Meg's HarpyLightning strikes will land, as soon as their warnings are drawn on the floor and for as long as they stay visible. The policy (041 follow-up) can then step out of them. (Superseded in round 5: the rows are in the log-only `info` block until the live check; they move to `obs` afterwards.)

## Context
- **Why:** HarpyLightning did 428 of the 1,163 damage taken across 12 live032 Meg fights, the largest share (handoff 041). Codex found that the policy sees neither the lightning pose nor the strike markers (041 Report, branch `t3/meg-heuristic-improvements`, commit ed29bc1).
- **Game data, as cited in that Report:**
  - `HarpyLightning` uses `FuryLightning` as its fire animation (`Scripts/WeaponData.lua:6186`).
  - The 0.5 s pre-attack has no pose.
  - The strike warning is the `FuryHellfirePreviewDecalDark` projectile graphic, with a 0.75 s fuse and a 300 by 150 damage ellipse (`Game/Projectiles/EnemyProjectiles.sjson:6983`).
  - `ProcessAttackSlots` snapshots the target and randomly omits slots before firing (`Scripts/EnemyAI.lua:2462`).
- **The mod today:** `mod/AgentBridge.lua` registers pre-attack poses and warnings for active enemies (around line 885). Named shot rows go into `info.shots`, for logging only (around line 292).
- **Rule 5:** the warning decals are drawn on screen, so their centres, size and remaining visible time are visible information (superseded in round 3: the size is exported only once the drawn edge is measured live). Which slots were omitted *before* the decals appear is RNG and is hidden: export only decals that exist. The attack's internal timers are hidden too; the decal's own lifetime from its appearance is fine. When unsure, ask the lead.
- **Rule 4:** the mod stays read-only. It must not change gameplay, damage, drops, RNG or difficulty. Hooks must observe, never alter. `mod/uninstall.sh` must still reverse everything.
- **Rule 8:** any new global table must be listed in `SaveIgnores`.

## What to do
- Find a read-only way to see the warning projectiles or decals while they exist. Options include:
  - wrapping the function that creates them, calling the original unchanged;
  - an existing projectile or obstacle query;
  - the `ProcessAttackSlots` path, if a hook there sees only the slots actually fired.

  Cite the game code you rely on.
- Export them in the observation, for example `obs["groundWarnings"]` (superseded in round 5: `info["groundWarnings"]` until the live check) with rows such as `{"kind": "HarpyLightning", "x", "y", "age"}` (superseded in round 3: no `rx`/`ry` until the drawn size is measured), in world coordinates. Prune each row when its decal disappears or its fuse ends.
- Keep the existing observation fields unchanged. The Python side passes raw observations through: check agent/env and the bridge client for any schema or whitelist that needs the new key, without changing obs layout v4.
- Do the same for any other drawn floor warning the hooks catch along the way, if it is cheap, and list each one. Lightning is the requirement.

## Scope
- **May edit:** mod/AgentBridge.lua, mod/test_bridge_mod.py (and other mod tests), the bridge client and env parsing in agent/env/ only if the new key needs plumbing, tests/, docs/knowledge/ (a note on the export).
- **Must not touch:** agent/policy/ (a parallel task is editing heuristic.py), agent/macro/ (a parallel task, 045), scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch the game, install the mod or drive the game. The lead will verify it live later.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/, or game files.
  - No home paths in committed files.
  - Quote game scripts only as short cited excerpts.

## Acceptance criteria
- **The hook:** described with citations, read-only, with a short argument that it cannot alter gameplay.
- **Tests:** the existing mod tests (mod/test_bridge_mod.py) are extended so that the Lua around the new hook is checked statically, in the same way the current tests check the mod. Include a test that the export never runs with a hidden source, for example slots that never received a decal.
- **Checks:** run `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests mod` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`; both must be clean.
- **Live check plan:** a short plan for the lead's next live session, covering what to look for in the log to confirm that rows appear in the Meg fight and match the strikes.

## Report
Implemented `obs.groundWarnings` (superseded in round 5: now `info.groundWarnings`) in `mod/AgentBridge.lua`. It pairs the
temporary target's world coordinates with a successful fire call and the
native launch event for the same owner, weapon, volley and projectile.
Projectile death, fuse expiry and map load retire the rows. The same hook
covers Megaera's cone variants, Alecto's chase variants and summon, and
Tisiphone's line, cardinal and bombing run summon. Source citations and the
read-only argument are in `docs/knowledge/lightning_warnings.md`.

The streamed `live032.jsonl` contained 1,604 observation frames with recent
`HarpyLightning` entries in `info.shots`. Those entries carry the shooter
position. Both bridge clients pass the new raw field through, so there was
no Python plumbing or v4 layout change.

The Lua fixture in `tests/test_bridge_mod.py` checks live destinations,
immediate and deferred confirmation, omitted and unfired slots, mismatched
and duplicate events, unchanged original returns and errors, and removal on
death, fuse expiry and map load.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests mod`
  passed with 796 passed and 14 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  passed.
- `git diff --check` passed.

For the lead's normal-speed live check, compare the Meg room clip with
`info.groundWarnings` (round 5; `obs` before) in the JSONL. Check that each new row corresponds to
a drawn decal at the same centre, that omitted slots have no rows, and
that rows disappear at detonation or map load. Compare each uninterrupted
row's age with the 0.75 s fuse. If decals appear in the clip without rows,
compare the native launch event's volley with the weapon property around the
fire call in a log-only probe. Native callback timing, coordinate agreement
and independent review remain open.

### Review fixes (round 2)

Follow-up to the Claude review of `53198bc` (low and nit items).

- Item 3: the pending and drawn tables now live in `AB.GroundWarnings`
  (`{ pending, drawn }`), set with the `AB.X = AB.X or ...` pattern and
  replaced on map load. Every reader goes through `AB.GroundWarnings` at
  call time, so a closure from an earlier load of the file cannot keep
  writing to orphaned tables.
- Item 4: the `OnProjectileDeath` handler body runs inside `pcall`, like
  the `OnWeaponFired` handler.
- Item 6: `age` is rounded to 0.01 s, matching `ageOf`.
- Item 5: new tests cover an unreadable volley (nothing staged, no row), a
  pending request that expires at 0.75 s with no event (kept at 0.74 s,
  pruned at 0.75 s, a late event then adds nothing), and an event that
  arrives after the fuse window without an intervening snapshot (no row).
  The fixture test also checks rounding (0.3337 s gives 0.33).
- Items 1 and 2 (docs; superseded in round 3, radii dropped): `docs/knowledge/lightning_warnings.md` now says the
  export is the damage footprint (300 × 150), right for avoidance, while the
  decal art has `ScaleRadius = 200` and `StartScale = 0.9`
  (`Fx.sjson:54702–54718`), with the drawn size to be confirmed live. The
  live-check plan adds a first-volley-of-each-fight check and a drawn-edge
  comparison.

The mod remains read-only: the changes only move bridge-local state and
wrap a handler.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests mod`
  passed with 799 passed and 14 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  passed.
- `git diff --check` passed.

### Review fixes (round 3, lead, 2026-12-03)

- Codex review of b4bc8ce, P1 (rule 5): the rows exported the 300 × 150
  damage radii from the projectile definition although the drawn decal's
  on-screen size is not established. Fixed: rows now carry only `kind`,
  `x`, `y` and `age`; `rx` and `ry` are added later only as the drawn size
  measured in the live check. Test and docs updated.

### Review fixes (round 4, lead, 2026-12-03)

Claude re-check of 75671f7: SIGN OFF (nits: stale radii in the brief and the round-2 report; marked superseded above). Fresh Codex re-check of 75671f7: CHANGES REQUESTED.
- P3 fixed: a reload of the bridge left two death handlers over the same state, so one death retired two overlapping decals. The handler now skips an event table it has already seen (`AB.GroundWarnings.lastDeath`). New test `test_ground_warning_death_retires_one_row_after_a_reload` fails on 75671f7.
- P1 (off-screen centres), lead decision: not fixed in 050. The bridge exports every world object in the room (enemies, projectiles, traps, pickups) without a camera check, a convention reviewed since 2026-11-26; a decal is drawn in the world the same way. A camera-view filter, if needed, belongs to all world exports at once and is recorded as a project follow-up. The live check adds: do any lightning rows fall outside the camera view in the Meg arena?
- P2 (age starts at callback delivery), lead decision: native callback timing is unverified offline; the live check already compares age progression with the clip, and now also checks the first row's lag against the decal's appearance.

### Review fixes (round 5, lead, 2026-12-03)

Claude re-check of 83103b6: SIGN OFF (low: the reload guard relied on event-table identity; the policy must not read the field before the live checks). Fresh Codex re-check of 83103b6: CHANGES REQUESTED, P1 blocking: rule 5 applies to raw `obs` even while the policy ignores the field; a camera check or a logging-only `info` export would resolve it.
- P1 resolved: the rows now go to `info.groundWarnings` (logging only) and never to `obs`. They move to `obs` in the 041 lightning work once the live check confirms they are on screen and on time. The round-4 lead decision to keep them in `obs` is withdrawn.
- P2 (callback lag): a live-check item with a 0.05 s threshold at speed 1.0; it no longer affects any policy input.
- P3 resolved without the identity guard: the death handler is registered once per Lua state (`AB.GroundWarningDeathHook`), so a reused event table retires each death correctly. The reload test now also reuses one table.

Round 5 re-checks: fresh Codex and Claude both SIGN OFF a3bdefc. Claude's low finding (the once-per-state death hook would stay unregistered if the engine cleared its handler list while `AgentBridge` survived) is a live-check item: after a save load or a return to the main menu, the strike retirement check must still pass. Rows expire at the 0.75 s fuse either way.
