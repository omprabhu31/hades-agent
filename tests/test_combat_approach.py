"""Exercise the teacher's approach through a sequence of movement decisions."""
import math

from agent.env.actions import IDLE, SECTOR_ANGLE
from agent.env.navigation import COMBAT_GUARD_STEP
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy


def rectangle(left, top, right, bottom):
    return {"vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


def test_clearance_snap_uses_nearest_reachable_cell():
    grid = planner.RoomGrid({"blocking_polygons": [rectangle(50, -100, 100, 100)], "gap_polygons": []})
    # The inflated raster intersects this cell, although the point is outside
    # the wall. The nearest reachable centre is on the same side of the wall.
    start = (39, 13)
    assert planner.cell_at(*start) in grid.cells
    legs = grid.plan(start, (550, 13), 50, allow_dash=False)
    assert legs[0].point == (-12.5, 12.5)
    assert grid.walk_clear(start, legs[0].point, escape=True)
    assert grid.plan((60, 13), (550, 13), 50, allow_dash=False) is None


def test_teacher_walks_around_wall_and_hazards_to_moving_enemy(monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [rectangle(350, -260, 550, 160)],
        "gap_polygons": [rectangle(660, -420, 820, 100)],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid if room == "TestRoom" else None)
    # Mirrored relative to the geometry, with a door anchor to establish the flip.
    obs = {
        "room": {"name": "TestRoom", "depth": 2, "combat": True},
        "hero": {"x": 800, "y": 0, "angle": 180},
        "doors": [{"id": 1, "x": 1000, "y": 0}],
        "enemies": [{"id": 2, "name": "PunchingBagUnit", "x": -200, "y": 0}],
        "traps": [{"name": "SpikeTrap", "x": 690, "y": -235},
                  {"name": "LavaTile", "x": 780, "y": 275}],
        "breakables": [{"name": "BlastCubeFused", "x": -40, "y": -720, "fusing": True}],
    }
    hero, enemy = obs["hero"], obs["enemies"][0]
    policy = UnstickPolicy(HeuristicPolicy())
    movements = set()
    for step in range(65):
        if step == 5:
            enemy["y"] += 150
            obs["doors"] = []  # retain the alignment through missing anchors
        start = (hero["x"], hero["y"])
        target = (enemy["x"], enemy["y"])
        mapped = planner.transform(start, 1000)
        if math.dist(start, target) <= 240 and grid.has_sight(
                mapped, planner.transform(target, 1000), ignored=()):
            break
        movement, button, _ = policy.act(obs)
        assert movement and button == IDLE and policy.reflex_movement
        movements.add(movement)
        angle = (movement - 1) * SECTOR_ANGLE
        direction = math.cos(angle), -math.sin(angle)
        guarded = tuple(value + COMBAT_GUARD_STEP * delta for value, delta in zip(start, direction))
        zones = planner.transform_zones(planner.live_zones(obs), 1000)
        assert grid.step_clear(mapped, planner.transform(guarded, 1000), zones)
        hero.update(x=start[0] + 50 * direction[0], y=start[1] + 50 * direction[1], angle=math.degrees(angle))
    else:
        raise AssertionError("The approach did not reach melee range")
    assert step > 5 and len(movements) >= 3


def test_far_enemy_keeps_legacy_movement_when_map_has_no_route(monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [rectangle(300, -1500, 400, 1500)],
        "gap_polygons": [],
    })
    obs = {
        "room": {"name": "TestRoom", "combat": True},
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "hero": {"x": 0, "y": 0, "angle": 0},
        "enemies": [{"id": 2, "name": "PunchingBagUnit", "x": 1000, "y": 0}],
    }

    def moves(view):
        monkeypatch.setattr(planner, "load", lambda room: view)
        policy = HeuristicPolicy()
        result = []
        for x in (0, 50, 100, 150, 200):
            obs["hero"].update(x=x, angle=0)
            result.append(tuple(policy.act(obs)))
            assert not policy.reflex_movement
        return result

    assert moves(grid) == moves(None) == [(1, IDLE, 0)] * 5
