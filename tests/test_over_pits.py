"""Over a pit by dash to the mini-boss Soul Catcher, where the way round is long (handoff 322)."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy

WIDE, HIGH = 3000.0, 1200.0


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def room_of(pit=140.0, wall=False):
    """One floor with a pit from the left wall nearly to the right one: round it at x = 2,700 to 3,000."""
    walls = [box(-300, -300, WIDE + 300, 0), box(-300, HIGH, WIDE + 300, HIGH + 300),
             box(-300, -300, 0, HIGH + 300), box(WIDE, -300, WIDE + 300, HIGH + 300)]
    if wall:  # something stands in the pit
        walls.append(box(0, 550, 2700, 570))
    return planner.RoomGrid({
        "room": "C_MiniBoss02", "exits": {}, "anchors": {}, "landmarks": {},
        "blocking_polygons": [{"id": k, "kind": "wall", "vertices": wall} for k, wall in enumerate(walls)],
        "gap_polygons": [{"id": 9, "kind": "pit", "vertices": box(0, 500, 2700, 500 + pit)}]})


ROOM = room_of()
HERE, THERE = (600.0, 900.0), (700.0, 250.0)


def play(name, grid=ROOM, *, mirror=None, lands=True, decisions=40):
    """The policy against one enemy that stands beyond the pit: his places, and the decisions at which he dashed."""
    policy = HeuristicPolicy(infer_stalls=False)
    policy._combat_approach.terrain_view = lambda obs: (("C_MiniBoss02", 30), grid, (True, mirror))
    (x, y), places, dashes = HERE, [HERE], []
    for tick in range(decisions):
        view, there = planner.transform((x, y), mirror), planner.transform(THERE, mirror)
        move, button, _ = map(int, policy.act({
            "room": {"name": "C_MiniBoss02", "depth": 30, "combat": True}, "hud": {}, "elapsed_frames": 2,
            "hero": {"x": view[0], "y": view[1], "angle": 0, "hp": 200, "castAmmo": 0, "traits": []},
            "enemies": [{"id": 1, "name": name, "x": there[0], "y": there[1], "angle": 0, "hpFrac": 1, "los": True}],
            "view": {"x": view[0], "y": view[1], "halfWidth": 1246, "halfHeight": 701}}))
        dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
        far = 268 if button == DASH else 54
        end = x + (-dx if mirror is not None else dx) * far, y + dy * far
        if button == DASH:
            dashes.append(tick)
        if button == DASH and lands and planner.cell_at(*end) not in grid.cells or grid.terrain_step_clear((x, y), end):
            x, y = end
        places.append((x, y))
    return places, dashes


@pytest.mark.parametrize("mirror", [None, 3400.0])
def test_he_dashes_over_the_pit_to_the_mini_boss(mirror):
    places, dashes = play("FlurrySpawnerElite", mirror=mirror)
    assert len(dashes) == 1
    assert next(tick for tick, place in enumerate(places) if math.dist(place, THERE) <= 240) <= 12


def test_an_ordinary_catcher_is_approached_as_before():
    assert not play("FlurrySpawner")[1]


def test_a_dash_that_comes_to_nothing_is_not_repeated_at_once():
    _, dashes = play("FlurrySpawnerElite", lands=False, decisions=60)
    assert len(dashes) == 1


def test_the_way_over_is_taken_only_where_it_saves_enough():
    ways = planner.PitWays(ROOM)
    foot, over = (ways.seconds(ways.field(THERE, 220.0, hops), HERE) for hops in (False, True))
    assert foot > 6 and over < 1.5
    assert ways.step(HERE, THERE, 220.0, least=0.8) is not None
    assert ways.step(HERE, THERE, 220.0, least=foot) is None
    assert ways.step((600.0, 300.0), THERE, 220.0, least=0.8) is None  # on its side already
    assert ways.step((2800.0, 700.0), (2800.0, 200.0), 220.0, least=0.8) is None  # the way round is short


@pytest.mark.parametrize("grid", [room_of(pit=300.0), room_of(wall=True)])
def test_no_dash_into_a_wide_pit_or_a_wall(grid):
    ways = planner.PitWays(grid)
    assert all(ways.landing((x, y), sector) is None
               for x in (400.0, 650.0) for y in (850.0, 900.0) for sector in range(8))
    assert ways.step(HERE, THERE, 220.0, least=0.8) is None


def test_he_waits_for_the_dash_and_keeps_off_hazards():
    ways, edge = planner.PitWays(ROOM), (700.0, 700.0)
    sector, dash = ways.step(edge, THERE, 220.0, least=0.8)
    assert dash
    assert ways.step(edge, THERE, 220.0, wait=0.1, least=0.8) == (None, False)
    land = ways.landing(edge, sector)
    assert ways.step(edge, THERE, 220.0, [(*land, 60.0)], least=0.8) != (sector, True)


def test_a_goal_off_the_floor_does_not_spoil_the_later_ones():
    ways = planner.PitWays(ROOM)
    assert ways.step(HERE, (-900.0, -900.0), 220.0, least=0.8) is None
    assert ways.step(HERE, THERE, 220.0, least=0.8) is not None
