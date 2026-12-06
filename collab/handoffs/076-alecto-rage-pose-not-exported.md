# 076: Alecto's rage wind-up still not exported live (069 failed)
Status: DONE (merged 36ab014; Grok APPROVE at a97c8d6, Antigravity APPROVE at 7e41e17). Needs a live Alecto fight to confirm (checklist in the Report).
Owner: Codex

## Goal
Alecto's rage blast wind-up, which the game draws on screen, reaches the agent as a visible attack cue during the fight, so the 069 hold and spacing logic can act on it. Find why the 069 fallback never fires live and fix it in the read-only mod (and the Python side if needed).

## Context
- Analysis: `runtime/analysis/070/live070_checks.md` (section 069) and its scripts in `runtime/analysis/070/scripts/`.
- The one Alecto fight in session 070 was live070b episode 14 (A_Boss02, depth 14). The hero died after 35 s, and the rage blast dealt 61 of the 105 damage taken, including the killing hits, at 25 to 110 units from Alecto. Observation log: `runtime/logs/live070b.jsonl`. Clip: `runs/20261206T140111Z-heuristic-live070b/clips/room_0016.mp4`.
- `AlectoRageBuild` appears 0 times in the three session-070 observation logs. `info.windupDiagnostics` shows `loopReadFailed` in 790 lines of live070b and `loopFallback` 0 times. Each increase in `loopReadFailed` lines up with a burst of rage-blast damage (around frames 16034, 16265 and 16634).
- 069 added `KnownWindupLoops = { AlectoRageBuild_Start = "AlectoRageBuild_Loop" }` in `mod/AgentBridge.lua` (merge 080c6ca). Read `collab/handoffs/069-*.md`, `collab/handoffs/066-*.md` and `064-*.md` for the history, the earlier diagnostics and the game-script excerpts. The game scripts are in the Steam install under `Contents/Resources/Content/Scripts/*.lua`; read them, but do not modify them.
- The inferred cause from the analysis is that the chain lookup returns something other than `AlectoRageBuild_Loop`, and not even the start pose is exported, so the cue is lost at or before the pose read. This is unverified.

## Scope
- May edit: `mod/AgentBridge.lua` (read-only state export only, with any new global listed in `SaveIgnores`), `agent/bridge/*.py`, `agent/policy/heuristic.py` (only if the cue format changes), `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, the game's own files. Do not launch the game, install the mod or send input.

## Hard rules (repeat of AGENTS.md)
- The mod must not change gameplay, damage, drops, RNG or difficulty, and exports only what a human can see on screen: a drawn wind-up pose or animation is visible; AI timers and intentions that are not drawn are hidden.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Explain, from the game scripts and the live diagnostics, why the pose is not exported (which lookup fails and what it returns). Give evidence.
- A fix, with a test that fails before and passes after (the existing Lua and bridge tests show how the mod logic is tested offline).
- State exactly what the next live Alecto fight must show (log fields and values) to confirm the fix.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/076-alecto-rage-export` only. Do not push.

## Report

### Cause and evidence

Episode 14 of live070b logged 1,018 observations in `A_Boss02` with
no rage cue. At frames 16034, 16265 and 16634, Alecto's first
`HarpyBeamAlecto` shot and her `firedAgo` both appeared at ages
0.03, 0.01 and 0.04 game seconds respectively. `loopReadFailed`
increased from 0 to 1, 1 to 2 and 2 to 3 at those frames.
`loopFallback` and `loopResolved` were absent. The episode ended in
death after 35.15 game seconds. The session analysis attributes 61 of
105 damage taken to the rage blast, including the killing hits.

The archived bridge in the run's `code.tar.gz` matches
`meta.json.mod_source_sha256`. Expanding the runtime placeholder as
`mod/install.sh` does yields the hash in `meta.json.mod_sha256`, which
the runner collected from the installed script. Both hashes match 069's
bridge logic. `Scripts/EnemyAI.lua:1428–1430,1573–1598` draws the
pre-attack pose and starts auxiliary fire. `Scripts/WeaponData.lua:7190–7215`
ties this draw to `HarpyBuildRageBlast`. The animation asset declares
`AlectoRageBuild_Start` chaining to `AlectoRageBuild_Loop`, with
`Loop = true` on the successor
(`Game/Animations/CharacterAnim_EnemiesBosses_Furies.sjson:6444–6445,6610–6622`).

Read-only `otool -tvV` inspection of the installed macOS executable
shows why the native query can disagree with the asset. The loader
dispatches `ChainTo` at `0x10039ffb1` to
`SGD_DeserializeNullableStringId` at `0x10039ad1e`, storing a `HashGuid`
at animation offset `0x368`. The Lua lookup routes animation properties
through `GetPropertyInfo<AnimationDataDef>` starting at animation
offset `0x18` (call at `0x10033dc9b`). Its `ChainTo` case at
`0x1003a6932` marks the same field, at relative offset `0x350`, as
an EASTL string. `GetPropertyValue` handles that type at
`0x1000be9dd`, and the Lua wrapper pushes the resulting bytes as a
string at `0x10003d025`. The subsequent lookup of an animation by a
nonexistent name returns Lua `nil`.

The diagnostics pin the path taken in the old bridge. `ChainTo`
returned a nonempty string other than `"null"` or the expected loop
name, and it passed the idle and release checks. `Loop` then returned
a non-boolean or raised. Reading an interned ID as string bytes
explains the wrong name and the ensuing `nil` result for a missing
animation. The log recorded neither the literal bytes nor the precise
Lua result. Without a recognised loop, the auxiliary fire cleared the
start pose before the first observation could publish it.

### Changes

- `mod/AgentBridge.lua` uses the shipped pair immediately for Alecto and
  skips both native data reads for that pair. The existing draw, stop,
  replacement and current-graphic checks still govern visibility. The
  auxiliary fire preserves the pose and its original age.
  `info.windupDiagnostics.rageGraphicChanged` records a graphic that
  ends the cue during native polling.
- `tests/test_bridge_mod.py` reproduces the first sample after both the
  draw and auxiliary fire, followed by the native loop and explicit
  end. A bogus binary successor reproduces the old loss with a missing
  loop and with a native lookup that claims the wrong animation loops.
  Existing lifecycle tests cover an unreadable current graphic,
  explicit loop draws, replacement, ordinary release, and non-auxiliary
  fire.
- `docs/knowledge/enemies_bosses.md` records the trace and diagnostic
  meanings. The observation format and Python policy are unchanged.

### Verification

- The committed regression tests used the baseline mod from
  `git show 2be67de:mod/AgentBridge.lua` in a temporary file. Both cases
  failed at the expected cue assertion, first after the blast and then
  on reaching the actual loop.
- The focused suite ran with `python -m pytest -q --tb=short
  tests/test_bridge_mod.py -k 'rage or windup or scripted_attack_only'`
  in the `hades` environment. 13 passed and 111 were deselected.
- The full suite passed with 1,268 passed and 16 skipped.
  Pyflakes and the whitespace check exited 0 without output.

```sh
HADES_TEST_RUNTIME="$HOME/projects/hades-agent/runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent
git diff --check
```

### Next live Alecto fight

Use the committed bridge and a normal-speed (`d.speed = 1.0`) room clip.
Match the Alecto row (`d.obs.room.name = "A_Boss02"`,
`d.obs.enemies[].name = "Harpy2"`) to the shot owner by ID.

1. From the drawn rage start, confirm that Alecto's `windup.kind` is
   `"pose"`, `windup.name` is `"AlectoRageBuild_Start"` and `windup.ago`
   starts near zero. The cue must be present on the first observation
   after the draw even when `d.info.shots[]` already includes the
   same owner's first `"HarpyBeamAlecto"` shot.
2. On consecutive observations through the drawn loop, including any
   later blast launches while the pose is visible, confirm that the
   name and kind persist and `windup.ago` increases from the original
   draw. Join an `event = "action"` frame from `inputs.jsonl` to a
   bridge observation carrying the cue. If a decision samples it below age 3.4 s with the
   hero inside 235 units and a safe escape heading available, it should
   move the hero away without a sword attack or special press.
3. Confirm that the rage cue disappears on the first sample after the
   end or a visible interruption, including an early break if one
   occurs. Later blasts alone must leave it absent. If the room never
   shows a particular type of interruption, that case still needs
   live coverage.
4. The room's `d.info.windupDiagnostics.loopFallback` should increase by
   one at each rage draw. `chainReadFailed`, `loopReadFailed` and
   `loopResolved` should show no increment from that draw.
   `loopObserved` should increase while the native read sees the loop.
   If `graphicReadFailed` increases instead, verify the full cue
   lifetime against the clip. If `rageGraphicChanged` appears, its value
   should be the replacement graphic, at the point the pose visibly
   ended.

Live confirmation remains open. The game was left offline.

### Round 2 (lead, after review of a97c8d6)

- Grok APPROVE with no findings. Antigravity CHANGES REQUESTED, P2: the chain and loop native read-failure cases were removed with the move off `AlectoRageBuild_Start`, leaving `chainReadFailed` untested. Restored as `test_windup_native_chain_read_failure_preserves_hook_cue` on `ScriptedCharge` (error and non-string returns for `ChainTo` and `Loop`; the drawn cue is kept and the counter is 1).
- P3 fixed by 080 (lead, merged after Grok and Antigravity APPROVE): `rageGraphicChanged` now lists each distinct graphic that ended a rage cue in the room, comma-separated and bounded.
