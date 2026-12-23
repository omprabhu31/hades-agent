# 182: Walk round the corner below Eurydice's wall
Status: DONE, merged (Antigravity and a fresh Claude session: may go live; their small findings taken)
Owner: Claude (lead)

## Cause

live100 stopped itself in its second B_Story01 visit: 12 approaches, exit still locked. The
hop over Eurydice's low wall (130, 137) starts at (8969, 9584). From the route's end below
it the straight walk hits a wall corner and stops at about (8921, 9686), and 137's walk with
sidesteps finds the way round only by luck, often with no time left to dash. The approaches
printed for her: live089 18, live092 10, live096 14, live098 9 (two visits in some), so
this was close to the limit of 12 a room before.

In live089, live092, live096, live098 and live100, 10 walks reached the takeoff from below.
All 10 went up to about (8916, 9666), up-right to about (8959, 9639), then up.

## Change

`STORY_LEDGE_CORNERS` in `agent/macro/driver.py`: on the way in the hero walks to those two
points first, without sidesteps, at most 1 s each. The old straight walk, the walk with sidesteps and the 40-unit check before the
dash follow unchanged. The way out is unchanged.

## Live check

In B_Story01 expect two or three "approaching character" lines (the first 12 s end on
the way to her). If there are still more than
four in a visit, look at the walk again.
