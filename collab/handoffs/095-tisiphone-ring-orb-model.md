# 095: Fix the Tisiphone ring orb model
Status: IN PROGRESS
Owner: Codex

## Goal
The policy's model of Tisiphone's ring (HarpySlowBeam360) must predict where the orbs are well enough that the hero is not hit while standing still in a spot the model calls safe. Success means fewer modelled-safe ring hits on recorded fights, with no extra whip or side-beam contacts and no new idling.

## Context
- **Source:** live session 073, Tisiphone episode 102. It was lost with her 19 HP from death, and idle ring hits cost 56 raw. Analysis: `runtime/analysis/live073/b03_check.md` in the main checkout (git-ignored, read only), section 2 "Ring hits on an idle hero" and follow-up P1. Scripts and outputs sit beside it.
- **Key findings:**
  - Of 32 live073 ring hits, 24 came with the hero idle at the last decision. On 29 of 32 the nearest modelled orb was more than 40 units away.
  - The typical hit: idle 490 to 550 units from her, 12 to 32 degrees anticlockwise of her ring facing, 1.2 to 1.3 s after the first orb.
  - `b03_ringsense.py` (`ringsense.txt`) refits against 56 ring hits from live073, live072 and live071 episode 57, with the first-orb time free by up to 0.1 s. Anticlockwise spokes (+10 degrees, the sign of `ProjectileAngleOffset = 10` in `EnemyWeapons.sjson`) put the nearest orb within 60 units on 47 hits, against 22 for the policy's clockwise spokes (medians 36 and 82 units).
  - Some rings fit only clockwise (episode 102, 81.99 to 83.99 s). The fit does not depend on her facing (`ringsense_byring.txt`).
  - On a stationary hero (`ringidle.txt`), neither sense fits well. Anticlockwise explains 18 of 33 hits and predicts 42 contact events, 14 with a hit. Clockwise explains 9 and predicts 17, 6 with a hit.
  - So the sense, the first-orb direction, the timing or the per-tick start angle may all be off. Find out which with evidence before changing anything.
- **Code:** `agent/policy/heuristic.py`.
  - Constants: `_TISIPHONE_RING_*`, around lines 268 to 288. The comment says the fit was to eight live070b hits.
  - Ring start: `_tisiphone_threats`, around line 2004.
  - Lanes: `_tisiphone_ring_lanes`, around line 2211.
  - State: `self._tisiphone_ring`.
- **Game data:** `HarpySlowBeam360` in the game's `EnemyWeapons.sjson`, `WeaponData.lua` and `EnemyData.lua`. The scripts are under `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/`. Read them; quote only short excerpts in committed files.
- **Recorded data, in the main checkout's `runtime/`:**
  - Bridge logs: `runtime/logs/live073.jsonl`, `live072.jsonl`, `live071b.jsonl` and the 070b/070c logs. These are 0.5 to 1.1 GB, so stream them.
  - Per-fight extracts: `runtime/analysis/live073/b03_073_fight*.jsonl` and `runtime/analysis/live072/b03_07*_fight*.jsonl`.
  - Hidden `info` holds the hit ledger (`heroDamage`) and possibly the shot positions (`info.shots`). These are fine for fitting offline; check whether they include the orb positions.
- **Replay:** `tests/offline_tisiphone_replay.py` covers live070b, live070c and live071b. Add the live072 and live073 fights if you can. `runtime/analysis/live073/b03_replay.py` and `b03_ringgeom.py` rebuild the orbs from replayed state.
- **Related P2, out of scope unless your fix needs it:** the policy barely attacks while a ring is tracked (0.011 against 0.045 presses per decision in episode 102). If the corrected model ends rings sooner for the hero, say so with numbers.

## Scope
- **May edit:** `agent/policy/heuristic.py`, tests under `tests/`, `tests/offline_tisiphone_replay.py`, and this handoff's Report section. Fitting scripts go under the main checkout's `runtime/analysis/live073/` (git-ignored) or your worktree's `runtime/`.
- **Must not touch:** `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `mod/`, `docs/blog-draft.md` and `docs/meg-fights.png`.
- Keep the change narrow: the ring model, and its timing or margin if the evidence says so. If no single model fits the data, a conservative union of both senses near her facing is acceptable, but show what it costs in idling or attack uptime.

## Hard rules
- **Visible information only.** The policy uses `obs` (what is on screen) and its own input history. Hidden values (`info`) may be used only for fitting, logging and offline evaluation, never as policy input. If the orbs themselves are in `obs` as visible projectiles, say so; using what is drawn is allowed.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, and no em-dashes in docs and comments.
- Commit only on your worktree branch `fix/095-tisiphone-ring-model`. Stage specific paths.
- Every number in the report must trace to a command you ran.

## Acceptance criteria
- Show the fit over every recorded ring hit, from 070b to 073:
  - nearest-orb distance for the current model against the new one;
  - how many hits the model calls safe (more than the margin away);
  - how many contact events it predicts with no hit.
- Add tests that pin the new geometry, at least one built from a recorded live073 hit the current model calls safe. They must fail on main and pass after the fix.
- Run the replay on the Tisiphone fights (070b, 070c, 071b, plus 072 and 073 if added). Report:
  - decisions changed;
  - modelled contacts with the recorded ring orbs, before and after;
  - whip and side-beam modelled contacts, before and after;
  - idle decisions and attack presses during rings, before and after.
- Megaera and Alecto fights: 0 changed decisions.
- These must be clean: `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, and `git diff --check`.

## Report
(owner fills in: changes, verification, open issues, disagreements)
