# 096: Tisiphone ring orbs: gaps between spokes and late arrivals
Status: IN PROGRESS
Owner: Codex

## Goal
Close the two remaining holes in the policy's model of Tisiphone's ring (HarpySlowBeam360), both found in the 095 reviews. Recorded ring hits on a hero the model calls safe should fall below 32 of 66. Whip and side-beam contacts must not rise, and idling or lost attacks during rings must not rise much.

## Context
- **095 (merged 2daf818)** made the spokes turn anticlockwise (+10 degrees per spoke) and kept mirrored clockwise rays within 60 degrees of her facing. Read `collab/handoffs/095-tisiphone-ring-orb-model.md` (brief and Report). Its fitting and replay tools are under `runtime/095/` in the 095 worktree. Copy them; the main checkout's `runtime/` is git-ignored. The worktree is `<home>/.t3/worktrees/hades-agent/t3-7b280fc9-6c227c3d76c92c6f/runtime/095/` (`fit.py`, `tick_evidence.py`, `variants.txt`, `idle_runs.py`, `replay.txt`, extracts `live*.jsonl`). `tests/offline_tisiphone_replay.py` on main already covers the 070b to 073 fights and reports safe, events without a hit, ring, whip and side contacts, ring idling and attacks.
- **Hole 1: gaps between spokes (Grok, P2).**
  - Nine stationary hits lie more than 40 units from every modelled orb. Shifting a ring's start by up to 0.4 s does not bring any of them within 40.
  - The hero stands between 10-degree spokes outside the dense core, beyond about 461 units, where the 40-unit margin does not bridge the gap. Perpendicular distances are 40.4 to 45.4 units.
  - Cases: live073 fight 2 frames 116588, 116605, 116622 (bearing +55.7 degrees, 543 units out, 40.7 off the 60-degree ray); live071b frame 59135 (45.4); live072 frames 34885 and 34903 (45.1) and 36609 and 36627 (40.5); live073 frame 118177 (40.4).
  - Antigravity's analysis puts 34885, 34903, 36609, 36627 and 118177 between spokes at 40.5 to 49.4 units.
  - Likely causes, unverified: the orb's real hit radius, the hero's footprint, and the hit ledger lagging a frame while both move. Check the orb's collision size in the game data (`HarpySlowBeam` in `EnemyProjectiles.sjson`) and the hero's.
- **Hole 2: late arrivals (Antigravity, P2).**
  - 13 hits arrive 0.25 to 0.83 s into a tick at 49 to 178 degrees from her facing, with the policy's clock error only -0.012 to +0.043 s.
  - Frames: 59125, 59135, 71893, 116588, 116605, 116622, 117052, 117068, 118357, 118385, 58826, 71612, 71643.
  - They arrive at about 0.0045 to 0.0055 s per degree, against the modelled 0.0025 s per degree (0.025 s per 10-degree spoke).
  - A global slower spiral (`6,-25,.032,global` in `variants.txt`) cuts the safe count only to 29, and raises events without a hit from 70 to 141. The spiral may not be uniform: for example a second ring, orbs fired in pairs, `ProjectileInterval` applying differently, or her turning during the tick. The frames 116588 to 116622 appear in both holes.
  - Read `HarpySlowBeam360` and `HarpySlowBeam` in `EnemyWeapons.sjson`, `EnemyProjectiles.sjson` and `WeaponData.lua` (`ProjectileInterval`, `NumProjectiles`, `ProjectileAngleOffset`, `FireTicks`, any `Spread` or `ProjectileAngleStart`, and the beam parent's fields). Check `info.shots` in the logs for the launch angle and time of each orb, if it is there; it is fine to use for fitting.
  - The game scripts are under `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/`.
- **Clip frames** of episode 102's rings are in `runtime/analysis/live073/frames/`. Antigravity read `ep102_clip107.9_tile.png` as the ring filling screen-clockwise.
- **Code:** `agent/policy/heuristic.py`: the `_TISIPHONE_RING_*` constants (around line 268) and `_tisiphone_ring_lanes` (around line 2218).

## Scope
- **May edit:** `agent/policy/heuristic.py`, tests under `tests/`, `tests/offline_tisiphone_replay.py`, and this handoff's Report section.
- **Must not touch:** `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `mod/`, `docs/blog-draft.md` and `docs/meg-fights.png`.
- Prefer a model grounded in the game data. If the data does not explain the late arrivals, a conservative lane widening (a margin that grows with range, or a time window per spoke) is acceptable, provided you report its cost in idling and attack uptime.

## Hard rules
- **Visible information only.** The policy uses `obs` (what is on screen) and its own input history. Hidden values (`info`, including `info.shots`) may be used only for fitting, logging and offline evaluation, never as policy input.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, and no em-dashes in docs and comments.
- Commit only on your worktree branch `fix/096-ring-gaps-late`. Stage specific paths.
- Every number in the report must trace to a command you ran.

## Acceptance criteria
- For each hole, give the evidence for its cause, or say plainly that the cause is unknown and what the fix assumes.
- Fit over all 66 recorded ring hits, comparing main (095) with the new model:
  - how many hits are called safe, overall and for a stationary hero;
  - the median distance to the nearest orb;
  - predicted contact events with no hit.
- Add tests, at least one per hole, built from the frames above. They must fail on main and pass after the fix.
- Replay with `tests/offline_tisiphone_replay.py`, against main. Report:
  - decisions changed;
  - ring, whip and side-beam contacts;
  - idling and attack presses during rings, and idle runs of 10 or more decisions;
  - Megaera and Alecto: 0 changed decisions.
- These must be clean: `HADES_TEST_RUNTIME=<repo>/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, and `git diff --check`. Here `<repo>` is the main checkout.

## Report
(owner fills in: changes, verification, open issues, disagreements)
