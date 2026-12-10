"""Replay pickup-ring recovery at both speeds across 16 bridge timings.

Run from the checkout with PYTHONPATH=. python tests/test_pickup_clearance_sweep.py.
Set PYTHONPATH to a baseline checkout to run the same fixtures on that revision.
"""
from itertools import product

import pytest

from agent.env import navigation
from agent.macro import driver, planner
from test_blocking_pickups import _NARROW_NOOK, _NORTH_WALL, _SOUTH_WALL, _rectangle
from test_macro_walk_detours import FAKE_WALL, _plate_world


START = (-190, 60)
GOAL = (100, 60)
TINY_PIT = (-170, 59, -166, 61)
CASES = {
    "tiny-nook-20": (START, GOAL, _NARROW_NOOK, TINY_PIT),
    "P2-a": (START, GOAL, _NARROW_NOOK, (-135, 10, -100, 120)),
    "P2-b": ((-195, 60), GOAL, [(-320, -50, -165, 57), (-320, 63, -165, 170)],
             (-135, 35, -100, 100)),
    "diagonal": ((-170, 55), (-70, 10), [_NORTH_WALL, (-320, 70, -50, 170)], (-135, 33, -105, 44)),
    "capped": (START, (-100, 60), _NARROW_NOOK, (-74, 20, -44, 100)),
    "tiny-pit-40": (START, GOAL, [_NORTH_WALL, _SOUTH_WALL], TINY_PIT),
    "corner": (START, GOAL, [(-320, -50, -165, 40), _SOUTH_WALL], (-160, 61, -130, 120)),
    "bend-east": (START, GOAL, _NARROW_NOOK, (-100, 20, -80, 100)),
    "bend-south": (START, GOAL, _NARROW_NOOK, (-150, 66, -110, 120)),
    "dead-end-branch": (START, GOAL, [*_NARROW_NOOK, (-145, -50, -90, 50)], (-145, 50, -110, 75)),
}
TIMINGS = tuple(product((0.008, 0.034), (0, 0.005), (0, 0.004), (540, 756)))


def replay(name, speed, transport, release_lag, clock0, rate):
    start, goal, walls, gap = CASES[name]
    room = "A_Test"
    with pytest.MonkeyPatch.context() as patch:
        grid = planner.RoomGrid({
            "room": room, "anchors": {"2": (300, 300)},
            "blocking_polygons": [_rectangle(wall) for wall in walls], "gap_polygons": [_rectangle(gap)],
        })
        patch.setattr(planner, "load", lambda _: grid)
        patch.setattr(driver.time, "time", lambda: FAKE_WALL)
        macro, movement = _plate_world(
            patch, speed=speed, rate=rate * speed, captures_every=1 / 60,
            transport=transport, plate=(0, 0), start=start, traps=False,
            direction=navigation.combat_direction, updates=120, sampled=True,
            release_lag=release_lag, clock0=clock0,
        )
        radius = driver.BLOCKING_PICKUP_RING_RADIUS
        pickup = {"id": 1, "kind": "consumable", "blocking": True, "x": goal[0] + radius, "y": goal[1]}
        key = room, pickup["id"]
        macro._pickup_rings = {key: [(-radius, 0)]}
        snapshot = macro._snapshot
        recover = macro._leave_pickup_clearance
        recoveries = []

        def observed():
            obs, frame, observed_speed, captured = snapshot()
            visit = {"name": room, "depth": 2, "biome": "Tartarus"}
            doors = [{"id": 2, "x": 300, "y": 300, "lit": False}]
            return {**obs, "room": visit, "doors": doors, "pickups": [pickup]}, frame, observed_speed, captured

        def record_recovery(*args):
            before = len(movement["trail"]) - 1
            result = recover(*args)
            recoveries.append(movement["trail"][before:])
            return result

        macro._snapshot = observed
        macro.obs = lambda: observed()[0]
        macro._leave_pickup_clearance = record_recovery
        arrived = macro._walk_to_blocking_pickup(pickup, key, 2, start)
        assert recoveries, (name, speed, "recovery was never called")
        collisions = sum(
            bool(list(grid._intersecting_polygons(a[1:], b[1:])))
            for trail in recoveries for a, b in zip(trail, trail[1:])
        )
        return arrived, collisions


# Round 4 counts from the same controller and timing fixture.
ROUND_4 = {
    "tiny-nook-20": (5, 0),
    "P2-a": (11, 1),
    "P2-b": (12, 0),
    "diagonal": (16, 16),
    "capped": (16, 14),
    "tiny-pit-40": (16, 16),
    "corner": (16, 16),
    "bend-east": (16, 16),
    "bend-south": (16, 16),
    "dead-end-branch": (16, 2),
}


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("speed", (1, 3))
def test_pickup_clearance_timings(name, speed):
    arrivals = 0
    for timing in TIMINGS:
        arrived, intersections = replay(name, speed, *timing)
        assert intersections == 0, f"{timing}: {intersections} swept intersections during recovery"
        arrivals += arrived
    minimum = ROUND_4[name][(1, 3).index(speed)]
    assert arrivals >= minimum, f"{arrivals}/16 arrivals, expected at least {minimum}"


def test_failed_clearance_target_stays_excluded_across_cells(monkeypatch):
    walk_to = driver.Macro.walk_to
    failed = set()

    def record_walk(macro, x, y, **options):
        if options.get("step_ok") is None:
            return walk_to(macro, x, y, **options)
        point = x, y
        assert point not in failed, f"retried failed clearance target {point}"
        arrived = walk_to(macro, x, y, **options)
        if not arrived:
            failed.add(point)
        return arrived

    monkeypatch.setattr(driver.Macro, "walk_to", record_walk)
    replay("dead-end-branch", 3, 0.008, 0, 0, 756)
    assert failed


@pytest.mark.parametrize("speed", (1, 3))
def test_failed_exit_stays_reachable_through_a_bend(monkeypatch, speed):
    # Antigravity round 6 review: the direct leg to the only free-floor exit
    # is cut short part-way, and the exit must remain a target from another cell.
    walls = [(-320, -200, -175, 200), (-320, -200, 100, -51), (-49, -200, 100, 200),
             (-320, 80, 100, 200), (-175, -51, -149, 25)]
    grid = planner.RoomGrid({
        "room": "A_Test", "anchors": {"2": (300, 300)},
        "blocking_polygons": [_rectangle(wall) for wall in walls],
        "gap_polygons": [_rectangle((-115, 27, -49, 45))],
    })
    start = (-170, 62.5)
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    macro, movement = _plate_world(
        monkeypatch, speed=speed, rate=540 * speed, captures_every=1 / 60, transport=0.008,
        plate=(0, 0), start=start, traps=False, direction=navigation.combat_direction,
        updates=120, sampled=True, release_lag=0, clock0=0,
    )
    snapshot = macro._snapshot

    def observed():
        obs, frame, observed_speed, captured = snapshot()
        visit = {"name": "A_Test", "depth": 2, "biome": "Tartarus"}
        return {**obs, "room": visit, "pickups": [], "doors": []}, frame, observed_speed, captured

    macro._snapshot = observed
    macro.obs = lambda: observed()[0]
    deadline = movement["clock"] + 3.0
    assert macro._leave_pickup_clearance(grid, None, start, [], deadline, lambda _: True)
    trail = [point[1:] for point in movement["trail"]]
    assert not any(list(grid._intersecting_polygons(a, b)) for a, b in zip(trail, trail[1:]))


def test_untried_exit_comes_before_retrying_a_failed_one(monkeypatch):
    # Codex review of cd5e842: retreating to retry a failed exit from a new
    # cell displaced the bend to an untried exit (6/16 arrivals at 3x).
    monkeypatch.setitem(CASES, "retry", (
        (-195, 58), GOAL, [(-317, -52, -163, 44), (-319, 65, -164, 165)], (-159, 58, -129, 122)))
    outcomes = [replay("retry", 3, *timing) for timing in TIMINGS]
    assert sum(collisions for _, collisions in outcomes) == 0
    assert sum(arrived for arrived, _ in outcomes) == 16


def test_clearance_path_prefers_a_bend_towards_free_floor():
    grid = planner.RoomGrid({"room": "A_Test", "blocking_polygons": [], "gap_polygons": []})
    origin = (0, 0)
    exit_cell = (3, 0)
    span = planner.START_SNAP_CELLS
    grid.cells = {(x, y) for x in range(-span, span + 1) for y in range(-span, span + 1)} - {exit_cell}
    start, retreat, advance, end = map(planner.centre, [origin, (-1, 0), (2, 0), exit_cell])
    edges = {(start, retreat), (start, advance), (retreat, end), (advance, end)}
    assert grid.clearance_path(start, origin, lambda a, b: (a, b) in edges, 2) == (advance, end)


def test_no_clearance_path_when_window_contains_no_free_cell():
    grid = planner.RoomGrid({
        "room": "A_Test", "blocking_polygons": [],
        "gap_polygons": [_rectangle((1, -300, 300, 300)), _rectangle((-300, -300, -1, 300))],
    })
    start = 0, 0  # On floor, but only two units of clearance between the gaps.
    assert not grid.clearance_path(start, planner.cell_at(*start), lambda *_: True, 24)


def test_short_tap_rejects_a_safe_heading_that_would_overshoot():
    start, goal = (-190, 60), (-187.5, 62.5)
    assert driver._short_guarded_move(start, goal, "down_right", 3, lambda _: True) is None


if __name__ == "__main__":
    for name in CASES:
        for speed in (1, 3):
            outcomes = [replay(name, speed, *timing) for timing in TIMINGS]
            print(name, speed, sum(arrived for arrived, _ in outcomes),
                  sum(collisions for _, collisions in outcomes), flush=True)
