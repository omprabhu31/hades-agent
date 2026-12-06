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

### Root cause

- `runtime/logs/live069.jsonl`, line 107415 (frame 103720), has no
  `obs.enemies[].windup` for `Harpy2` and `info.windupDiagnostics.loopReadFailed`
  is 2. Line 107416 (frame 103721) has `AlectoRageBuild_Start`, `kind=pose`,
  `ago=0.01` and `loopReadFailed=3`. Line 107417 (frame 103722), 49 ms later
  at speed 1.0, has no Alecto cue. A new `info.shots` entry names
  `HarpyBeamAlecto` with age 0.05 s and the same owner ID (510595).
  Alecto's `firedAgo` also drops from 1.26 s to 0.05 s. The clip for this
  encounter (episode 103, `clips/room_0119.mp4`) shows the visible rage
  build persisting across successive red projectile rings.
- A full scan found 6,004 `A_Boss02` observations with nonzero accumulated
  `loopReadFailed` (1–5), zero with `loopResolved` or `loopObserved`, and
  only one `AlectoRageBuild_Start` row. All six `A_Boss02` encounters ended
  in death in the run's `episodes.jsonl`. The 4,370 occurrences of
  `weapon=HarpyBuildRageBlast` are repeated attribution rows in the rolling
  `info.heroDamage` (3,058) and `info.heroHits` (1,312) ledgers. The launched
  projectile is visible. The weapon name in those ledgers is logging and
  reward data. `info.shots` records the launch under its projectile name.
- `Scripts/EnemyAI.lua:1428–1430,1573–1594` draws the pre-attack pose before
  starting the auxiliary attack and invoking the scripted rage build.
  `Scripts/WeaponData.lua:7190–7215` configures `HarpyBuildRage` to skip
  its own fire and launch `HarpyBuildRageBlast` as auxiliary fire.
  `Game/Weapons/EnemyWeapons.sjson:3502–3508` gives the blast projectile as
  `HarpyBeamAlecto`. `CharacterAnim_EnemiesBosses_Furies.sjson:6444–6445,
  6610–6622` defines the start's `ChainTo` and the successor's `Loop = true`.
  `Scripts/EnemyAI.lua:3854–3896` sets the end graphic on completion,
  an early break, enrage or invulnerability during the build.
- `loopReadFailed` increments only after a usable chain read passes the
  idle and release guards and the native `Loop` read errors or returns
  a non-boolean. The log does not record the raw result. The old code
  left `cue.loop` empty, so `OnWeaponFired` cleared the pose at the
  auxiliary launch, even if the start graphic was still drawn. The old
  code would also clear it at an explicit loop draw. The logged loss
  coincides with the launch, and the Lua fixture reproduces that path
  with the graphic still on the start pose.

### Changes

- `mod/AgentBridge.lua` uses the exact shipped start and loop pair as a
  fallback. The initial draw, current graphic when readable, and stop or
  replacement hooks govern the cue's lifetime. The auxiliary blast
  preserves the original name and age. Failed reads stay counted in
  `info.windupDiagnostics`, alongside `loopFallback` when the pair is
  used after an unconfirmed `Loop` read. The fallback uses only animation
  assets and draw events. The heuristic already consumes this pose name.
- `tests/test_bridge_mod.py` covers auxiliary fire before the chain,
  native and explicit loop steps, age continuity, the explicit end and
  a native graphic replacement. Failed chain, loop and graphic reads are
  exercised separately, with errors and mistyped results. Existing tests
  guard ordinary attack chains and Alecto's non-auxiliary fire.
- `docs/knowledge/enemies_bosses.md` records the trace and diagnostic
  meanings.

### Verification

```sh
/opt/miniconda3/bin/conda run -n hades python -m pytest -q --tb=short tests/test_bridge_mod.py -k 'alecto_rage_loop_keeps or windup_native_read_failure'
env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
HADES_TEST_RUNTIME="$HOME/projects/hades-agent/runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent
HADES_TEST_RUNTIME="$HOME/projects/hades-agent/runtime" /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent
git diff --check
```

- Focused regression before the fix: `7 failed, 3 passed, 112 deselected`
  because the cue was absent after the auxiliary launch or loop draw.
  After the fix: `10 passed, 112 deselected in 0.09s`.
- Without runtime fixtures: `1147 passed, 71 skipped in 15.30s`.
- With runtime fixtures: `1202 passed, 16 skipped in 28.78s`.
- Both pyflakes invocations and `git diff --check` exited 0 with no output.

### Next live session

1. At speed 1.0, align a room clip with consecutive `Harpy2` observations
   through a full rage build. Confirm `AlectoRageBuild_Start` begins on the
   draw and has a steadily increasing age through the loop and visible
   projectile rings, including the first `info.shots` launch.
2. Confirm the cue disappears on the first sample after the end or a
   visible cancellation. Include an early break. Check that subsequent
   auxiliary shots cannot recreate the cue. During the pose, check that
   the heuristic samples it and requests wider spacing when close enough
   for the rage hold to apply.
3. Compare `loopReadFailed` and `loopFallback` at the draw with
   `loopObserved` through the loop. A rise in `graphicReadFailed` means
   the end and stop hooks are carrying the lifecycle. Compare those
   samples to the clip and investigate any early `graphicChanged` or
   cue that outlasts the drawn pose.
