"""Exercise the teacher's approach through a sequence of movement decisions."""
import math

from agent.env.actions import CAST, IDLE, SECTOR_ANGLE
from agent.env.navigation import COMBAT_GUARD_STEP, SUPPRESS_DECISIONS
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


def combat_room(monkeypatch, walls, enemies):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)}, "blocking_polygons": walls, "gap_polygons": [],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "TestRoom", "combat": True},
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "hero": {"x": 0, "y": 0, "angle": 0},
        "enemies": [dict(id=i, name=name, x=x, y=y, **flags)
                    for i, (name, x, y, flags) in enumerate(enemies)],
    }
    return grid, obs


def test_approach_uses_priority_enemy_for_routing_and_aim(monkeypatch):
    for name, flags in (("HeavyRanged", {}), ("Harpy", {"boss": True})):
        _, obs = combat_room(monkeypatch, [rectangle(150, -100, 280, 100)], [
            ("PunchingBagUnit", 700, 0, {}), (name, 0, 950, flags),
        ])
        policy = UnstickPolicy(HeuristicPolicy())
        for y in (0, 50, 100):
            obs["hero"].update(y=y, angle=270)
            assert tuple(policy.act(obs)) == (7, IDLE, 6)
            assert not policy.reflex_movement
        _, obs = combat_room(monkeypatch, [
            rectangle(150, -100, 280, 100), rectangle(-100, 180, 100, 280),
        ], [("PunchingBagUnit", 700, 0, {}), (name, 0, 950, flags)])
        policy = HeuristicPolicy()
        _, button, aim = policy.act(obs)
        assert button == IDLE and aim == 6 and policy.reflex_movement


def test_approach_routes_to_blocked_enemy_below_600(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(100, -140, 180, 140)], [
        ("PunchingBagUnit", 557, 0, {}),
    ])
    obs["hero"]["castAmmo"] = 3
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == IDLE and policy.reflex_movement


def test_approach_releases_committed_route_for_clear_cast(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(80, -140, 200, 140)], [
        ("PunchingBagUnit", 700, 0, {}),
    ])
    obs["hero"]["castAmmo"] = 3
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == IDLE and policy.reflex_movement
    # The next decision is in the cast window with a clear line over the wall.
    obs["hero"].update(x=240, y=200, angle=22)
    assert policy.act(obs)[1] == CAST and not policy.reflex_movement


def test_route_lookahead_keeps_inflated_clearance(monkeypatch):
    grid, obs = combat_room(monkeypatch, [
        rectangle(175, 8, 215, 100), rectangle(400, -100, 500, 100),
    ], [("PunchingBagUnit", 750, 0, {})])
    first, second = (50, -50), (250, 0)
    assert grid.step_clear((0, 0), second, ())
    assert not grid.walk_clear((0, 0), second)
    monkeypatch.setattr(grid, "plan", lambda *a, **kw: [planner.Leg(first), planner.Leg(second)])
    policy = HeuristicPolicy()
    assert tuple(policy.act(obs)) == (2, IDLE, 0)
    assert policy.reflex_movement


def test_moving_enemy_keeps_valid_route_and_preserves_stall_retry(monkeypatch):
    grid, obs = combat_room(monkeypatch, [rectangle(300, -150, 400, 150)], [
        ("PunchingBagUnit", 750, 24, {}),
    ])
    # Leave ample reach at the endpoint for the enemy's small movement.
    calls = []
    legs = [planner.Leg((175, -225)), planner.Leg((525, -150)), planner.Leg((725, -50))]

    def plan(*args, **kwargs):
        calls.append(args)
        return legs

    monkeypatch.setattr(grid, "plan", plan)
    policy = HeuristicPolicy()
    for y in (24, 26, 24):
        obs["enemies"][0]["y"] = y
        policy.act(obs)
    assert len(calls) == 1
    assert not policy.reflex_movement  # Two stationary decisions trigger suppression.
    for i in range(SUPPRESS_DECISIONS):
        obs["enemies"][0]["y"] = 26 if i % 2 == 0 else 24
        policy.act(obs)
        assert not policy.reflex_movement
    assert len(calls) == 1
    policy.act(obs)
    assert len(calls) == 2


def test_snap_cannot_cross_narrow_seam():
    grid = planner.RoomGrid({
        "blocking_polygons": [rectangle(0, -150, 40, 0), rectangle(0, 26, 40, 150)],
        "gap_polygons": [],
    })
    start, across = (-10, 13), (87.5, 13)
    assert planner.cell_at(*start) in grid.cells
    assert planner.cell_at(*across) not in grid.cells
    assert grid.step_clear(start, across, ())
    assert not grid.walk_clear(start, across, escape=True)


def test_approach_walks_out_of_zone_buffer_without_entering_another(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(300, -120, 400, 120)], [
        ("PunchingBagUnit", 750, 0, {}),
    ])
    # East heads through the pot we overlap. The second pot limits northward movement.
    obs["breakables"] = [{"name": "BreakablePot", "x": 55, "y": 0},
                         {"name": "BreakablePot", "x": 0, "y": -85}]
    policy = HeuristicPolicy()
    start = (0, 0)
    for _ in range(2):
        movement, button, _ = policy.act(obs)
        assert movement and button == IDLE and policy.reflex_movement
        angle = (movement - 1) * SECTOR_ANGLE
        end = (start[0] + 10 * math.cos(angle), start[1] - 10 * math.sin(angle))
        assert math.dist(end, (55, 0)) > math.dist(start, (55, 0))
        assert planner.zone_gap((0, -85, 55), start, end) > 70
        obs["hero"].update(x=end[0], y=end[1], angle=math.degrees(angle))
        start = end


def test_approach_keeps_closing_on_brimstone_in_cast_range(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(100, -140, 180, 140)], [
        ("HeavyRanged", 557, 0, {}),
    ])
    obs["hero"]["castAmmo"] = 3
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == IDLE and policy.reflex_movement
    obs["hero"].update(x=80, y=192, angle=22)
    movement, button, _ = policy.act(obs)
    assert movement and button == IDLE and policy.reflex_movement
