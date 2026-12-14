"""Combat routes that leave the padded search box (handoff 106).

Live075d episodes 26 and 27 (A_Combat11, depth 10) each hit the 1,800-step
limit with the hero on the pit-edge ledge tip at about (5667, 8342), pushing
north into the wall below the LightSpawners. The only walk to them rounds the
pit about 40 planner cells east, outside the combat search's 32-cell padded
box, so every combat search failed and the heuristic fell back to walking
straight at the target. Handoff 073 widened the macro planner to the mapped
room for the same ledge; this widens the combat search too.
"""
from copy import deepcopy
import json
import math
import os
from pathlib import Path

import pytest

from agent.env.navigation import COMBAT_PLAN_EXPANSIONS, Navigator, combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

ATTACK_REACH = 240.0
LIVE_STRIDE = 54  # world units per decision, measured in live075d frames 350040-350046


def rectangle(left, top, right, bottom):
    return {"vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


# An enclosed synthetic room: the hero at the origin, the enemy 600 units
# north behind a wall that only opens 1,250 units east, beyond the padded box
# (32 cells of 25 units round the two endpoints).
ROOM = [
    rectangle(-440, -1040, 1440, -1000), rectangle(-440, 400, 1440, 440),
    rectangle(-440, -1000, -400, 400), rectangle(1400, -1000, 1440, 400),
    rectangle(-400, -320, 1200, -280),
]
ENEMY = (0.0, -600.0)


def synthetic(monkeypatch):
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": ROOM, "gap_polygons": []})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "TestRoom", "combat": True},
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "hero": {"x": 0.0, "y": 0.0, "angle": 90, "castAmmo": 0},
        "enemies": [{"id": 1, "name": "PunchingBagUnit", "x": ENEMY[0], "y": ENEMY[1]}],
    }
    return grid, obs


def run_search(search):
    legs = next(search)
    slices = 0
    while legs is planner.SEARCH_PENDING:
        legs = search.send(None)
        slices += 1
    return legs, slices


def test_combat_search_widens_to_the_room_when_the_box_has_no_route(monkeypatch):
    grid, _ = synthetic(monkeypatch)
    start, reach = (0.0, 0.0), 190.0
    box = grid._search_box(planner.cell_at(*start), planner.cell_at(*ENEMY))
    # The padded search alone exhausts its box.
    assert next(grid._plan(start, ENEMY, reach, (), allow_dash=False, approach=True, door=False,
                           tight=True, expansion_budget=math.inf)) is None
    legs, slices = run_search(grid.combat_search(start, ENEMY, reach, (), COMBAT_PLAN_EXPANSIONS))
    assert legs, "no combat route round the wall"
    assert slices >= 1  # sliced: the wider search starts on a later decision
    assert max(planner.cell_at(*leg.point)[0] for leg in legs) > box[1]
    end = legs[-1].point
    assert math.dist(end, ENEMY) <= reach and grid.attack_clear(end, ENEMY)
    previous = start
    for leg in legs:
        assert grid.terrain_step_clear(previous, leg.point)
        previous = leg.point


def test_room_search_stays_unroutable_for_a_sealed_target(monkeypatch):
    grid, _ = synthetic(monkeypatch)
    sealed = [*ROOM, rectangle(1200, -320, 1400, -280)]
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": sealed, "gap_polygons": []})
    legs, _ = run_search(grid.combat_search((0.0, 0.0), ENEMY, 190.0, (), COMBAT_PLAN_EXPANSIONS))
    assert legs is None


def walk(policy, nav, obs, grid, goal, stride, limit, mirror=None):
    """Advance the hero along issued walks; a pulse into mapped terrain leaves him put."""
    hero = obs["hero"]
    for decision in range(limit):
        position = hero["x"], hero["y"]
        if (math.dist(position, goal) <= ATTACK_REACH
                and grid.attack_clear(planner.transform(position, mirror), planner.transform(goal, mirror))):
            return decision
        obs["elapsed_frames"] = 2
        action = policy.act(obs)
        issued = nav.adjust(action, obs, paused=policy.reflex_movement, approach_pulse=policy.approach_pulse)
        if issued[0]:
            dx, dy = combat_direction(int(issued[0]) - 1)
            end = position[0] + dx * stride, position[1] + dy * stride
            hero["angle"] = math.degrees(math.atan2(-dy, dx))
            if grid.terrain_step_clear(planner.transform(position, mirror), planner.transform(end, mirror)):
                hero["x"], hero["y"] = end
    return None


def test_heuristic_walks_round_a_wall_beyond_the_box(monkeypatch):
    grid, obs = synthetic(monkeypatch)
    decisions = walk(UnstickPolicy(HeuristicPolicy()), Navigator({}, {}), obs, grid, ENEMY, LIVE_STRIDE, 150)
    assert decisions is not None, (obs["hero"]["x"], obs["hero"]["y"])


@pytest.fixture(scope="module")
def ac11():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "acombat11" / "ac11_live075d.jsonl"
    grid = planner.load("A_Combat11", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires the live075d A_Combat11 observations and geometry")
    with trace.open() as log:
        rows = [json.loads(line) for line in log]
    return grid, rows


def test_recorded_ledge_frames_reach_the_spawner(ac11, monkeypatch):
    grid, rows = ac11
    monkeypatch.setattr(planner, "load", lambda room: grid)
    assert len(rows) == 12
    for row in rows:
        obs = deepcopy(row["d"]["obs"])
        _, mirror = grid.alignment(obs["doors"], breakables=obs.get("breakables") or ())
        hero = obs["hero"]
        target = min((e for e in obs["enemies"] if e["name"] == "LightSpawner"),
                     key=lambda e: math.dist((hero["x"], hero["y"]), (e["x"], e["y"])))
        goal = target["x"], target["y"]
        # The recorded pose had no attack line to the spawner.
        assert not (math.dist((hero["x"], hero["y"]), goal) <= ATTACK_REACH)
        # Swarmers stay frozen where they were; their spawner is the target.
        decisions = walk(UnstickPolicy(HeuristicPolicy()), Navigator({}, {}), obs, grid, goal, LIVE_STRIDE, 120,
                         mirror)
        assert decisions is not None, (row["f"], hero["x"], hero["y"])


def test_recorded_ledge_search_leaves_the_padded_box(ac11):
    grid, rows = ac11
    obs = deepcopy(next(row["d"]["obs"] for row in rows if row["f"] == 350052))
    _, mirror = grid.alignment(obs["doors"], breakables=obs.get("breakables") or ())
    start = planner.transform((obs["hero"]["x"], obs["hero"]["y"]), mirror)
    routes, _ = planner.combat_zones(obs)
    zones = tuple(sorted(planner.transform_zones(routes, mirror)))
    for spawner in (e for e in obs["enemies"] if e["name"] == "LightSpawner"):
        goal = planner.transform((spawner["x"], spawner["y"]), mirror)
        box = grid._search_box(planner.cell_at(*start), planner.cell_at(*goal))
        legs, _ = run_search(grid.combat_search(start, goal, 190.0, zones, COMBAT_PLAN_EXPANSIONS))
        assert legs, spawner["id"]
        # The padded box alone has no route; the room-wide one leaves it.
        assert next(grid._plan(start, goal, 190.0, zones, allow_dash=False, approach=True, door=False,
                               tight=True, narrow=bool(zones), expansion_budget=math.inf)) is None
        cells = [planner.cell_at(*leg.point) for leg in legs]
        assert any(not (box[0] <= x <= box[1] and box[2] <= y <= box[3]) for x, y in cells), (spawner["id"], box, cells)
