# 170: No attack cues from enemies out of view in the encoder

Status: DONE, awaiting review
Owner: Claude (implementation subagent)
Branch: `fix/170-encoder-cues`

## Goal

The learned policy's input holds no attack cue of an enemy out of view, under
the same rule the heuristic already follows (AGENTS.md hard rule 5, 162).

## Context

162 filters the heuristic's observation with `CueView`. Its open list noted
that `agent/env/observations.py` still read the same fields unfiltered.

## Scope

`agent/env/`, the scripts that call it, tests, this file. `CueView`'s code is
unchanged, because another branch is adding shot rows next to it.

## Report

### Change

`HistoryEncoder` owns a `CueView` and applies it at the start of `encode`.
`reset()` makes a new one, and `CueView` itself starts again when the room name
or depth changes. The time passed to it is the bridge frame difference times
the nominal 0.05 s, and 0 for a frame encoded twice after a step timeout. The
observation size stays 489. No heuristic code changed.

### Paths into the encoder

| Path | How it gets there |
| --- | --- |
| Live env | `HadesCombatEnv.reset` and `step` call `HistoryEncoder.encode` |
| PPO | `train_ppo` and `PPOTrainer.collect_episode` store what the env returned |
| Evaluation | `eval_policy` passes on what the env returned |
| Behaviour cloning | `build_dataset` has its own `HistoryEncoder`; `train_bc` uses only that |

The stateless `encode_observation`, `encode_attacks` and `encode_cues` do not
filter. Outside tests only `HistoryEncoder` calls them. `info["raw_obs"]` stays
as the bridge sent it: the heuristic applies its own `CueView`, and filtering
twice would hand it rewritten ages. The navigator also gets unfiltered rows,
but reads none of the cue fields.

### Checkpoints and datasets now inconsistent

Every checkpoint was trained on unfiltered input. These still load, with no
warning, and now receive input unlike their training data:

- `bc-v12-live052-s1`, `-s2`, `-s3`
- `bc-v12b-all-s1`, `-s2`, `-s3`
- `ppo-v12b-c1`, `-c2`, `-c3`, `-c3b` (49 files)

All older checkpoints (BC up to v11, PPO up to v11-c2) already failed to load.

No encoded dataset is stored: `build_dataset` encodes the raw logs again each
time, so the logs stay usable and only the vectors differ. On the eight logs
of v12b (v12 used the three live052 ones):

| Log | Samples | Changed | Launch | Pose | Pose age | Beam fire |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live025 | 26,226 | 4,751 | 4,186 | 907 | 951 | 0 |
| live025b | 72,949 | 18,558 | 17,322 | 1,532 | 1,704 | 0 |
| live027 | 9,040 | 1,906 | 1,758 | 207 | 225 | 0 |
| live027b | 44,979 | 4,728 | 4,381 | 501 | 550 | 0 |
| live029 | 11,088 | 2,981 | 2,836 | 191 | 211 | 0 |
| live052 | 9,792 | 3,338 | 3,158 | 363 | 377 | 3 |
| live052b | 3,959 | 1,517 | 1,446 | 86 | 90 | 5 |
| live052c | 46,481 | 13,659 | 12,784 | 1,514 | 1,622 | 29 |
| Total | 224,514 | 51,438 (22.9%) | 47,871 | 5,301 | 5,730 | 37 |

The launch, pose, pose age and beam fire columns count samples in which that
field changed in any enemy slot, so they overlap. No other field changed.

Needed before a learned policy is used again (nothing was retrained):

1. Clone again from the logs. The v12b validation scores and the held-out
   comparison in STATUS belong to the old input.
2. Run PPO from the new clone, not from a `ppo-v12b` checkpoint.
3. Evaluate again. The recorded live results of BC v12b and PPO v12b used
   off-screen cues, so they should not count as rule-5 results.

### Open

- Decision for the lead: `CHECKPOINT_VERSION` is still 4. Raising it would
  refuse the ten runs above instead of loading them silently. I left it
  because it would also block a deliberate comparison with the old policies.
- These logs predate `obs.view` (166), so their box is centred on the hero.
  Live it is centred on the picture. The two differ at room edges, so a clone
  from old logs still sees a slightly different filter from the live one.
- As in 162: off-view enemies keep position, facing and stored ammo, and
  `firedAgo` of traps that are not aimed has no view gate. The encoder's trap
  slots therefore still carry it.
- As in 162, the first decision of an episode takes ages as exported. An env
  reset in mid-fight forgets which attacks were out of view, as a policy reset
  does for the heuristic.
- `docs/knowledge/camera_view.md` ("Attack cues") still names only the
  heuristic. It was outside the scope.

### Verification

- Suite in four parallel parts with `HADES_TEST_RUNTIME` set: 2,553 passed,
  23 skipped (local extracts, geometry and one log not present here).
- `python -m pyflakes scripts agent`: clean.
- `tests/test_encoder_cues.py`: 17 tests. The first two run on all five paths,
  PPO and evaluation through the scripts' own episode functions.
  - Filter call removed: 17 of 17 fail.
  - `reset()` keeping the old filter: the encoder, env and dataset reset
    tests fail (4).
  - `CueView`'s room-visit reset removed: the room-visit test fails.
  - A repeated frame counted as elapsed time: 6 fail.
- Heuristic: teacher actions on live052, live052b and live052c (60,232
  decisions) are identical at 07486d2 and on this branch.
- Scripts and output: `runtime/analysis/170-encoder-cues/` (ignored) in the
  implementation worktree.

## Lead's decision (2026-12-23)

`CHECKPOINT_VERSION` is now 5. The ten runs trained on unfiltered cues are
refused instead of loading without warning, because playing them would break
hard rule 5. An old comparison can still be made from the commit it ran on.

## Review changes (2026-12-23)

Antigravity and a fresh Claude session approve with changes. Taken by the lead:

- **Trap launches and lit fuses** of units out of view also passed (Claude's
  finding; in part of live096, 108 of 17,102 decisions had a trap launch
  outside the picture and 10 a lit fuse). `CueView` now withholds both unless
  they were seen, so the heuristic no longer gets them either. In an open-loop replay of
  live096 (27,421 decisions) 65 had an off-view trap launch and 377 an off-view
  lit fuse; none of the heuristic's actions changed. This supersedes
  the note above on `firedAgo` of traps.
- Tests for the time passed to the filter over skipped, repeated and backwards
  frames, and for refusing version 4.
- The refusal names the version found and the reason. The lines above that say
  the ten runs still load and the version is still 4 describe 7726671.

Not taken: `filter_offscreen_enemies` removes rows before `CueView`, so an
enemy coming back counts as a spawn. The option is experimental and off.
