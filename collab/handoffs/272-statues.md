# 272: Elysium's spear statues in the room maps
Status: IN REVIEW
Owner: Claude (lead)

## Goal
The route search knows that Zagreus can not walk through a spear statue.

## Context
- In live117, C_Combat06 (depth 30), one Soul Catcher was left 860 units away. He paced for 11 s on a patch of 200 by 100 units beside a statue, at (11028, 13522), lost 87 HP to its butterflies and a Death Defiance. The route ran through the statue; walking on it he slid along its side, turned back, and so on. The replay (`runtime/analysis/271/why.py live117 C_Combat06 30 19.2 24.5`) gives the same steps, by the ordinary approach, no dodge.
- The statues (`PhalanxTrap`) are units with an outline of their own (about 250 by 127 units, turned with their angle), placed in the map files of six Elysium rooms, 74 in all. The map builder took outlines from obstacles only (`runtime/analysis/272/units.py` lists all placed units with an outline; pots, bodies of other traps and fused barrels have a zone or can move).
- Blocked steps where the map says the way is free, by the nearest placed thing (`272/slides.py`): the statues lead with 124 steps in live114 to live117.
- The outline as it stands in the map file fits: 4 of about 18,000 recorded places in five of these rooms lie inside one, by at most 11 units, and he is often at its edge. Moved 60 units up or down, or unturned, 247, 449 and 26 lie inside (`272/outline.py`).

## Change
- `scripts/room_geometry.py`: the placed units named in `SOLID_UNITS` go into `blocking_polygons`. They do not stop shots there, as before; what the game does is not known.
- The maps themselves are not in the repo: after the merge, with the game closed, `python -m scripts.validate_walk_planner --all-rooms` (20 s). Built into `runtime/analysis/272/geometry`, exactly the six rooms with statues differ from the maps in use.

## Acceptance criteria
- `272/walk.py 20 old|new`: the whole policy walks to and kills one still enemy, starting beside a statue, in a world where the statues are solid.
- Tests, whole suite, pyflakes; two reviews.

## Report
| Room | killed within 40 s, old maps | new maps | mean seconds, old | new |
| --- | ---: | ---: | ---: | ---: |
| C_Combat06 | 17 of 20 | 20 of 20 | 10.0 | 3.8 |
| the other five | 100 of 100 | 100 of 100 | 3.6 | 3.6 |

The longest walks left (31 and 32 s, C_Combat07) are real detours round the room, the same with both maps.
