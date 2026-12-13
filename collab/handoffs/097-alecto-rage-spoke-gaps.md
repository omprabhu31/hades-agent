# 097: Alecto rage bolts: stand in a spoke gap, not on a spoke
Status: IN PROGRESS
Owner: Codex

## Goal
During Alecto's rage build (HarpyBuildRageBlast), the hero should stand or move in a gap between bolt spokes instead of standing still on a spoke. Recorded rage-bolt volleys that land on a hero the policy leaves on a spoke should fall clearly, without raising saw, lunge or lightning exposure or cutting attack uptime much outside the rage hold.

## Context
- **Analysis:** `runtime/analysis/alecto/b02_check.md` in the main checkout (git-ignored; read it from `<repo>/runtime/analysis/alecto/`, where `<repo>` is the main checkout path you are given). Scripts there: `b02_spokegap.py`, `b02_harness.py`, `b02_holdtrace.py`, `b02_ragefacing.py`, `b02_bolttiming.py`, `b02_boltmodel.py`, `b02_replay.py`, `b02_classify.py`. Fight extracts (A_Boss02 bridge rows): `<repo>/runtime/analysis/live074/b02_*.jsonl` (live070b, 071b f0-f3, 072 f0, 073 f0-f1, 074 f0-f1). Copy what you need into your worktree's `runtime/097/` (git-ignored).
- **Findings (lead re-ran b02_spokegap.py and got the same numbers):**
  - Ten bolt spokes, 36 degrees apart, anchored on her facing (`boss["angle"]` in obs), which stays fixed through a build. Five volleys 0.75 s apart (`_ALECTO_RAGE_HOLD = 3.4`).
  - On the 071-074 fights, 210 volleys: hit 75 of 102 when the hero was within 45 units sideways of a spoke, 5 of 108 when 45 or more. By angular offset from the nearest spoke: 0-6 deg 56/72, 6-12 deg 19/77, 12-18 deg 5/61.
  - 48 hits (189 raw) were on a hero standing still 250-460 units out while the hold was active. The report traces the standing still to the second `_evade_ranged(..., preferred)` call in `_choose` (around heuristic.py line 3728), which turns approach and casts into "stand still" while the 235-unit spacing zone is urgent. Verify this.
  - The 235-unit escape (`_ALECTO_RAGE_ESCAPE`) works: 4 hits inside it. Builds starting within 95 units cost 68 raw (P3, out of scope unless the fix covers it cheaply).
  - Mid-gap bearings are her facing + 18 + 36k degrees (check the sign and anchor against the data before relying on it).
- **Code:** `agent/policy/heuristic.py`: `_ALECTO_*` constants (around line 195), `_alecto_threats` (around line 1877), `_alecto_close_escape`, `_evade_ranged`, and the `_choose` flow. `_RangedZone` supports lanes (`(sin, cos)` normals, `forward_reach`); 095/096 built Tisiphone ring lanes in `_tisiphone_ring_lanes` and may be a useful pattern.
- Game data for the bolts: `HarpyBuildRageBlast` in `EnemyWeapons.sjson` / `EnemyProjectiles.sjson` / `WeaponData.lua` under `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/` (projectile speed, spread, count, collision size). Use it to ground lane width.

## Scope
- **May edit:** `agent/policy/heuristic.py`, tests under `tests/` (a new `tests/test_alecto.py` and, if worth it, `tests/offline_alecto_replay.py` modelled on `tests/offline_tisiphone_replay.py`), and this handoff's Report section.
- **Must not touch:** `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `mod/`, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- **Visible information only.** The policy uses `obs` and its own input history. Hidden values (`info`, including `info.heroDamage` and `info.shots`) are for fitting, logging and offline evaluation only, never policy input.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, no em-dashes in docs and comments.
- Commit only on your worktree branch `fix/097-alecto-rage-gaps`. Stage specific paths.
- Every number in the report must trace to a command you ran.

## Acceptance criteria
- Evidence for the spoke geometry used (game data and/or the recorded volleys), and for the cause of standing still.
- Offline replay of the 071-074 Alecto fights (and 070b if useful), main against the fix:
  - decisions changed;
  - rage volleys with the hero within 45 units sideways of a spoke at arrival (as the policy would place it; a replay holds the recorded hero position, so also report the policy's chosen heading/target per decision during holds and whether it heads to a gap);
  - stand-still decisions during rage holds;
  - attack presses during and outside holds;
  - exposure to the saw departure lane and lunge zone during holds (must not rise).
  - Megaera and Tisiphone fights: 0 changed decisions (use `tests/offline_tisiphone_replay.py` and an equivalent check for Megaera).
- Tests built from recorded frames that fail on main and pass after the fix (at least: hero standing on a spoke during a hold moves to a gap; hero already in a gap is not pushed onto a spoke).
- Clean: `HADES_TEST_RUNTIME=<repo>/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, `git diff --check`.

## Report
(owner fills in: changes, verification, open issues, disagreements)
