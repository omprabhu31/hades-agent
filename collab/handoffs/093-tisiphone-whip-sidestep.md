# 093: Tisiphone whip combo, step off her facing
Status: OPEN
Owner: Claude subagent (implementation; Codex out of usage until 01:54)

## Goal
Cut the whip combo damage against Tisiphone (519 raw on 55 hits in sessions 070 and 071) by moving the hero off her lunge line during `Fury3BeamCharge`, without walking into the orb ring that the same pose can start.

## Context
- Read AGENTS.md and the 092 Report (`collab/handoffs/092-tisiphone-whip-combo.md`), which is the analysis this implements. Knowledge: `docs/knowledge/enemies_bosses.md`, Tisiphone section (whip lunge, ring geometry, what the heuristic does after 085 and 086).
- Mechanics (092): combo1 and combo2 are an attached trapezoid, 460 forward and 210 to either side at the far end, that lunges 410 to 610 units along her facing in the 0.4 s after the charge. She does not move or turn during the long charge (0.65 s). Combo2 re-aims at the hero on a one-to-two-frame `Fury3BeamCharge`, then lunges again. Combo3 is a 450-radius burst about 0.55 s after the short charge, on the same facing. The slash corridor is about 230 units either side of her line and about 1100 long.
- Current behaviour (085): while `Fury3BeamCharge` is drawn the hero keeps 520 units from her and holds fire, ignoring her facing; a charge last sampled between 0.35 and 0.52 s starts the reconstructed orb ring (460-unit core plus orb paths). Backing straight out keeps the hero on her line.
- Lead decisions:
  1. Long charge: bias the heading sideways off her facing (about 220 units of side clearance by the end of the charge) while it keeps gaining distance from her, from the first sample. Do not spend the dash for this. Until the charge is old enough to rule out the ring, the heading must still keep the existing outward bias and must not end a decision inside the 460 ring core; 092 found that a pure sideways walk finished inside the core on 11 of 21 ring-length charges.
  2. Short charge (combo2): dash off the new facing if the dash is available, then keep walking off that line for about 0.55 s so combo3's 450 burst misses. If the dash is on cooldown, walk.
  3. Only visible inputs: her position, facing and the `Fury3BeamCharge` pose age, all already in `obs`. No mod change.
- Offline tools: `tests/offline_tisiphone_replay.py` (decision replay against main on sessions 070 and 071; see its usage). 092's counterfactuals moved the hero and left her recorded path alone; a similar check on the recorded charges is the main evidence here.

## Scope
- May edit: `agent/policy/heuristic.py`, tests (new `tests/test_tisiphone_whip.py` or the existing Tisiphone tests), `tests/offline_tisiphone_replay.py` if a whip metric is needed, `docs/knowledge/enemies_bosses.md` (the "what the heuristic does" note), and this handoff's Report.
- Must not touch: the mod, `agent/env`, `collab/STATUS.md`, `collab/LOG.md`, AGENTS.md, other handoffs. Do not launch the game, touch saves or install the mod.
- Branch `fix/093-tisiphone-whip` from main. Commit only there, staging specific paths. No absolute home paths or personal details in committed files; British English, no em-dashes.

## Acceptance criteria
- Unit tests for: the long-charge heading gains side and distance from the first sample; no decision ends inside the 460 core before the ring can be ruled out; the short charge dashes off the new facing when the dash is free, walks otherwise, and keeps walking off the line through the combo3 window; Megaera and Alecto unaffected.
- A counterfactual over every recorded whip hit (55) and every ring-length `Fury3BeamCharge` (21) in sessions 070 and 071, using the new decisions against her recorded path: hits that would be cleared, and any decision that ends inside the ring core or an orb path. Report both tables.
- `tests/offline_tisiphone_replay.py` against main: decisions that differ, only inside `Fury3BeamCharge` windows and the hold after them; 0 differences in Megaera and Alecto fights.
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q -p no:cacheprovider tests`, `pyflakes scripts agent`, `git diff --check main...HEAD` clean. Mutation-check the new tests.

## Report
(owner fills in: changes, verification with counts, counterfactual tables, open issues, disagreements)
