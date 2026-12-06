"""Offline replay of the blocking Chthonic Key from live069."""
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.macro import driver, planner
from test_macro_walk_detours import FAKE_WALL, _plate_world


@pytest.fixture
def key_stall():
    # live069 frame 222699: the Bloodstones have returned, leaving the key.
    return {
        "room": {"name": "A_Combat09", "depth": 2, "biome": "Tartarus", "combat": False, "exitsUnlocked": False},
        "hero": {"x": 5413.3, "y": 5148.6},
        "pickups": [{"id": 2000210, "kind": "consumable", "blocking": True, "x": 5410.8, "y": 5189.4}],
        "doors": [
            {"id": 2000086, "x": 5388.7, "y": 5126.7, "lit": False},
            {"id": 480738, "x": 7004.4, "y": 4780.6, "lit": False},
        ],
        "screens": [],
    }


def test_live069_key_retries_from_a_different_side(monkeypatch, key_stall):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("A_Combat09", runtime / "geometry")
    if grid is None:
        pytest.skip("requires A_Combat09 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    start = driver.Macro._obs_xy(key_stall)
    key, = key_stall["pickups"]
    target = key["x"], key["y"]
    # The old approach succeeds at the refused pose without taking a step.
    assert grid.alignment(key_stall["doors"]) == (True, None)
    assert grid.arrived(start, target, 60)
    assert grid.plan(start, target, 60, approach=True) == []

    macro, movement = _plate_world(
        monkeypatch, speed=1, rate=540, captures_every=0.058, transport=0.034,
        plate=(0, 0), start=start, traps=False, direction=navigation.combat_direction,
        updates=120, sampled=True,
    )
    snapshot = macro._snapshot
    accepted = False
    presses = []

    def observed():
        current, frame, speed, captured = snapshot()
        return {**key_stall, **current, "pickups": [] if accepted else [key]}, frame, speed, captured

    def interact():
        nonlocal accepted
        pose = tuple(movement["pos"])
        presses.append(pose)
        # Model acceptance near the manually successful pose (frame 227922).
        # The recording only establishes a refusal and one accepted pose.
        accepted = math.dist(pose, (5310.3, 5193.3)) <= 35 and grid.arrived(pose, target, 140)

    macro._snapshot = observed
    macro.obs = lambda: observed()[0]
    macro.interact = interact
    assert macro.collect_pickups() == 0
    assert presses == [start] and macro.obs()["pickups"] == [key]
    for _ in range(driver.MAX_BLOCKING_PICKUP_TRIES - 1):
        if macro.collect_pickups():
            break
    else:
        pytest.fail("no alternate approach collected the key")
    assert len(presses) > 1 and macro.obs()["pickups"] == []
    assert all(math.dist(pose, target) <= 140 for pose in presses)


@pytest.mark.parametrize("change", ["moved", "stale", "missing", "loading", "different room", "gone"])
def test_pickup_confirmation_requires_disappearance_on_a_new_room_frame(monkeypatch, key_stall, change):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    item, = key_stall["pickups"]
    after = {**key_stall, "pickups": []}
    frame = 101
    if change == "moved":
        after["pickups"] = [dict(item, x=item["x"] + 5)]
    elif change == "stale":
        frame = 100
    elif change == "missing":
        del after["pickups"]
    elif change == "loading":
        after["screen"] = "LoadScreen"
    elif change == "different room":
        after["room"] = {"name": "A_Combat10", "depth": 3}

    snapshots = iter([(key_stall, 100, 1, 0), (after, frame, 1, 1)])
    macro._snapshot = lambda: next(snapshots)
    presses = []
    macro.interact = lambda: presses.append("E")
    assert macro._press_pickup(item, ("A_Combat09", 2)) == (after, change == "gone")
    assert presses == ["E"]
