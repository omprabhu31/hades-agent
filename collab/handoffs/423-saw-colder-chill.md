# 423: the saw blades' rows with her colder Chill
Status: DONE (merged 2027-01-01)
Owner: Claude (lead)
## Goal
The policy gets the estimated places of the Temple's saw blades (290, 403) also with `MaximumChillBonusSlow` on the tray. In live153 he lost 160 HP to blades in a visit without these places; how much of it they would have saved is not known.
## Decision
The user ruled on 27 December that the two traits that do slow shots (`FreezeTimeDashTrait`, `SlowProjectileTrait`) stay out. `MaximumChillBonusSlow` is neither: it was kept out as an unchecked slowdown of enemies. The user on 1 January 2027 allowed the saw blade, alone, with this trait, alone (`AGENTS.md`).
## Measured
403's open question counted all slowing traits together (61 launches, 101 blades). Split by the exact traits on the tray (`runtime/analysis/423/by_trait.py LIVE`; live130, live147, live149, live153): with `MaximumChillBonusSlow` as the only slowing one 49 launch times, 74 blades scored, median 9, 90th percentile 11, largest 16 units. Ten of the 74 were scored with no flight time; the other 64 alone give 9, 11 and 16. The logs do not tell whether the second slowdown was running at a launch. Without a boon of hers: 11, 17 and 23 (403). 36 of the 49 are from live153. With `DemeterRetaliateTrait` beside it only 5 were scored, so any other slowing trait still hides them.
## Change
`agent/env/shot_view.py`: with exactly this slowing trait on the tray only the weapons of `CHECKED_WITH_COLDER_CHILL` (the saw blade) keep their rows; all others are dropped as before. The six gates are as they were.
## Live check
`runtime/analysis/423/by_trait.py` and `403/chill.py LIVE`, only visits with this trait as the only slowing one, listed by visit. Base: 8 hits in 35 launches (live153; three more of that visit's 38 had `IceStrikeArrayTrait` alone). After 40 launches: pass at 4 or fewer, revert at 8 or more; at 5 to 7 go on to 80 and pass at 10 or fewer, else revert.
## Checks
`tests/test_shot_view.py` and `tests/test_theseus_marks.py`.
## Reviews
Claude: merge. Codex: merge after fixes (the base and wording above, the Hydra's Roar case of the test, a test of the trait taken and lost in flight). Applied by the lead, not reviewed again.
