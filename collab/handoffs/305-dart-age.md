# 305: no row for a Hydra dart from 2 s on
Status: IN PROGRESS (in review)
Owner: Claude (lead)
## Finding
`runtime/analysis/305/dart.py LIVE` compares the calculated place of each `HydraDart` with the place where the log says it ended (live118, live120, live121, live123; 84 darts):
- flown for up to 2.05 s (60 darts): median 14 units, 7 more than 100 off; 8 of them hit him;
- flown for longer (24): median 151, 15 more than 100 off, the worst 1,355; none hit him.
196's check (111 darts: median 8, 90th percentile 59) did not look at the age.
## Change
`agent/env/shot_view.py`: `trusted=2.0` for `HydraDart`, as the Dracons' darts have since 200. This only takes rows away.
## Live check
Hits a launch by `HydraDart` (`runtime/analysis/249/after.sh`, "checks"): no worse than live118 to live123.
## Reviews
