# 037: Combat heuristic - beams, ranged enemies, heavy attack, trap guard at speed
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium), in its own worktree and branch `037-combat`

## Goal
Make the heuristic teacher (`agent/policy/heuristic.py`) take less damage from ranged enemies and use the heavy attack where it helps, so BC and PPO can learn both. Covers STATUS tasks 031, 032 and 033 (offline part only; live validation comes later from the lead).

## Context
- Read `AGENTS.md` (hard rules), `collab/STATUS.md` rows 029, 031-033, `docs/knowledge/enemies_bosses.md` (Brimstone, Doomstone, Witch, Inferno-Bomber rows and the beam section), `docs/knowledge/synthesis.md`.
- Damage ledger from live029+030 (`runtime/analysis/damage_by_attacker_029_030.txt`, git-ignored, read only): Brimstone beams 625 damage (most of any source), elite Witch 480, elite Inferno-Bomber 476, Doomstone 289. Per 1000 frames in view: elite Witch 76, Bomber 86, Brimstone 39, against Numbskull 16, Thug 17.
- Live bridge logs: `runtime/logs/live0*.jsonl` (0.3-1.7 GB each, one JSON per line; stream them, keep memory well under 4 GB). Obs lines look like `{"k": "obs", "d": {"obs": {...}}}`. Use them to see which fields already carry enemy shots (`AB.RecentShots` in `mod/AgentBridge.lua`: owner, name, origin x/y, angle, age) and whether `HeavyRangedWeapon` / Doomstone beam fires show up there.
- The heuristic already handles Meg's beam (`_BEAM_CUES = {"FuryBeamCharge"}`, `_BEAM_REACH`, dash-through logic). Reuse that pattern where it fits.
- The heuristic never presses SPECIAL (`agent/env/actions.py`: IDLE, ATTACK, SPECIAL, CAST, DASH), so BC and PPO never learn the heavy attack.
- Task 033: the heuristic's trap filter uses `_STEP = 60` and the navigator `SAFE_STEP = 70` (`agent/env/navigation.py`); at the fastest walk with boons (760 units/s) one 0.1 s decision walks 76 units, more than either. The macro already sizes its step from speed (`guard_step` in `agent/macro/driver.py`); do the combat side consistently, using only the walk speed visible to the agent (boons shown) or the worst case.
- The user (2026-11-28): ranged enemies (Numbskulls, Witches, Brimstones) hurt most; only light attack and cast are used, heavy attack never (a nitpick, fine if not optimal).

## What to do
1. **Beams (031).** Find out from the logs and the mod what a Brimstone/Doomstone beam looks like to the agent today. If the beam line is not exported, add it to the mod as a visible telegraph: the drawn `EnemyLaserPreview` line (origin, angle, length, age/phase), read-only, no game state writes, no hidden AI timers. Rule 5: only what is drawn on screen. Plumb it through `agent/env/observations.py` into the hazard rows the heuristic sees (and the encoder, if the encoder has a fixed layout, extend it and bump any schema version so old checkpoints fail loudly rather than silently). The heuristic steps out of the line (perpendicular), never walks along it, and closes in on the Brimstone from the side (60 HP, dies fast).
2. **Ranged closing (031).** For Witches, Bombers and Numbskulls, prefer closing the distance and killing over trading at range, within the existing safety checks. Base any thresholds on the docs and logs; cite them in comments.
3. **Heavy attack (032).** Situational SPECIAL: e.g. several enemies within the special's reach, or an armoured target. Get reach and timing for the starting weapon (Stygian Blade) from the docs or game scripts (`Contents/Resources/Content/Scripts/WeaponData.lua`, read only; quote at most short excerpts). Keep it behind a `HeuristicConfig` flag so the lead can compare light-only against with-special on the same rooms.
4. **Guard step (033).** Size the combat trap guard from walk speed as above; add a test with the quantised fixture showing the old step misses a trap at 760 u/s and the new one does not.
5. Offline evidence: where possible, replay logged frames through the new heuristic to show it would have stepped out of beams the old one stood in (count frames hero-in-beam before vs after the decision rule, on logged geometry). Label it as offline replay, not a live result.

## Scope
- May edit: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/observations.py`, `agent/env/navigation.py`, `agent/env/combat.py` (only if the new obs field needs it), `agent/learn/network.py` / `dataset.py` (only for the obs layout), `mod/AgentBridge.lua` (read-only export only), tests under `tests/`, `docs/knowledge/` notes.
- Must not touch: `agent/macro/*` (another agent owns it now), `scripts/run_agent.py`, `agent/runs.py`, `AGENTS.md`, `collab/STATUS.md`, `collab/handoffs/017*`. Append to `collab/LOG.md` only at the end, one entry.
- No game launch, no input to the game, no mod install, no network. Never touch saves. Never commit game files, logs or derived data (`runtime/` is ignored). No absolute home paths in committed files.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests` clean.
- Tests: beam row parsed and placed in hazards; heuristic steps out of a beam perpendicular and approaches from the side; special pressed in a crowd case and not in a lone-target case (with the flag on), never with the flag off; guard step test as in 4; mod test in `tests/test_bridge_mod.py` style for the new export (no writes to game tables).
- Commit on branch `037-combat` in your worktree with clear messages. Do not merge to main.

## Report
Fill in below: what changed (files, commits), the evidence for the beam export being visible information, offline replay numbers with commands, test results, open questions for the live session.
