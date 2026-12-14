# 100: Alecto's homing saw: keep moving and stop planted swings while a saw may be alive
Status: OPEN
Owner: Claude subagent

## Goal
Cut saw hits in Alecto fights. The saw (HarpyWhipShot, HarpyWhipShotRage) does about half her damage on current code and is not in obs once thrown. Using only visible information (her drawn `AlectoWhipShotCharge` pose, its age, her position and facing, the hero's own state), change the heuristic so the hero is not idle or planted swinging near her while a saw may be alive, without a large loss of attack uptime.

## Context
- Analysis: `<repo>/runtime/analysis/alecto/b02_check.md` (Q1 and the P2 saw recommendation), scripts and outputs in the same folder (`b02_sawstats.py`, `b02_sawexposure.py`, `b02_bursts.py`, `b02_classify.py`, `b02_harness.py`, `b02_replay.py`, `replay_*.jsonl`). Fight extracts: `<repo>/runtime/analysis/live074/b02_*.jsonl`.
- Findings: launch 0.94-1.14 s after the pose (0.61-0.66 s enraged), at her position along her facing; homing 400 units/s, 12 s fuse; hero speed 540. Hit causes: attacking with an invisible saw alive 39 hits (273 raw), idle inside the 1.6 s departure guard 24 (168), dash cooling 14, walking 11, idle 5. Swinging within 240 of her drew 13.6 saw hits per 100 decisions vs 4.6-6.2 walking, 3.8-4.5 idle. Dashing after the first hit did not end bursts. No validated saw path model (dead reckoning inconclusive).
- 097 (merged) added rage-spoke gap walking; `tests/offline_alecto_rage_replay.py` replays Alecto fights open- and closed-loop; reuse it.
- Code: `agent/policy/heuristic.py` `_ALECTO_*` constants, `_alecto_threats`, the saw departure guard, `_evade_ranged`, `_choose`.

## Scope
- May edit: `agent/policy/heuristic.py`, tests under `tests/` (extend `tests/test_alecto.py`, `tests/offline_alecto_rage_replay.py` or a new offline saw replay), this handoff's Report.
- Must not touch: `mod/`, `agent/env/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Visible information only: the policy uses obs and its own input history; `info` (shots, heroDamage, enemy health) only for fitting and offline scoring.
- A live session is running on this Mac. Do NOT run the full test suite; run only the test files you touch, under `nice -n 19`. Do not launch the game, touch saves or install the mod.
- Public repo: no absolute home paths or personal details in committed files. British English, no em-dashes. Commit only on `fix/100-alecto-saw` in your worktree, staging specific paths. Every number traces to a command you ran.

## Acceptance criteria
- Offline replay of the 071-074 Alecto fights, main vs fix: decisions changed; idle and planted-swing decisions within 240 of her while a saw may be alive (pose in the last 4 s, or your justified window); recorded saw hits that occur in decisions the fix changes, and what it does instead; attack presses overall (uptime loss stated); rage-bolt exposure (097 metric) must not rise; Megaera and Tisiphone 0 decisions changed.
- Regression tests from recorded frames that fail on main and pass after.
- Targeted tests, `pyflakes scripts agent`, `git diff --check` clean.

## Report
(Owner fills in.)
