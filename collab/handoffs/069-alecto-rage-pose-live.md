# 069: Alecto rage wind-up pose missing live
Status: OPEN
Owner: Codex

## Goal
Alecto's rage wind-up (AlectoRageBuild_Start and its loop) must reach the agent as a visible wind-up for as long as it is drawn, so the 064 rage spacing in the heuristic actually fires in live fights.

## Context
- 066 (mod/AgentBridge.lua `windupLoop`, `AB.Windup`, the pose cue handler around the SetAnimation hook) was meant to keep the rage pose through AlectoRageBuild_Loop and the HarpyBuildRageBlast auxiliary fire. 064 (agent/policy/heuristic.py `_ALECTO_RAGE_HOLD`) holds spacing for 3.4 game s after the visible AlectoRageBuild_Start pose.
- Live session live069 (2026-12-06; obs log `runtime/logs/live069.jsonl`, run dir `runs/20261206T055929Z-heuristic-live069`, both git-ignored): six Alecto fights (A_Boss02), all lost. `info.windupDiagnostics` showed `loopReadFailed` counts 1 to 4 on about 2,600 observations (never `loopResolved` or `loopObserved`). Across the whole log the enemy wind-up name `AlectoRageBuild_Start` appears once; a field `"weapon": "HarpyBuildRageBlast"` appears 4,370 times. Other Alecto wind-ups (Fury2LungeCharge, Fury2BeamCharge, AlectoWhipShotCharge, FuryWhipWhirlCharge) appear normally, and HarpyLightningAlecto ground warnings are present.
- So `GetBaseDataValue({Type="Animation", Name=successor, Property="Loop"})` does not return a boolean live, `windupLoop` returns nil, and the pose cue is then cleared almost at once (likely by the successor animation being treated as a normal animation, or by the auxiliary fire). Establish the actual cause from the game scripts and the log (which keys and timings surround the single AlectoRageBuild_Start row, what the weapon field is and whether it is visible), then fix it.
- Game scripts are in the Steam install (`Contents/Resources/Content/Scripts/*.lua`, animation data in `Content/Game/Animations/*.sjson`); quote only short excerpts.

## Scope
May edit: `mod/AgentBridge.lua`, `tests/test_bridge_mod.py`, `agent/policy/heuristic.py` (only if the policy must key on a different visible signal), `tests/test_alecto.py`, `docs/knowledge/*.md`, this handoff's Report. Must not touch saves, the installed game files, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `docs/blog-draft.md`, `docs/meg-fights.png`. Do not launch the game.

Hard rules: the mod is read-only (must not change gameplay, damage, drops, RNG or difficulty) and any global it adds goes in SaveIgnores. Visible information only as policy input: the rage build is a drawn pose, so exporting it is fine; do not export hidden timers or AI state. Failed native reads must fall back safely and stay counted in windupDiagnostics. No absolute home paths or personal details in committed files. British English, no em-dashes.

## Acceptance criteria
- Root cause stated with evidence (log rows and game data).
- The rage wind-up stays visible from AlectoRageBuild_Start through its loop until the game ends or cancels it, without depending on the native Loop read; regression tests in `tests/test_bridge_mod.py` cover the live sequence (start, loop/chain, auxiliary HarpyBuildRageBlast fire, cancel) and the failed-read path.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` clean with and without HADES_TEST_RUNTIME.
- A list of what the next live session must check.

## Report
(owner fills in)
