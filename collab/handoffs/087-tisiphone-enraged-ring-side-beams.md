# 087: Tisiphone's enraged ring side beams
Status: DONE (merged; docs only). Verified by Grok: no script sets Enraged on Harpy3 at Heat 0 or at any Pact rank (Enraged is set only by EnrageUnit and EnrageHarpyPermanent, whose callers are Alecto's rage meter and last stage, PermanentlyEnrage spawns and stages used by the Minotaur and Hades, and EnrageOnDeath for the Minotaur and Theseus). The enraged ring's side volley is unreachable, so no policy change.
Owner: Codex

## Goal
When Tisiphone is enraged, her ring attack (`HarpySlowBeam360`, drawn pose `Fury3BeamCharge`) also fires the side-beam volley `HarpyLungeSurgeBeam` with her rooted, so all 8 ticks leave from one point (`RageDumbFireWeapons`, `WeaponData.lua` around line 5756; see the 086 handoff "Not seen in session 070"). The agent should avoid those beams too, using visible information only.

## Context
- Read `collab/handoffs/086-tisiphone-side-beams.md` (whole), `collab/handoffs/085-tisiphone-avoidance.md`, and in `agent/policy/heuristic.py` `_SideBeamWalls`, `_tisiphone_lunge_threats`, `_tisiphone_threats` and the ring handling (`_tisiphone_ring`).
- The game scripts are read-only in the Steam install: `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/` (`EnemyData.lua`, `WeaponData.lua`, `EnemyAI.lua`) and `.../Content/Game/` sjson files. Quote only short excerpts with file:line.
- Enragement is not in `obs`. `mod/AgentBridge.lua` logs `rageGraphicChanged` for diagnostics only. Find out from the game scripts what triggers Tisiphone's rage (an HP threshold such as a rage or phase threshold, a timer, damage taken, or something else) and whether a human can see it on screen (the boss health bar is visible as a fraction: `hpFrac` is a permitted input; a visible glow or graphic change is visible too).
- Session 070 never reached her enraged stage, so there is no recording of it. Tests must rebuild the beams from the game data.

## Scope
- May edit: `agent/policy/heuristic.py`, new `tests/test_tisiphone_enraged_ring.py`, `docs/knowledge/enemies_bosses.md` (Furies section), this handoff's Report section.
- Must not touch: `mod/` (any bridge change needs the user and a live install; if one is required, stop and say so in the report with the exact field you would export), `collab/STATUS.md`, `collab/LOG.md`, saves, the game.
- Rule 5 (visible information only) is a hard rule: the policy may use her position, facing, drawn poses and their ages, `hpFrac`, and game time from frames. Never RNG, hidden timers or hidden state. If the rage trigger is not visible, do not guess it from hidden values: either use a visible proxy with evidence, or report that a bridge field is needed and implement nothing behaviour-changing.
- If the trigger is visible: model the enraged ring's side beams as walls from her rooted point (reuse `_SideBeamWalls` with all origins at her position, or an equivalent), timed from the ring's drawn charge, combined with the existing ring lanes so that the escape considers both. Megaera and Alecto decisions must not change; non-enraged Tisiphone decisions should not change either.

## Acceptance criteria
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (main baseline 1,386 passed / 10 skipped / 1 xfailed in the main checkout; worktrees collect a few fewer).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- `PYTHONPATH=.:tests /opt/miniconda3/bin/conda run -n hades python tests/offline_tisiphone_replay.py <copy of main's agent/policy/heuristic.py> <main checkout>` shows 0 changed decisions for Megaera and Alecto, and reports the Tisiphone changes (expected near 0, since 070 never enraged her).
- New closed-loop tests with the beams rebuilt from game data: the hero beside her at ring time leaves the side-beam lines and the ring lanes without contact; state clears after the last beam passes; non-enraged rings unchanged.
- Commit on branch `fix/087-enraged-ring` only, specific paths staged, message ending with `Co-Authored-By` for your tool if any. No absolute home paths, secrets or personal details in committed files. British English, no em-dashes.

## Report
Codex, 2026-12-06. Documentation-only commit on `fix/087-enraged-ring` from `174a56c`.

### Trigger and visibility

- The weapon data does define a conditional volley. `Scripts/WeaponData.lua:5756` gives the ring `RageDumbFireWeapons`; `Scripts/EnemyAI.lua:1559–1570` starts that volley only when `enemy.Enraged` is true at release. `Scripts/WeaponData.lua:5761–5765, 5837–5840` defines the 0.5 s ring charge and the eight-tick side volley. The ring inherits rooting from `HarpyBeam` in `Game/Weapons/EnemyWeapons.sjson:3453–3459, 3473–3480`.
- The installed Heat 0 Tisiphone encounter has no scripted route to that flag. `Scripts/RoomDataTartarus.lua:530` selects `BossHarpy3`, which activates the preplaced `Harpy3` in `Scripts/EncounterData.lua:3634–3655`. `Harpy3` inherits from Megaera's `Harpy` and its boss/vulnerable bases (`Scripts/EnemyData.lua:15255–15257, 9963–9965, 24–118`). Its stage thresholds are 0.66 and 0.33. Both start a shield animation and `Harpy3MapTransition`, which changes the arena (`Scripts/EnemyData.lua:15288–15348`, `Scripts/RoomPresentation.lua:5160–5260`). Those HP thresholds are visible and are arena-phase cues.
- The scripted routes to rage require configuration Tisiphone lacks: rage building through a weapon or damage (`Scripts/EnemyAI.lua:3854–3881`, `Scripts/Combat.lua:974–977, 1005–1020`), permanent rage on spawn or at a stage (`Scripts/RoomManager.lua:4224–4227`, `Scripts/EnemyAI.lua:4330–4346`), or a named unit dying (`Scripts/Combat.lua:1842–1847`; the configured targets in `Scripts/EnemyData.lua:17660, 20403, 22215` are Minotaur or Theseus). Alecto's `Harpy2` has the rage-build weapon, presentation and permanent-rage callback (`Scripts/EnemyData.lua:13148–13162, 13259–13266`). The drawn combat text and purple meter flash belong to that presentation (`Scripts/CombatPresentation.lua:2416–2427`).
- The bridge's `rageGraphicChanged` reports graphics that ended an Alecto rage-build cue (`mod/AgentBridge.lua:1184, 1258–1268`). There is no Tisiphone rage graphic to export from the evidence inspected. If later footage establishes a persistent drawn rage effect on Tisiphone, the field needed is a per-enemy `obs.enemies[].rageCue` with the drawn effect name and visible age, analogous to `windup`. Its source must be the rendered cue. An internal `Enraged` boolean would violate the observation rule.

### Changes and verification

- Corrected the Furies knowledge entry to distinguish the weapon's conditional volley from the encounter's actual stage transitions. The documented premise that session 070 simply ended before a rage stage is unsupported by the game scripts.
- Policy and bridge code are unchanged. No new closed-loop or fail-before tests apply because the visible trigger was not established.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 1,357 passed, 16 skipped in 37.50 s.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check`: clean.
- `PYTHONPATH=.:tests /opt/miniconda3/bin/conda run -n hades python tests/offline_tisiphone_replay.py <baseline copy> <main checkout>`: zero changed decisions across all recorded fights. Megaera 1,843 (556 + 237 + 339 + 711), Alecto 351, Tisiphone 842 (616 + 226). The replay CLI takes two positional arguments. The copied policy from main checkout `48086a4` matched this worktree's policy byte for byte.

### Open issue

The reachability finding is from static inspection of the installed game data. A recording with a rooted side-beam volley during a ring would be evidence to revisit it.
