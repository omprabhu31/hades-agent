# 046: Inferno-Bomber lobs and kill speed
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal

The hero takes clearly fewer hits from Inferno-Bomber lobs (ordinary `BloodlessGrenadier` and the elite mini-boss in A_MiniBoss01), and kills Bombers sooner, using only what a player sees. The bridge also logs the drawn bomb reticles so a later task can give them to the policy once a live check confirms them.

## Context

- Read `AGENTS.md` (rules 4, 5, 8; the heuristic is the BC teacher), `collab/handoffs/040-ranged-killers.md` (all rounds; the lob and cluster work, the replay method and its known limits), `docs/knowledge/enemies_bosses.md` (Inferno-Bomber, Bother, "Bomb reticle", the elite Bomber notes) and `docs/knowledge/lightning_warnings.md` (the 050 pattern for log-only ground warnings).
- 040 (merged) cut cluster exposure 431 -> 44 but left ordinary lobs level with main: on live032, 20 of 41 matched lob hits still land in the projection (`tests/offline_ranged_replay.py`). The lob sidestep keys on the drawn `Enemy_BloodlessGrenadierAttack_Charge` pose (reach 1400). A lob is aimed where the hero stood when it was thrown.
- 041 (merged) changed `agent/policy/heuristic.py` heavily (Meg, elapsed-frame clock, pose-age calibration of seconds per frame); build on it, do not regress its tests or `tests/offline_meg_*`.
- 050 (merged) exports Fury lightning as `info.groundWarnings` rows `{kind, x, y, age}` with no radii, log-only until a live check confirms the rows are on screen, not lagged, and the drawn size. The bridge does not export `BlastWarningDecal` reticles today.
- Obs layout v4 must not change.

## Rule 5 (visible information only)

Policy input: drawn poses and their ages, positions, facings, health bars, bridge frame counts. A reticle is drawn on the floor, but until the live check it is log-only, as 050's rows are: export reticles into `info.groundWarnings` (new `kind`, no radius unless the drawn size is established), never into `obs`, and the policy must not read them. Hidden values (AI timers, target choice, RNG, landing points not yet drawn) may be used only for evaluation labels.

## Scope

May edit: `agent/policy/heuristic.py`, `tests/test_policy_heuristic.py`, `tests/offline_ranged_replay.py` (or a new offline script), `mod/AgentBridge.lua` and `tests/test_bridge_mod.py` (reticle export only), `docs/knowledge/enemies_bosses.md`, `docs/knowledge/lightning_warnings.md` (or a new reticle note), this handoff's Report section.
Must not touch: obs layout v4 (`agent/env/observations.py`), `agent/macro/*`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, saves, the game, the installed mod. Do not launch the game.

## Acceptance criteria

- Bridge: reticle rows (Inferno-Bomber lob and cluster, Bother) in `info.groundWarnings`, following 050's patterns (hooks observe only, original called once with args, returns and errors preserved, state under `AgentBridge`, sections under `pcall`); Lua fixture tests; rules 4, 5 and 8 argued in the report; a live check plan in the docs (on screen, lag, drawn size).
- Policy: lob hits and Bomber kill time measured offline on the live032 logs against main with the 040 replay method (state its limits), reported for ordinary Bombers and the elite separately, with Witch, Doomstone, cluster and Meg numbers showing no regression. Report negative results honestly.
- New behaviour tests fail on main. `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` both clean.
- No home paths, secrets or personal details in committed files; short cited script excerpts only. British English, no em-dashes. Commit on the branch only, staged by path.

## Report

(owner fills in: changes, verification, open issues, disagreements)
