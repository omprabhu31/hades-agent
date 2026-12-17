# 124: close in on elite Witches instead of dodging every charge
Status: IN PROGRESS
Owner: Claude (lead)
## Goal
Groups of elite Witches (`LightRangedElite`) stop draining whole runs in Tartarus.
## Context
live082b lost both its first runs to them. With four or five alive, one charge is nearly always drawn, so the ranged dodge overrode the approach and the hero held or sidestepped at 500 to 900 units. Each bolt costs 4 or 5 HP.
## Scope
`agent/policy/heuristic.py` (`_update_witch_press`, `_ranged_threats`), `tests/test_witch_press.py`.
## Acceptance criteria
- Other threats are still dodged during a press; no change in boss rooms, Asphodel, or rooms without elite Witches.
- Live: less damage per room with two or more elite Witches, and more time within 300 units of an enemy (5% and 11% in the two lost rooms).
## Report
Open-loop replay and review outcome in LOG.md (2026-12-17 17:39 and 17:59 UTC). Open notes (P3): Brimstones outrank Witches as the target during a press; targets flip about every 2 s in replay; live check pending.
