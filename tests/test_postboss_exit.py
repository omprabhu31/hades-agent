"""Check boss exits and post-boss stairs with recorded and mapped geometry."""
import json
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.macro import driver, planner
from test_macro_walk_detours import FAKE_WALL, _plate_world


@pytest.fixture(scope="module")
def visit():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "postboss058-obs.jsonl"
    grid = planner.load("A_PostBoss01", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires session 058 observations and A_PostBoss01 geometry")
    with trace.open() as log:
        rows = [(row["t"], row["d"]["obs"]) for row in map(json.loads, log)]
    lit, start = next((t, obs) for t, obs in rows if obs["doors"] and obs["doors"][0]["lit"])
    _, approach = next((t, obs) for t, obs in rows if t >= lit + 4.5)
    return grid, start, approach


def test_stairs_have_no_close_mapped_approach(visit):
    grid, start, approach = visit
    door, = start["doors"]
    target = door["x"], door["y"]
    assert planner.cell_at(*target) in grid.solid
    here = driver.Macro._obs_xy(start)
    assert grid.plan(here, target, 320, approach=True, door=True) is None
    assert grid.plan(here, target, driver.REGION_EXIT_APPROACH, approach=True, door=True)
    assert 320 < math.dist(driver.Macro._obs_xy(approach), target) < 330


@pytest.mark.parametrize("pickup", [None, "AmmoPack", "HealthDrop"])
def test_take_door_walks_from_first_lit_frame_and_presses_promptly(monkeypatch, visit, pickup):
    grid, obs, _ = visit
    door, = obs["doors"]
    target = door["x"], door["y"]
    fountain, = obs["interactables"]
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=driver.Macro._obs_xy(obs),
                                traps=False, direction=navigation.combat_direction, updates=120, sampled=True)
    snapshot = macro._snapshot

    def delayed():
        current, frame, speed, captured = snapshot()
        hx, hy = macro._obs_xy(current)
        prompt = math.dist((hx, hy), (fountain["x"], fountain["y"])) <= 180
        # Model a full fountain, including while the walking route passes it.
        pickups = [{"name": pickup, "x": hx + 20, "y": hy}] if pickup else []
        return {**obs, "hero": current["hero"], "pickups": pickups,
                "interactables": [{**fountain, "ready": True, "usePrompt": prompt}]}, frame, speed, captured

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    presses = []
    macro.interact = lambda: presses.append((state["clock"], tuple(state["pos"])))
    macro.walk_planned = lambda *a, **k: pytest.fail("used the slow fallback")

    assert macro.take_door(budget=20) == door
    (elapsed, pose), = presses
    assert elapsed < 6
    assert grid.arrived(pose, target, driver.REGION_EXIT_APPROACH, door=True)
    assert math.dist(pose, (fountain["x"], fountain["y"])) > 1500


@pytest.mark.parametrize("competitor", ["fountain", "pickup prompt", "well", "pool"])
def test_nearby_use_target_blocks_both_region_exit_presses(monkeypatch, visit, competitor):
    grid, _, obs = visit
    obs = dict(obs)
    macro = driver.Macro(None, None, None)
    if competitor == "fountain":
        # A drawn prompt takes priority even if its object anchor is farther away.
        fountain, = obs["interactables"]
        obs["interactables"] = [{**fountain, "ready": True, "usePrompt": True}]
    elif competitor == "pickup prompt":
        hx, hy = macro._obs_xy(obs)
        obs["pickups"] = [{"x": hx + 50, "y": hy, "usePrompt": True}]
    else:
        # These services have no bridge prompt. Place the hero at the same
        # relative distance from a service base as from the real stairs.
        index = 0 if competitor == "well" else 1
        bases = [row for row in grid.geometry["blocking_polygons"] if row["kind"] == "ChallengeSwitchBase"]
        x, y = bases[index]["vertices"][0]
        obs["hero"] = {"x": x, "y": y}
        obs["doors"] = [{**obs["doors"][0], "x": x + 325, "y": y}]
        monkeypatch.setattr(macro, "_geometry_view", lambda _: (grid, None))
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(driver, "DOOR_DASHES", 0)
    macro.obs = lambda: obs
    macro._walk_geometry = lambda *a, **k: False
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    macro.interact = lambda: pytest.fail(f"pressed beside {competitor}")
    assert macro.take_door(budget=20) is None


@pytest.mark.parametrize("name,biome,mirror", [
    ("A_Boss01", "Tartarus", None),
    ("C_Boss01", "Elysium", None),
    ("B_Boss01", "Asphodel", None),
    ("C_Intro", "Elysium", None),
    ("B_PostBoss01", "Asphodel", 12000),
    ("C_PostBoss01", "Elysium", None),
])
def test_mapped_boss_exit_approaches(monkeypatch, name, biome, mirror):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load(name, runtime / "geometry")
    if grid is None:
        pytest.skip(f"requires {name} geometry")
    postboss = "PostBoss" in name
    door_id, anchor = next(iter(grid.geometry["exits"].items()))
    target = planner.transform(anchor, mirror)
    start = planner.transform(grid.geometry["entrances"][0], mirror)
    door = dict(id=int(door_id), x=target[0], y=target[1], lit=True,
                reward="Story" if postboss else "BiomeExit")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=start, traps=False,
                                direction=navigation.combat_direction, updates=120, sampled=True)
    snapshot = macro._snapshot

    def delayed():
        current, frame, speed, captured = snapshot()
        return {**current, "room": {"name": name, "biome": biome}, "doors": [door]}, frame, speed, captured

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    assert macro._geometry_view(macro.obs()) == (grid, mirror)
    macro.walk_planned = lambda *a, **k: pytest.fail("used the slow fallback")
    presses = []
    macro.interact = lambda: presses.append(tuple(state["pos"]))

    assert macro.take_door(budget=20) == door
    pose, = presses
    distance = math.dist(pose, target)
    if postboss:
        assert 260 <= distance <= driver.REGION_EXIT_APPROACH
        assert grid.arrived(planner.transform(pose, mirror), anchor, driver.REGION_EXIT_APPROACH, door=True)
        assert state["clock"] < 10
        if name == "B_PostBoss01":
            assert macro.take_door(budget=20) == door  # a refused first far press
            assert len(presses) == 2
            # Pressed again from the mapped stairs, not after a blind walk through the wall.
            assert 260 <= math.dist(presses[1], target) <= driver.REGION_EXIT_APPROACH
    elif name == "B_Boss01":
        x, y, radius = grid.boat_interactions[door["id"]]
        assert grid.arrived(pose, (x, y), radius, door=True)
        assert not list(grid.lava_intervals(pose, pose))
    else:
        assert distance <= driver.DOOR_WALK_RADIUS


@pytest.mark.parametrize("room,distance,name,prompt,blocking", [
    ("A_Boss01", 120, "AmmoPack", False, False),
    ("A_Boss01", 120, "Boon", True, True),
    ("A_PostBoss01", 120, "AmmoPack", False, False),
    ("A_PostBoss01", 120, "Boon", True, True),
    ("A_Boss01", 394, "AmmoPack", True, True),
    ("A_Boss01", 394, "HealthDrop", False, False),
])
def test_pickup_does_not_suppress_door_press(monkeypatch, room, distance, name, prompt, blocking):
    door = dict(id=1, x=0, y=0, lit=True, reward="BiomeExit")
    pickup = dict(name=name, x=distance + 20, y=0, usePrompt=prompt, blocking=blocking)
    macro = driver.Macro(None, None, None)
    macro.obs = lambda: {"room": {"name": room}, "doors": [door], "pickups": [pickup],
                         "hero": {"x": distance, "y": 0}}
    monkeypatch.setattr(planner, "load", lambda _: None)
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    presses = []
    macro.interact = lambda: presses.append(True)

    assert macro.take_door(budget=20) == door
    assert presses == [True]
    assert list(macro._door_presses.values()) == [1]
