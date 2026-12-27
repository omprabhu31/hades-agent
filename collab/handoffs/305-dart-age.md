# 305: no row for a Hydra dart from 2 s on
Status: DONE (reviewed twice, not yet live)
Owner: Claude (lead)
## Finding
`runtime/analysis/305/dart.py LIVE` compares the calculated place of each `HydraDart` with the place where the log says it ended (live118, live120, live121, live123; 84 darts):
- flown for up to 2.05 s (60 darts): median 14 units, 7 more than 100 off; 8 of them hit him;
- flown for longer (24): median 148, 15 more than 100 off, the worst 1,355; none hit him.
196's check (111 darts: median 8, 90th percentile 59) did not look at the age.
At exactly 2.0 s: 31 darts flew longer, median 81, 15 over 100 off, no hit; the seven that ended by 2.05 s were right, four of the five that ended from 1.8 to 2.0 s were not. The limit is the Dracons', not fitted.
## Change
`agent/env/shot_view.py`: `trusted=2.0` for `HydraDart`, as the Dracons' darts have since 200. This only takes rows away.
## Live check
Hits a launch by `HydraDart` (`runtime/analysis/249/after.sh`, "checks"): no worse than live118 to live123.
## Reviews
Antigravity: merge; asked for the test at two seconds of flight and corrected a median (151 to 148), both done.
Grok: merge; repeated the figures with the limit off. Noted: a dart whose row ends at 2 s is not followed any further until its end at 2.9 s (none of the 24 hit him); `dart.py` run with the limit in place no longer lists the late darts.
