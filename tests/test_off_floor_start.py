"""live106: walks from a pose beside an island's edge, off the mapped floor.

Thanatos keeps the exits locked until he is spoken to. After his contest the
hero stood 68 units outside the walkable cells of B_Combat06, no search found
a route, and twelve approaches failed where they stood.
"""
import os
from pathlib import Path

import pytest
from test_blocking_pickups import _nook_grid, _pickup_ring_world

from agent.macro import driver, planner

FAR_ZONE = [(20000.0, 20000.0, 20.0)]  # any visible hazard adds the narrow search


def _off_floor_world(monkeypatch, *, blocked=True):
    """A hero in a clearance band whose searches fail until he is back on the floor."""
    grid = _nook_grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test")
    plan, starts = grid.plan, []

    def planned(start, *args, **kwargs):
        starts.append(start)
        off_floor = planner.cell_at(*start) in grid.cells
        return None if blocked or off_floor else plan(start, *args, **kwargs)

    monkeypatch.setattr(grid, "plan", planned)
    return macro, movement, grid, starts


def test_a_walk_with_no_route_steps_back_onto_the_floor(monkeypatch):
    macro, movement, grid, starts = _off_floor_world(monkeypatch, blocked=False)
    start = tuple(movement["pos"])
    assert planner.cell_at(*start) in grid.cells
    assert macro._walk_geometry(100, 60, 20, driver.time.monotonic() + 8, recover_off_floor=True)
    assert planner.cell_at(*starts[1]) not in grid.cells
    trail = [(x, y) for _, x, y in movement["trail"]]
    assert not any(any(grid._intersecting_polygons(a, b)) for a, b in zip(trail, trail[1:]))


def test_a_walk_without_the_option_stays_where_it_is(monkeypatch):
    # Pickup rings rely on this: a search that had an entry is not retried.
    for options in ({}, {"recover_unsnapped_start": True}):
        macro, movement, _, starts = _off_floor_world(monkeypatch, blocked=False)
        start = tuple(movement["pos"])
        assert macro._walk_geometry(100, 60, 20, driver.time.monotonic() + 8, **options) is False
        assert tuple(movement["pos"]) == start and len(starts) == 1


def test_the_step_back_happens_once_and_only_off_the_floor(monkeypatch):
    macro, movement, _, starts = _off_floor_world(monkeypatch)
    assert macro._walk_geometry(100, 60, 20, driver.time.monotonic() + 8, recover_off_floor=True) is False
    assert len(starts) == 2
    on_floor = tuple(movement["pos"])
    assert macro._walk_geometry(150, 60, 20, driver.time.monotonic() + 8, recover_off_floor=True) is False
    assert tuple(movement["pos"]) == on_floor and len(starts) == 3


def test_the_step_back_ends_when_the_caller_has_what_it_wants(monkeypatch):
    macro, movement, grid, starts = _off_floor_world(monkeypatch, blocked=False)
    x = movement["pos"][0]
    assert macro._walk_geometry(100, 60, 20, driver.time.monotonic() + 8, recover_off_floor=True,
                                until=lambda obs: obs["hero"]["x"] > x + 5)
    assert movement["pos"][0] < x + 60 and len(starts) == 1


def test_a_route_that_exists_is_walked_without_a_step_back(monkeypatch):
    macro, _, grid, _ = _off_floor_world(monkeypatch)
    monkeypatch.setattr(grid, "plan", lambda *_, **__: [planner.Leg((-112.5, 62.5))])
    monkeypatch.setattr(macro, "_leave_pickup_clearance", lambda *_: pytest.fail("stepped back"))
    macro._walk_geometry(100, 60, 20, driver.time.monotonic() + 3, recover_off_floor=True)


@pytest.mark.parametrize(("x", "expected"), [(80, False), (400, True)])
def test_near_a_door_he_stays_and_leaves_it_to_the_older_approaches(monkeypatch, x, expected):
    macro, movement, _, _ = _off_floor_world(monkeypatch)
    asked = []
    monkeypatch.setattr(macro, "_leave_pickup_clearance", lambda *args: asked.append(args[4]) or False)
    now = driver.time.monotonic()
    assert not macro._walk_geometry(x, 60, 20, now + 60, door=True, recover_off_floor=True)
    assert bool(asked) is expected
    assert all(deadline <= now + driver.OFF_FLOOR_S + 1 for deadline in asked)


def test_talks_ask_for_the_step_back(monkeypatch):
    macro = driver.Macro.__new__(driver.Macro)
    npc = {"id": 1000001, "x": 500.0, "y": 0.0, "usePrompt": False}
    obs = {"hero": {"x": 0.0, "y": 0.0}, "npcs": [npc], "screens": [],
           "room": {"name": "B_Combat06", "depth": 19, "combat": False, "exitsUnlocked": False}}
    clock, asked = [0.0], []
    macro.obs = lambda: obs
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver, "_wait", lambda s: clock.__setitem__(0, clock[0] + s))

    def walk(x, y, radius, deadline, **options):
        asked.append(options.get("recover_off_floor"))
        clock[0] += 1.0
        return False

    macro._walk_geometry = walk
    assert not macro.talk_to(npc["id"], npc["x"], npc["y"])
    assert asked and all(asked)


def test_the_recorded_pose_leads_to_thanatos_after_the_step_back():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat06", runtime / "geometry")
    if grid is None:
        pytest.skip("the extracted B_Combat06 map is not available")
    # live106, in map coordinates (the room was mirrored).
    start, thanatos = (5098.0, 6982.3), (3349.8, 6239.8)
    options = dict(allow_dash=True, approach=True, tight=True, lava_crossing=True)
    assert planner.cell_at(*start) in grid.cells
    assert grid.plan(start, thanatos, driver.TALK_RADIUS, FAR_ZONE, **options) is None

    def clear(a, b):
        return a != b and not any(grid._intersecting_polygons(a, b))

    path = grid.clearance_path(start, planner.cell_at(*start), clear, 3)
    assert path and planner.cell_at(*path[-1]) not in grid.cells
    assert grid.plan(path[-1], thanatos, driver.TALK_RADIUS, FAR_ZONE, **options)
