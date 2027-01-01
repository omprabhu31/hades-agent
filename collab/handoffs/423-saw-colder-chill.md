# 423: the saw blades' rows with her colder Chill
Status: IN REVIEW
Owner: Claude (lead)
## Goal
The policy gets the estimated places of the Temple's saw blades (290, 403) also with `MaximumChillBonusSlow` on the tray. It cost 160 HP in live153 that it did not.
## Decision
The user ruled on 27 December that the two traits that do slow shots stay out, and on 1 January 2027 allowed the saw blade, alone, with this trait, alone (`AGENTS.md`).
## Measured
403's open question counted all slowing traits together (61 launches, 101 blades). Split by the exact traits on the tray (`runtime/analysis/423/by_trait.py LIVE`; live130, live147, live149, live153): with `MaximumChillBonusSlow` as the only slowing one 49 launch times, 74 blades scored, median 9, 90th percentile 11, largest 16 units. Without a boon of hers: 11, 17 and 23 (403). 36 of the 49 are from live153. With `DemeterRetaliateTrait` beside it only 5 were scored, so any other slowing trait still hides them.
## Change
`agent/env/shot_view.py`: with exactly this slowing trait on the tray only the weapons of `CHECKED_WITH_COLDER_CHILL` (the saw blade) keep their rows; all others are dropped as before. The six gates are as they were.
## Live check
`runtime/analysis/403/chill.py LIVE`, visits with this trait: base 8 hits in 38 launches (live153). After 40 launches pass at 4 or fewer, revert at 8 or more.
