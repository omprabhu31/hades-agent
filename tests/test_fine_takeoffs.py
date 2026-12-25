"""Handoff 206: a dash across a wide channel whose takeoff strip no cell centre meets."""
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.macro import planner

HERO, FAR = (-300.0, 12.5), (425.0, 12.5)


def rect(left, top, right, bottom, number):
    return {"id": number, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


def channel(left, right):
    """Two banks with a channel between them; a corridor of 170 units."""
    return planner.RoomGrid({
        "room": "B_Test", "gap_polygons": [], "anchors": {10: (425, 12.5)},
        "blocking_polygons": [rect(-1200, -500, 1200, -70, 2), rect(-1200, 100, 1200, 500, 3),
                             rect(-900, -500, -700, 500, 4), rect(900, -500, 1100, 500, 5)],
        "lava_polygons": [rect(left, -70, right, 100, 1)]})


def search(grid, start, target, zones=(), **options):
    running = grid.combat_search(start, target, 180, zones, 1536, split_crossing=True, **options)
    legs = next(running)
    while legs is planner.SEARCH_PENDING:
        legs = running.send(None)
    return legs


def takeoffs(legs):
    return [leg.takeoff for leg in legs if leg.takeoff is not None]


def certified(grid, leg):
    dx, dy = ((b - a) / planner.LAVA_DASH_DISTANCE for a, b in zip(leg.takeoff, leg.point))
    near, far = ((leg.takeoff[0] + dx * planner.LAVA_DASH_DISTANCE * share,
                  leg.takeoff[1] + dy * planner.LAVA_DASH_DISTANCE * share)
                 for share in (planner.LAVA_DASH_FRACTIONS[0], planner.LAVA_DASH_FRACTIONS[-1]))
    return grid.lava_dash_clear(leg.takeoff, near, far) and not any(grid.lava_intervals(leg.takeoff, leg.takeoff))


def test_he_takes_off_between_the_cells_when_no_centre_will_do():
    grid = channel(61, 248)  # takeoffs from 43 to 61; the centres are at 37.5 and 62.5
    assert search(grid, HERO, FAR, widen=False) is None
    legs = search(grid, HERO, FAR)
    (x, _), = takeoffs(legs)
    assert 43 <= x < 61
    assert all(certified(grid, leg) for leg in legs if leg.takeoff is not None)


def test_a_takeoff_at_a_centre_comes_first():
    grid = channel(55, 185)
    grid._fine_dash_links = lambda cell: pytest.fail("not needed")
    (x, _), = takeoffs(search(grid, HERO, FAR))
    assert planner.centre(planner.cell_at(x, 12.5))[0] == x


def test_a_channel_too_wide_stays_closed():
    assert search(channel(61, 270), HERO, FAR) is None


def test_a_danger_zone_on_the_landing_closes_it():
    grid = channel(61, 248)
    assert search(grid, HERO, FAR, ((300.0, 12.5, 90.0),)) is None


def test_a_takeoff_a_tap_can_reach_is_preferred():
    """The strip runs from 43 to 61. Taps keep 10 units from the lava, so not past 51."""
    grid = channel(61, 248)
    (x, _), = takeoffs(search(grid, HERO, FAR))
    assert 43 <= x <= 61 - navigation.LAVA_WALK_CLEARANCE


def test_the_links_of_a_cell_are_found_once(monkeypatch):
    grid = channel(61, 248)
    bank = planner.cell_at(12.5, 12.5)
    links = grid._fine_dash_links(bank)
    assert links
    monkeypatch.setattr(grid, "lava_dash_clear", lambda *args: pytest.fail("cached"))
    assert grid._fine_dash_links(bank) is links


def test_the_south_west_island_of_b_combat05():
    """live108: 230 s under the fire of one Wave-Maker there, dead."""
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat05", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat05 geometry")
    legs = search(grid, (3968.0, 7013.0), (3333.0, 7693.0))
    assert len(takeoffs(legs)) == 2 and all(certified(grid, leg) for leg in legs if leg.takeoff is not None)
    assert math.dist(legs[-1].point, (3333.0, 7693.0)) <= 180


def test_a_danger_zone_at_the_far_end_of_the_landing_closes_it():
    grid = channel(61, 248)
    assert search(grid, HERO, FAR, ((490.0, -70.0, 25.0, 490.0, 100.0),)) is None  # only a long dash meets it


def test_they_come_last_when_both_kinds_are_there():
    """The channel narrows further down, where a centre will do."""
    grid = planner.RoomGrid({
        "room": "B_Test", "gap_polygons": [], "anchors": {10: (425, 12.5)},
        "blocking_polygons": [rect(-1200, -700, 1200, -500, 2), rect(-1200, 500, 1200, 700, 3),
                              rect(-900, -700, -700, 700, 4), rect(900, -700, 1100, 700, 5)],
        "lava_polygons": [rect(61, -500, 248, 200, 1), rect(61, 200, 185, 500, 6)]})
    legs, = grid._plan(HERO, FAR, 180, (), crossing="fine", allow_dash=False, approach=True, door=False,
                       tight=True, expansion_budget=10 ** 6)
    (x, y), = takeoffs(legs)
    assert y > 200 and planner.centre(planner.cell_at(x, y)) == (x, y)


def test_a_room_box_no_wider_does_not_hide_them(monkeypatch):
    grid = channel(61, 248)
    monkeypatch.setattr(grid, "_room_box_wider", lambda *args: False)
    assert takeoffs(search(grid, HERO, FAR))


@pytest.mark.parametrize("takeoff, soon", [((52.5, 12.5), True), ((37.5, 12.5), False)])
def test_the_narrow_tap_check_comes_early_only_for_such_a_takeoff(takeoff, soon):
    approach = navigation.CombatApproach()
    approach._legs = [planner.Leg((12.5, 12.5)), planner.Leg((352.5, 12.5), takeoff)]
    enemy = {"id": 1, "name": "A"}
    approach._bank_attempts[1, "A"] = 1
    approach._last_short = True
    for travel in (18, 19):
        approach._record_travel(travel)
    assert not approach.lining_up_short(enemy)  # two taps prove nothing
    approach._record_travel(17)
    approach._last_short = False
    approach._record_travel(50)  # a walk in between
    assert approach.lining_up_short(enemy) == soon
    approach._last_short = True
    approach._record_travel(28)  # as with a speed boon
    assert not approach.lining_up_short(enemy)
