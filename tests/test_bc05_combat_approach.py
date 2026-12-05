"""Offline regression for the session 058 Asphodel combat stall."""
import json
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, CAST, DASH, IDLE, aim_sector
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy


@pytest.fixture
def bc05(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "bc05-058-obs.jsonl"
    grid = planner.load("B_Combat05", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires the session 058 observations and B_Combat05 geometry")
    with trace.open() as log:
        obs = next(row["d"]["obs"] for line in log if (row := json.loads(line))["f"] == 130661)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    return grid, obs


def test_bc05_can_clear_urns_and_walk_to_cast_range(bc05):
    grid, obs = bc05
    hero = obs["hero"]
    start = hero["x"], hero["y"]
    assert start == (5099.6, 7953.2)
    aligned, mirror = grid.alignment(obs["doors"], breakables=obs["breakables"])
    assert aligned and mirror is None
    view = navigation.LavaView(obs, grid)
    zones, _ = planner.combat_zones(obs)
    ends = [view.end(start, move, navigation.COMBAT_GUARD_STEP) for move in range(1, 9)]
    assert not any(
        view.terrain_clear(start, end) and not view.intervals(start, end)
        and grid.zones_clear(start, end, zones, escape=True, tight=True)
        for end in ends
    )

    policy = HeuristicPolicy()
    cleared = 0
    for _ in range(40):
        position = hero["x"], hero["y"]
        move, button, aim = map(int, policy.act(obs))
        assert button != DASH  # this attack position is reachable on foot
        if button == ATTACK:
            assert move == 0
            # Model only close pots aimed at by the swing. Leave all enemies
            # and their health bars at the recorded values.
            broken = [pot for pot in obs["breakables"]
                      if pot["name"].startswith("Breakable")
                      and math.dist(position, (pot["x"], pot["y"])) <= policy.config.attack_range / 2
                      and aim == aim_sector(math.atan2(position[1] - pot["y"], pot["x"] - position[0]))]
            assert broken
            cleared += len(broken)
            obs["breakables"] = [pot for pot in obs["breakables"] if pot not in broken]
        elif button == CAST:
            assert cleared and move == 0
            enemy = next(row for row in obs["enemies"] if row["id"] == 1000002)
            target = enemy["x"], enemy["y"]
            assert policy.config.cast_min < math.dist(position, target) <= policy.config.cast_max
            assert grid.attack_clear(position, target)
            assert aim == aim_sector(math.atan2(position[1] - target[1], target[0] - position[0]))
            assert view.intervals(position, target)
            break
        elif move:
            guarded_end = view.end(position, move, navigation.COMBAT_GUARD_STEP)
            zones, _ = planner.combat_zones(obs)
            assert view.terrain_clear(position, guarded_end)
            assert not view.intervals(position, guarded_end)
            assert grid.zones_clear(position, guarded_end, zones, escape=True, tight=True)
            hero["x"], hero["y"] = view.end(position, move, navigation.COMBAT_WALK_STEP)
            hero["angle"] = (move - 1) * 45
    else:
        pytest.fail("the projected walk never reached a cast position")


def test_bc05_does_not_clear_urns_through_a_fuse(bc05):
    _, obs = bc05
    hero = obs["hero"]
    obs["breakables"].append({"name": "BlastCubeFused", "id": 1, "fusing": True,
                              "x": hero["x"] + 40, "y": hero["y"] - 10})
    assert HeuristicPolicy().act(obs)[1] != ATTACK


def test_bc05_without_cast_ammo_starts_route_to_farther_enemy(bc05):
    grid, obs = bc05
    hero = obs["hero"]
    hero["castAmmo"] = 0
    start = hero["x"], hero["y"]
    # Begin after the close urns have been cleared. Hold the pose while the
    # policy searches for a melee approach to each visible enemy.
    obs["breakables"] = [pot for pot in obs["breakables"]
                         if math.dist(start, (pot["x"], pot["y"])) > 120]
    policy = HeuristicPolicy()
    for _ in range(navigation.MAX_ISLAND_SEARCH_HOLDS + len(obs["enemies"])):
        move, button, aim = map(int, policy.act(obs))
        assert button == IDLE
        if move:
            assert policy.approach_pulse
            north = next(enemy for enemy in obs["enemies"] if enemy["id"] == 1000001)
            assert policy._combat_approach.following(north)
            view = navigation.LavaView(obs, grid)
            end = view.end(start, move, navigation.COMBAT_GUARD_STEP)
            assert view.terrain_clear(start, end)
            assert not view.intervals(start, end)
            assert end[1] < start[1]
            assert aim == aim_sector(math.atan2(start[1] - north["y"], north["x"] - start[0]))
            break
    else:
        pytest.fail("the search never found the northern melee approach")
