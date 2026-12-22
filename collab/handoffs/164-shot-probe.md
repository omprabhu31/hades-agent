# 164: Shot probe logging and report
Status: DONE
Owner: Grok (implementation sub-agent)
Branch: `fix/164-shot-probe`

## Goal
The next live session logs enough data to decide, per weapon, whether positions calculated from a shot's launch match the real shots. Nothing about play changes.

## Context
- Read `collab/handoffs/163-visible-shots.md` sections 1, 2 and 5, `mod/AgentBridge.lua`, `docs/knowledge/camera_view.md`.
- Probe output belongs in `info.probe163` only. Policy, `obs`, CueView and driver code stay unchanged.
- Existing live logs have no `probe163` rows. The report script is tested on synthetic data only until the live session.

## Scope
May edit: `mod/AgentBridge.lua` (one delimited probe block and the call sites it needs), `scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file.
Must not: launch or touch the game, install the mod, send input, touch saves, edit `AGENTS.md`, `collab/STATUS.md` or `collab/LOG.md`, change the policy or `obs`.

## Acceptance criteria
- Parts A and B of 163 section 5, logging only.
- Report script prints per-weapon figures, part A, overflow, unmatched rows, and part C candidates.
- Tests listed in the brief.
- `pytest -q tests` and `pyflakes scripts agent` clean.

## Report

### Changes
- `mod/AgentBridge.lua`: probe block between `-- BEGIN probe 163` and `-- END probe 163`, switch `AgentBridge.Probe163Enabled` (default true). Fire, death, snapshot and load call into it under `pcall`. Output is `info.probe163`. Each launch or death row is sent at most 3 times, at most 32 of each per snapshot. Buffers hold 256 rows for 6 s and count overflow and unsent loss.
- `scripts/shot_probe_report.py`: reads jsonl `{t,k,f,d}`, deduplicates `probe163` rows, joins deaths to launches, flies the section 2 model, prints part A, part B and part C candidates.
- `tests/test_shot_probe.py`: probe stays out of `obs`; policy actions match with and without `info.probe163`; switch off leaves the rest of the snapshot unchanged; a probe error does not break a snapshot or the existing handlers; report handles missing, duplicated and overflowing rows.

### Deviations from 163
- `OnWeaponFired` carries `Volley` (`Combat.lua` uses `triggerArgs.Volley`) and does not carry `FireIndex`. `FireIndex` arrives on `OnProjectileDeath`. The join is owner and volley; `FireIndex` selects the pellet. One launch may match several deaths.
- 163's sketch reads `shot.name` from the old 2 s / 32-row `info.shots` list. The probe keeps its own 6 s / 256-row buffers and matches part A on the weapon name.
- `NearbyDangerId` is a field on the dash `triggerArgs` (`Powers.lua:906`), not a function.
- The whole 6 s buffer is not copied onto every snapshot. Each row is sent at most three times.
- The report never prints a bare `pass`. Part C is a clip check by eye. With enough deaths it prints `log limits met, part C unchecked` or `fail` or `not enough evidence`.
- Collision deaths leave the kinematic estimate in flight, so the 5% "still alive 0.1 s after death" line may fail even when death positions match. The figure is printed as 163 wrote it.

### Worst-case size
A synthetic snapshot with 32 launches, 32 deaths, part A, key sketches, 50 dashes and overflow counters encoded to 17,342 bytes of `probe163` JSON. The bridge still snapshots every 0.05 s of game time.

### Verification
- Split suite, three `nice -n 19` processes: 847+759+649 passed, 65+31+46 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 2255 passed, 142 skipped. A worktree has no `runtime/` folder, so the skips are the tests that need local logs, geometry or clips.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean.
- The report script was not run on real probe logs. Those rows do not exist yet.

### Unverified until the game runs
- Whether `ProjectileExists`, `GetIdsByType` and the draw groups return ids.
- Whether wall and range ends raise `OnProjectileDeath`.
- Live join rates, overflow in a real fight, and part C clip checks.
- The 5% still-alive line on real collision deaths.

### Open
Lead installs the mod and runs the live session. Then `python scripts/shot_probe_report.py` on that session's jsonl, and a person checks the part C frames.
