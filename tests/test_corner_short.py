"""live129, C_Story01: twelve approaches to Patroclus in two seconds, none of
which moved him.

He stood 13 units from the first bend of the route. That counts as there
(WAYPOINT_RADIUS), and from beside the bend a wall covered the next leg, so
every plan ended before its first step.
"""
import math
import os
from pathlib import Path

import pytest
from test_blocking_pickups import _pickup_ring_world

from agent.macro import driver, planner

START, PATROCLUS = (8149.5, 19885.1), (8208.9, 18855.1)


def _corner_world(monkeypatch, *, transport=0.008, gaps=()):
    """A wall whose corner covers the way on from beside the bend at (12, 0)."""
    grid = planner.RoomGrid({
        "room": "A_Test", "anchors": {"2": (300, 300)}, "gap_polygons": list(gaps),
        "blocking_polygons": [{"vertices": [(-90, -200), (-26, -200), (-26, -40), (-90, -40)]}]})
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test", start=(0, 0), transport=transport)
    monkeypatch.setattr(grid, "plan", lambda start, *_, **__: (
        [planner.Leg((12.5, -5)), planner.Leg((12.5, -300))] if start[1] > -40 else [planner.Leg((12.5, -300))]))
    clear = grid.walk_clear
    # The wall's corner, for him only: from less than 10 units along x it is in the way.
    monkeypatch.setattr(grid, "walk_clear", lambda a, b, *args, **kw: (
        clear(a, b, *args, **kw) and not (b[1] < -200 and a[0] < 8)))
    return macro, movement


def test_he_steps_onto_a_bend_when_the_next_leg_is_blocked_from_beside_it(monkeypatch):
    macro, movement = _corner_world(monkeypatch)
    assert macro._walk_geometry(12.5, -300, 20, driver.time.monotonic() + 8)
    assert math.dist(movement["pos"], (12.5, -300)) <= 40


def test_he_stops_at_the_bend_when_the_next_leg_stays_blocked(monkeypatch):
    macro, movement = _corner_world(monkeypatch)
    grid = planner.load("A_Test")
    monkeypatch.setattr(grid, "walk_clear", lambda a, b, *_, **__: b[1] > -200)
    before = driver.time.monotonic()
    assert not macro._walk_geometry(12.5, -300, 20, before + 8)
    assert math.dist(movement["pos"], (12.5, -5)) <= 8  # he went onto it, 13 units
    assert driver.time.monotonic() - before < 4


def test_he_does_not_run_past_the_bend_into_a_pit(monkeypatch):
    # Codex's review: a key held under 60 ms of delay took him 55 units past it.
    macro, movement = _corner_world(monkeypatch, transport=0.06, gaps=[
        {"vertices": [(55, -60), (90, -60), (90, 60), (55, 60)]}])
    macro._walk_geometry(12.5, -300, 20, driver.time.monotonic() + 8)
    assert max(x for _, x, _ in movement["trail"]) < 50


def test_a_pit_between_him_and_the_bend_keeps_him_where_he_is(monkeypatch):
    macro, movement = _corner_world(monkeypatch, gaps=[{"vertices": [(4, -6), (8, -6), (8, -1), (4, -1)]}])
    assert not macro._walk_geometry(12.5, -300, 20, driver.time.monotonic() + 8)
    assert tuple(movement["pos"]) == (0, 0)


def test_the_recorded_place_leads_to_patroclus(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("C_Story01", runtime / "geometry")
    if grid is None:
        pytest.skip("the extracted C_Story01 map is not available")
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(planner.RoomGrid, "alignment", lambda *_, **__: (True, None))
    macro, movement, _ = _pickup_ring_world(monkeypatch, "C_Story01", start=START)
    assert macro._walk_geometry(*PATROCLUS, driver.TALK_RADIUS, driver.time.monotonic() + 12, recover_off_floor=True)
    assert math.dist(movement["pos"], PATROCLUS) <= driver.TALK_RADIUS + 20
