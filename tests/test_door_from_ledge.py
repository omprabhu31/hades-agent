"""Replay the live070b A_Combat11 exit stall without a running game (handoff 073).

After the room was cleared the hero stood on the tip of a pit-edge ledge at
(3823.1, 8340.9). Both lit doors lie beyond the pit to the north-west, and the
only floor route loops about 975 units east first, outside the planner's
padded search box, so `take_door` found no route three times and the batch
stopped on the stall guard.
"""
import json
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.macro import planner
from test_macro_walk_detours import FAKE_WALL, _plate_world

STUCK = (3823.1, 8340.9)


@pytest.fixture(scope="module")
def ac11():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "073" / "ac11_live070b.jsonl"
    grid = planner.load("A_Combat11", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires the live070b A_Combat11 observations and geometry")
    last = None
    with trace.open() as log:
        for line in log:
            message = json.loads(line)
            if message["k"] == "obs" and not message["d"]["obs"]["room"].get("combat"):
                last = message["d"]["obs"]
    assert last is not None
    return grid, last


def test_stuck_pose_is_the_logged_one(ac11):
    _, obs = ac11
    assert (obs["hero"]["x"], obs["hero"]["y"]) == STUCK
    assert obs["room"]["exitsUnlocked"] and not obs["room"]["combat"]
    assert sorted(d["reward"] for d in obs["doors"] if d["lit"]) == ["RoomRewardMaxHealthDrop", "Shop"]


def test_route_leaves_the_padded_box(ac11):
    grid, obs = ac11
    zones = planner.live_zones(obs)
    for door in obs["doors"]:
        target = door["x"], door["y"]
        box = grid._search_box(planner.cell_at(*STUCK), planner.cell_at(*target))
        # The bounded search alone finds nothing: the way round is outside it.
        assert next(grid._plan(STUCK, target, 120, zones, allow_dash=True, approach=True,
                               door=True, tight=False)) is None
        legs = grid.plan(STUCK, target, 120, zones, allow_dash=True, approach=True, door=True,
                         lava_crossing=True)
        assert legs is not None, door["reward"]
        assert grid.arrived(legs[-1].point, target, 120, door=True)
        assert max(planner.cell_at(*leg.point)[0] for leg in legs) > box[1]
        # Every leg is a walk on mapped floor, never over the pit.
        previous = STUCK
        for i, leg in enumerate(legs):
            assert leg.takeoff is None
            assert grid.walk_clear(previous, leg.point, zones, escape=i == 0)
            previous = leg.point


def test_room_search_is_bounded_where_the_floor_is_enclosed(ac11):
    grid, _ = ac11
    x0, x1, y0, y1 = grid.room_extent
    # The room box covers the mapped room and is finite.
    assert x0 < planner.cell_at(*STUCK)[0] < x1 and y0 < planner.cell_at(*STUCK)[1] < y1
    # A target off the map stays unreachable.
    assert grid.plan(STUCK, (-50000.0, -50000.0), 50, (), approach=True) is None


def _blocked_world(monkeypatch, grid, obs):
    """The plate world with the mapped walls and pits: a game update that
    would carry the hero across a blocking or gap polygon leaves him put."""
    holder = {}
    updates = 120

    def direction(sector):
        dx, dy = navigation.combat_direction(sector)
        state = holder["state"]
        step = state["rate"] / updates
        here = tuple(state["pos"])
        there = here[0] + dx * step, here[1] + dy * step
        if any(grid._intersecting_polygons(here, there, kind="physical")):
            holder["bumps"] = holder.get("bumps", 0) + 1
            return 0.0, 0.0
        return dx, dy

    macro, state = _plate_world(monkeypatch, speed=1.0, rate=540.0, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=STUCK, traps=False,
                                direction=direction, updates=updates, sampled=True)
    holder["state"] = state
    hero = obs["hero"]
    snapshot = macro._snapshot

    def delayed():
        current, frame, speed, captured = snapshot()
        return {**obs, "hero": {**hero, **current["hero"]}}, frame, speed, captured

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    macro.new_visit()
    return macro, state


def test_take_door_from_the_ledge(monkeypatch, ac11):
    grid, obs = ac11
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    macro, state = _blocked_world(monkeypatch, grid, obs)
    presses = []
    macro.interact = lambda: presses.append(tuple(state["pos"]))
    macro.c.tap = lambda button, **kwargs: None  # no dash: the way out is on foot
    door = macro.take_door(budget=80)
    assert door is not None and door["lit"]
    pose, = presses
    assert math.dist(pose, (door["x"], door["y"])) <= 120
    # He walked round the pit, never across it.
    assert all(not any(grid._intersecting_polygons(a[1:], b[1:], kind="physical"))
               for a, b in zip(state["trail"], state["trail"][1:]))


def test_failed_door_walk_is_retried_another_way(monkeypatch):
    """A door walk that failed is not repeated the same way: the next call
    re-plans from the new pose, tries the other lit door first and walks back
    towards the room's start before planning to it again."""
    import types
    import agent.macro.driver as driver
    from agent.macro.driver import Macro

    obs = {"room": {"name": "A_Combat11", "depth": 12, "biome": "Tartarus", "combat": False,
                    "exitsUnlocked": True},
           "hero": {"x": 0.0, "y": 0.0}, "screens": [], "screen": "InGameUI",
           "doors": [{"id": 1, "x": 1000.0, "y": 0.0, "lit": True, "reward": "RoomRewardMaxHealthDrop"},
                     {"id": 2, "x": -1000.0, "y": 0.0, "lit": True, "reward": "Shop"}]}
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro = Macro.__new__(Macro)
    macro.new_visit()
    macro.obs = lambda: obs
    pose = [(0.0, 0.0)]
    macro.hero_xy = lambda: pose[0]
    macro.interact = lambda: pytest.fail("pressed without reaching a door")
    macro.dash_towards = lambda *a, **k: None
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    macro._lava_room = lambda: False
    grid = types.SimpleNamespace(geometry={"starts": [[0.0, 500.0]], "entrances": []})
    macro._geometry_view = lambda current: (grid, None)
    calls = []

    def walk_geometry(x, y, radius, deadline, *, door=False, retry=False, **kwargs):
        assert kwargs["recover_off_floor"]  # handoff 198, for each of the three walks
        calls.append((x, y, door, retry, (12, x, y) in {key[1:] for key in macro._geometry_failures}))
        clock[0] += 1.0
        if not door:
            pose[0] = (x, y - 150.0)  # the walk back gets near the start
        return False

    macro._walk_geometry = walk_geometry
    assert macro.take_door(budget=60) is None
    assert [c[:2] for c in calls] == [(1000.0, 0.0)]  # the preferred door first, as before
    macro._geometry_failures = {(("A_Combat11", 12), 1000.0, 0.0)}  # what that failure cached
    calls.clear()
    assert macro.take_door(budget=60) is None
    # The other door, then a detour via the room's start, planned afresh.
    assert calls[0][:3] == (-1000.0, 0.0, True)
    assert calls[1][:3] == (0.0, 500.0, False) and calls[1][3]
    assert calls[2][:4] == (-1000.0, 0.0, True, True)
    assert not macro._geometry_failures
    assert macro._door_walk_failures[("A_Combat11", 12)] == {(1, 1000.0, 0.0): 1, (2, -1000.0, 0.0): 1}


def _retry_macro(monkeypatch, room, walk):
    import types
    import agent.macro.driver as driver
    from agent.macro.driver import Macro

    obs = {"room": {"name": room, "depth": 12, "biome": "Tartarus", "combat": False, "exitsUnlocked": True},
           "hero": {"x": 0.0, "y": 0.0}, "screens": [], "screen": "InGameUI",
           "doors": [{"id": 1, "x": 1000.0, "y": 0.0, "lit": True, "reward": "RoomRewardMaxHealthDrop"}]}
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro = Macro.__new__(Macro)
    macro.new_visit()
    macro.obs = lambda: obs
    pose = [(0.0, 0.0)]
    macro.hero_xy = lambda: pose[0]
    macro.interact = lambda: None
    macro.dash_towards = lambda *a, **k: None
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    macro._lava_room = lambda: False
    grid = types.SimpleNamespace(geometry={"starts": [[0.0, 3000.0], [0.0, -3000.0]], "entrances": []},
                                 travel_service_near=lambda *a: False, arrived=lambda *a, **k: False,
                                 boat_interactions=())
    macro._geometry_view = lambda current: (grid, None)
    calls = []

    def walk_geometry(x, y, radius, deadline, *, door=False, **kwargs):
        calls.append((x, y, door))
        clock[0] += 1.0
        walk(pose, x, y, door)
        return False

    macro._walk_geometry = walk_geometry
    macro._door_walk_failures = {(room, 12): {(1, 1000.0, 0.0): 1}}
    return macro, calls


def test_no_walk_back_after_headway_towards_the_door(monkeypatch):
    """A door walk cut short while closing in is not followed by a walk back
    to the room start (Antigravity review of 073)."""
    def walk(pose, x, y, door):
        if door:
            pose[0] = (pose[0][0] + 400.0, 0.0)
    macro, calls = _retry_macro(monkeypatch, "A_Combat11", walk)
    macro.take_door(budget=60)
    assert (0.0, 3000.0, False) not in calls and (0.0, -3000.0, False) not in calls


def test_no_walk_back_from_the_post_boss_stairs(monkeypatch):
    """The stairs' anchor is in solid tiles, so a retried walk to them always
    fails: never walk back to the room start from there."""
    macro, calls = _retry_macro(monkeypatch, "A_PostBoss01", lambda *a: None)
    # An earlier press on the stairs was refused, so this is not the early exit.
    macro._door_presses[(("A_PostBoss01", 12), 1, 1000.0, 0.0)] = 1
    macro.take_door(budget=60)
    assert all(door for _, _, door in calls)


def test_a_walk_back_that_went_nowhere_skips_its_door_leg(monkeypatch):
    """Each start the hero could not walk towards is skipped: the door leg
    from an unchanged pose would repeat the failed plan."""
    macro, calls = _retry_macro(monkeypatch, "A_Combat11", lambda *a: None)
    macro.take_door(budget=60)
    starts = [c for c in calls if not c[2]]
    assert starts == [(0.0, 3000.0, False), (0.0, -3000.0, False)]
    after_first_start = calls[calls.index(starts[0]) + 1]
    assert after_first_start == starts[1]
