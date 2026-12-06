# 087: Tisiphone's enraged ring side beams
Status: OPEN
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
- `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (main baseline 1,386 passed / 10 skipped / 1 xfailed in the main checkout; worktrees collect a few fewer).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- `PYTHONPATH=.:tests /opt/miniconda3/bin/conda run -n hades python tests/offline_tisiphone_replay.py <copy of main's agent/policy/heuristic.py> /Users/om-prabhu/projects/hades-agent` shows 0 changed decisions for Megaera and Alecto, and reports the Tisiphone changes (expected near 0, since 070 never enraged her).
- New closed-loop tests with the beams rebuilt from game data: the hero beside her at ring time leaves the side-beam lines and the ring lanes without contact; state clears after the last beam passes; non-enraged rings unchanged.
- Commit on branch `fix/087-enraged-ring` only, specific paths staged, message ending with `Co-Authored-By` for your tool if any. No absolute home paths, secrets or personal details in committed files. British English, no em-dashes.

## Report
(owner fills in: rage trigger and its visibility with file:line evidence, changes, verification outputs, open issues)
