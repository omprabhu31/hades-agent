"""Replay the session 056 exit stall without a running game."""
import json
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.macro import planner
from agent.macro.rules import _SECTORS
from test_macro_walk_detours import FAKE_WALL, _plate_world


@pytest.fixture(scope="module")
def bc06():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "bc06-056-obs.jsonl"
    grid = planner.load("B_Combat06", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires the session 056 observations and B_Combat06 geometry")
    with trace.open() as log:
        last = None
        for line in log:
            last = line
    assert last is not None
    obs = json.loads(last[last.index("{"):])["d"]["obs"]
    return grid, obs


def test_bc06_boats_require_crossing_from_east_island(bc06):
    grid, obs = bc06
    start = obs["hero"]["x"], obs["hero"]["y"]
    zones = planner.live_zones(obs)
    for door in obs["doors"]:
        assert door["lit"]
        x, y, radius = grid.boat_interactions[door["id"]]
        assert grid.plan(start, (x, y), radius, zones, allow_dash=False, approach=True,
                         door=True, tight=True) is None


@pytest.mark.parametrize("speed", [1.0, 3.0])
def test_take_door_from_bc06_east_island(monkeypatch, bc06, speed):
    grid, obs = bc06
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    hero = obs["hero"]
    start = hero["x"], hero["y"]
    assert start == (4379, 6318.7)
    macro, state = _plate_world(monkeypatch, speed=speed, rate=500 * speed, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=start, traps=False,
                                direction=navigation.combat_direction, updates=120, sampled=True)
    snapshot = macro._snapshot

    def delayed():
        current, frame, speed, captured = snapshot()
        return {**obs, "hero": {**hero, **current["hero"]}}, frame, speed, captured

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    dashes = []
    presses = []

    def interact():
        assert state["speed"] == speed
        presses.append(tuple(state["pos"]))

    macro.interact = interact

    def tap(button, **kwargs):
        assert button == "dash"
        heading = _SECTORS.index(state["held"]) + 1
        start = tuple(state["pos"])
        view = navigation.LavaView(obs, grid)
        assert view.dash_clear(start, heading, planner.LAVA_DASH_DISTANCE)
        state["pos"][:] = view.end(start, heading, planner.LAVA_DASH_DISTANCE)
        state["trail"].append((state["clock"], *state["pos"]))
        dashes.append(tuple(state["pos"]))

    macro.c.tap = tap
    speed_changes = []

    def set_speed(speed, *, timeout):
        assert timeout > 0
        speed_changes.append(speed)
        state["speed"] = speed
        state["rate"] = 500 * speed
        return speed

    macro.bridge.set_speed = set_speed
    door = macro.take_door(budget=30)
    assert door in obs["doors"] and door["lit"]
    assert speed_changes == ([1.0, 3.0] if speed == 3 else [])
    assert len(dashes) == 1
    pose, = presses
    x, y, radius = grid.boat_interactions[door["id"]]
    assert math.dist(pose, (x, y)) <= radius
    assert all(not any(grid.lava_intervals((x, y), (x, y))) for _, x, y in state["trail"])


def test_crossing_restores_training_speed_on_failed_walk(monkeypatch):
    macro, state = _plate_world(monkeypatch, speed=3, rate=1500, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), traps=False)

    def set_speed(speed, *, timeout):
        assert 0 < timeout <= 1.0
        state["speed"] = speed

    def failed_walk(x, y, radius, deadline, **kwargs):
        assert state["speed"] == 1.0
        assert deadline == 9.0
        return False

    macro.bridge.set_speed = set_speed
    monkeypatch.setattr(macro, "_walk_geometry", failed_walk)
    assert not macro._walk_boat((75, 0), 10, 10.0, None, crossing=True)
    assert state["speed"] == 3.0
