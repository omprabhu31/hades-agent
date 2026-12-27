# 272: Elysium's spear statues in the room maps
Status: DONE
Owner: Claude (lead)

## Goal
The route search knows that Zagreus can not walk through a spear statue.

## Context
- In live117, C_Combat06 (depth 30), one Soul Catcher was left 860 units away. He paced for 11 s on a patch of 200 by 100 units beside a statue, at (11028, 13522), lost 87 HP to its butterflies and a Death Defiance. The route ran through the statue; walking on it he slid along its side, turned back, and so on. The replay (`runtime/analysis/271/why.py live117 C_Combat06 30 19.2 24.5`) gives the same steps, by the ordinary approach, no dodge.
- The statues (`PhalanxTrap`) are units with an outline of their own (about 250 by 127 units, turned with their angle), placed in the map files of six Elysium rooms, 74 in all. The map builder took outlines from obstacles only (`runtime/analysis/272/units.py` lists all placed units with an outline; pots, bodies of other traps and fused barrels have a zone or can move).
- Blocked steps where the map says the way is free, by the nearest placed thing (`272/slides.py`): the statues lead with 124 steps in live114 to live117.
- The outline as it stands in the map file fits: 4 of about 18,000 recorded places in five of these rooms lie inside one, by at most 11 units, and he is often at its edge. Moved 60 units up or down, or unturned, 247, 449 and 26 lie inside (`272/outline.py`).

## Change
- `scripts/room_geometry.py`: the placed units named in `SOLID_UNITS` go into `blocking_polygons`. They do not stop shots there, as before; what the game does is not known. `RoomGrid.shot_stopped` keeps them out of the estimates for Splitters, Snakestones, Brimstones and ballistas (`_projectile_wall_stop`, `_bolt_stop`); every other wall ends those estimates as before.
- The maps themselves are not in the repo: after the merge, with the game closed, copy the six rebuilt files. `python -m scripts.validate_walk_planner --all-rooms` (20 s) would also do, but it touches the Asphodel maps, whose table of lava ways (262) is then ignored until `python -m scripts.build_lava_ways` has run again. Built into `runtime/analysis/272/geometry`, exactly the six rooms with statues differ from the maps in use.

## Acceptance criteria
- `272/walk.py 20 old|new`: the whole policy walks to and kills one still enemy, starting beside a statue, in a world where the statues are solid.
- Tests, whole suite, pyflakes; two reviews.

## Report
| Room | killed within 40 s, old maps | new maps | mean seconds, old | new |
| --- | ---: | ---: | ---: | ---: |
| C_Combat06 | 17 of 20 | 20 of 20 | 10.0 | 3.8 |
| the other five | 100 of 100 | 100 of 100 | 3.6 | 3.6 |

The longest walks left (31 and 32 s, C_Combat07) are real detours round the room, the same with both maps.

## Reviews
Antigravity and Grok, both on `f012f2cf`: merge after fixes.
- Both, medium: the shot estimates asked every wall polygon, so a statue would have cut them short (33 of 224 estimates in Antigravity's replay of live114 to live117). Fixed with `shot_stopped` and a test.
- Antigravity, medium: rebuilding all maps would have switched 262's table off without a word. The six files are copied instead.
- Grok, low: the unit test had no flipped or scaled statue. Added.
- `ShotView`'s gate also asks for walls, and now drops a row at a statue. Left as it is: that only shows the policy less, and loosening a gate is the user's decision. Neither replay had a row that changed.
- Open: a hero just inside an outline (2 of 10,880 decisions, by at most 11 units) has no heading the map allows; in one recorded case (live115, C_Combat05) he would no longer step out of a spear's trigger. In another, 36 HP of spear hits would have been avoided. `_spear_exit` could squeeze out as `_leave_wedge` does.
- Open: whether statues stop shots; ballistas (`ArcherTrap`, 11 of them) as solid bodies; C_Combat07 has never been visited in a kept log.

- Found by the lead after the merge: the change to the shot estimates had also reached `_walk_clears_walls`, which so let him walk through a statue. Put right, with a test, before the maps came into use.

The fixes were tested, not reviewed again. Suite: 1,048, 2,073 and 1,991 passed, 10 skipped, 1 xfailed; pyflakes clean.
