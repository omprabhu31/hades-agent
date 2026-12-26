"""Exercise the teacher's approach through a sequence of movement decisions."""
from copy import deepcopy
from itertools import count
import json
import math
from pathlib import Path

import numpy as np
import pytest

from agent.env.actions import ATTACK, CAST, IDLE, SECTOR_ANGLE, aim_sector
from agent.env import navigation
from agent.env.navigation import COMBAT_GUARD_STEP, SUPPRESS_DECISIONS, Navigator, combat_direction
from agent.learn.dataset import build_dataset
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy


def rectangle(left, top, right, bottom):
    return {"vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


def adjacent_scene(monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [rectangle(-130, -60, -90, 15)],
        "gap_polygons": [rectangle(-20, 100, 20, 130)],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "TestRoom", "depth": 2, "combat": True},
        "hero": {"x": 0, "y": 0, "angle": 0},
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "enemies": [{"id": 2, "name": "HeavyMelee", "x": -170, "y": 0},
                    {"id": 3, "name": "HeavyRanged", "x": 600, "y": 0}],
    }
    return obs


def test_adjacent_stall_leaves_enemy_behind_wall_and_closes_on_priority_target(monkeypatch):
    obs = adjacent_scene(monkeypatch)
    policy = HeuristicPolicy()
    hero = obs["hero"]
    for step in range(16):
        move, button, aim = policy.act(obs)
        if hero["x"] >= 360:
            assert button == ATTACK and aim == 0
            break
        assert move == 1 and aim == 0
        if step:  # The first movement pulse stalls.
            hero["x"] += 30
    else:
        pytest.fail("The hero did not close on the Brimstone")


def test_adjacent_stall_focus_drops_when_enemy_moves_behind_wall(monkeypatch):
    obs = adjacent_scene(monkeypatch)
    policy = HeuristicPolicy()
    melee = obs["enemies"][0]
    melee.update(x=0, y=170)  # The pit is between the hero and this position.
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
    np.testing.assert_array_equal(policy.act(obs), [7, IDLE, 6])
    obs["hero"].update(y=20, angle=270)
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 6])

    melee.update(x=-170, y=0)
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])


def test_adjacent_turn_tries_another_heading_after_first_pulse_stalls(monkeypatch):
    obs = adjacent_scene(monkeypatch)
    policy = HeuristicPolicy()
    hero, melee = obs["hero"], obs["enemies"][0]
    hero["angle"] = 180
    melee.update(x=170, firedAgo=0.12)
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])

    move, button, aim = policy.act(obs)  # Stalled, so position and facing are unchanged.
    assert move in (2, 8) and button == IDLE and aim == 0
    dx, dy = combat_direction(move - 1)
    hero.update(x=20 * dx, y=20 * dy, angle=math.degrees(math.atan2(-dy, dx)))
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


def test_adjacent_turn_uses_aimed_swing_when_no_facing_step_is_clear(monkeypatch):
    obs = adjacent_scene(monkeypatch)
    grid = planner.load(obs["room"]["name"])
    monkeypatch.setattr(grid, "terrain_step_clear", lambda *_args: False)
    policy = HeuristicPolicy()
    obs["hero"]["angle"] = 180
    obs["enemies"][0].update(x=170, firedAgo=0.12)
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])
    for _ in range(4):
        np.testing.assert_array_equal(policy.act(obs), [0, IDLE, 0])
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])
    for _ in range(4):
        policy.act(obs)
    obs["breakables"] = [{"name": "BlastCubeFused", "x": 100, "y": 0}]
    for _ in range(8):
        np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
        assert not policy.reflex_movement


@pytest.mark.parametrize(
    ("facing", "thug_position", "pit", "walls", "fuse_positions"),
    [
        (135, (190, -40), (30, -115, 70, 115), [], [(-65, -27)]),
        (135, (170, -40), (30, -60, 85, 60), [(-98, -80, -40, 146)], [(-131, -39), (141, 85)]),
    ],
)
def test_fuse_recovery_reaches_an_aimed_swing_without_reversing(
    monkeypatch, facing, thug_position, pit, walls, fuse_positions,
):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [rectangle(*wall) for wall in walls],
        "gap_polygons": [rectangle(*pit)],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    hero = {"x": 0, "y": 0, "angle": facing}
    thug = {"id": 2, "name": "HeavyMelee", "x": thug_position[0], "y": thug_position[1], "firedAgo": 0.1}
    obs = {
        "room": {"name": "TestRoom", "depth": 2, "combat": True},
        "hero": hero,
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "enemies": [thug],
        "breakables": [{"name": "BlastCubeFused", "x": x, "y": y, "fusing": False} for x, y in fuse_positions],
    }
    policy = UnstickPolicy(HeuristicPolicy())
    visits = {(0, 0)}
    for _ in range(12):
        move, button, aim = policy.act(obs)
        start = hero["x"], hero["y"]
        if button == ATTACK:
            assert math.dist(start, thug_position) <= 240
            assert aim == aim_sector(math.atan2(start[1] - thug_position[1], thug_position[0] - start[0]))
            return
        assert move != 0
        dx, dy = combat_direction(move - 1)
        guard = start[0] + COMBAT_GUARD_STEP * dx, start[1] + COMBAT_GUARD_STEP * dy
        if grid.terrain_step_clear(start, guard):
            end = start[0] + 54 * dx, start[1] + 54 * dy
            rounded = tuple(round(value, 4) for value in end)
            assert rounded not in visits
            visits.add(rounded)
            hero.update(x=end[0], y=end[1], angle=math.degrees(math.atan2(-dy, dx)))
        thug["firedAgo"] += 0.1
    pytest.fail("No aimed swing after 12 decisions")


@pytest.mark.parametrize("fuse_x", [45, 100])
def test_blocked_adjacent_turn_repositions_when_fuse_vetoes_swing(monkeypatch, fuse_x):
    obs = adjacent_scene(monkeypatch)
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [],
        "gap_polygons": [rectangle(30, -115, 85, 115)],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    hero, thug = obs["hero"], obs["enemies"][0]
    hero["angle"] = 180
    thug.update(x=170, firedAgo=0.12)
    obs["breakables"] = [{"name": "BlastCubeFused", "x": fuse_x, "y": 0, "fusing": False}]
    policy = UnstickPolicy(HeuristicPolicy())

    for tick in range(20):
        move, button, aim = policy.act(obs)
        start = hero["x"], hero["y"]
        if button == ATTACK:
            assert aim == aim_sector(math.atan2(start[1], 170 - start[0]))
            assert math.dist(start, (170, 0)) <= 240
            assert grid.attack_clear(start, (170, 0))
            assert math.hypot(start[0] - fuse_x, start[1] / 0.5) > 400
            break
        if move:
            dx, dy = combat_direction(move - 1)
            guard_end = start[0] + dx * COMBAT_GUARD_STEP, start[1] + dy * COMBAT_GUARD_STEP
            if tick:
                assert grid.terrain_step_clear(start, guard_end)
            if grid.terrain_step_clear(start, guard_end):
                hero.update(x=start[0] + 54 * dx, y=start[1] + 54 * dy,
                            angle=math.degrees(math.atan2(-dy, dx)))
        thug["firedAgo"] += 0.1
    else:
        pytest.fail(f"No safe swing after 20 decisions, hero at {start}")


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


def test_dry_route_tries_another_checked_heading_after_a_stall(monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [rectangle(100, -80, 200, 200)],
        "gap_polygons": [],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "TestRoom", "depth": 2, "combat": True},
        "hero": {"x": 0, "y": 0, "angle": 0},
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "enemies": [{"id": 2, "name": "PunchingBagUnit", "x": 600, "y": 0}],
    }
    policy = UnstickPolicy(HeuristicPolicy())
    navigator = Navigator(graphs={}, trails={})
    hero = obs["hero"]
    blocked = None
    stalls = 0
    for _ in range(35):
        position = hero["x"], hero["y"]
        if math.dist(position, (600, 0)) <= 240 and grid.attack_clear(position, (600, 0)):
            break
        action = policy.act(obs)
        actual = navigator.adjust(action, obs, paused=policy.reflex_movement,
                                  approach_pulse=policy.approach_pulse)
        move, button = map(int, actual[:2])
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        if blocked is None and move:
            assert policy.approach_pulse
            blocked = move
        if blocked is None:
            continue  # the initial search can take more than one slice
        assert policy.approach_pulse and button == IDLE
        if position == (0, 0) and move == blocked:
            # An unmapped edge stops this heading at the start.
            stalls += 1
            assert stalls <= navigation.STALLS_TO_PLAN
            continue
        dx, dy = combat_direction(move - 1)
        assert grid.terrain_step_clear(position, (position[0] + COMBAT_GUARD_STEP * dx,
                                                  position[1] + COMBAT_GUARD_STEP * dy))
        hero.update(x=position[0] + 50 * dx, y=position[1] + 50 * dy)
    else:
        pytest.fail(f"The hero did not reach the target from {position}")
    assert stalls == navigation.STALLS_TO_PLAN


def _stalling_route(monkeypatch, gaps=()):
    """A dry route whose first heading a wall outside the map stops."""
    grid, obs = combat_room(monkeypatch, [rectangle(300, -150, 400, 150)], [
        ("PunchingBagUnit", 750, 0, {}),
    ], gaps=gaps)
    route = navigation.CombatApproach()

    def step(position):
        obs["hero"].update(x=position[0], y=position[1])
        move = route.move(obs, position, obs["enemies"][0], 240, False, infer_stalls=True)
        route.record_move(position, move)
        return move

    return route, step


def test_a_sidestep_that_always_leads_back_gives_the_route_up_in_the_end(monkeypatch):
    route, step = _stalling_route(monkeypatch)
    # A sidestep is longer than the radius within which a heading stays out,
    # so he would go on trying the same wall between these two spots.
    spots, seen = [(0, 0), (0, 0), (0, 0), (0, 55), (0, 55), (0, 55)], []
    for i in range(80):
        seen.append(step(spots[i % len(spots)]))
        if seen[-1] is None:
            break
    else:
        pytest.fail("The route is never given up")
    assert len(seen) <= 40


def test_no_heading_tried_after_a_stall_leads_into_a_pit(monkeypatch):
    pits = [rectangle(-300, 60, 250, 300), rectangle(-300, -300, -60, 60)]
    route, step = _stalling_route(monkeypatch, pits)
    grid = planner.load("TestRoom")
    tried = set()
    for _ in range(80):
        move = step((0, 0))
        if move is None:
            break
        tried.add(move)
        dx, dy = combat_direction(move - 1)
        assert grid.terrain_step_clear((0, 0), (COMBAT_GUARD_STEP * dx, COMBAT_GUARD_STEP * dy))
    else:
        pytest.fail("The route is never given up")
    assert len(tried) > 1  # another heading was tried, so the pits had their chance


@pytest.mark.parametrize("los, dropped", [(True, True), (False, False)])
def test_a_stall_beside_an_enemy_in_sight_lets_him_swing(monkeypatch, los, dropped):
    # The map has a wall between them that the game does not see (live114 77828).
    _, obs = combat_room(monkeypatch, [rectangle(60, -150, 100, 150)], [
        ("PunchingBagUnit", 200, 0, {"los": los}),
    ])
    route = navigation.CombatApproach()
    for i in range(3):
        move = route.move(obs, (0, 0), obs["enemies"][0], 240, False, infer_stalls=True)
        route.record_move((0, 0), move)
        assert move or i == 2
    assert (move is None) == dropped


def test_a_stall_after_a_press_is_not_taken_for_a_wall(monkeypatch):
    route, step = _stalling_route(monkeypatch)
    route.held = True
    assert step((0, 0)) and step((0, 0))
    assert step((0, 0)) is None  # as before 257: the route goes, no heading is left out
    assert not route._blocked_walks


def test_a_press_holds_him_for_the_route_and_a_hit_does_not(monkeypatch):
    _, obs = combat_room(monkeypatch, [], [("PunchingBagUnit", 750, 0, {})])
    policy = HeuristicPolicy()
    obs["hud"] = {"hp": 50, "maxHp": 50}
    policy.act(obs)
    policy.note_applied_button(IDLE)
    obs["hud"]["hp"] = 40
    policy.act(obs)
    assert policy._held_until < policy._game_now
    policy.note_applied_button(CAST)
    policy.act(obs)
    assert policy._held_until > policy._game_now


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
        if math.dist(start, target) <= 240 and grid.attack_clear(mapped, planner.transform(target, 1000)):
            break
        movement, button, _ = policy.act(obs)
        assert button == IDLE and policy.reflex_movement
        if not movement:
            assert policy.base._combat_approach._pending_plans
            continue
        movements.add(movement)
        angle = (movement - 1) * SECTOR_ANGLE
        direction = combat_direction(movement - 1)
        guarded = tuple(value + COMBAT_GUARD_STEP * delta for value, delta in zip(start, direction))
        zones = planner.transform_zones(planner.combat_zones(obs)[0], 1000)
        end = planner.transform(guarded, 1000)
        assert grid.terrain_step_clear(mapped, end)
        assert grid.zones_clear(mapped, end, zones, tight=True)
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
        return result

    assert moves(grid) == [(0, IDLE, 0)] * 3 + [(1, IDLE, 0)] * 2
    assert moves(None) == [(1, IDLE, 0)] * 5


def combat_room(monkeypatch, walls, enemies, *, gaps=()):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)}, "blocking_polygons": walls, "gap_polygons": gaps,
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
    for step in range(30):
        movement, button, _ = policy.act(obs)
        if button == CAST:
            assert step >= 2 and not policy.reflex_movement
            break
        assert movement and button == IDLE and policy.reflex_movement
        advance(obs, movement)
    else:
        raise AssertionError("The route never opened a clear cast window")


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


def test_moving_enemy_keeps_valid_route_until_checked_headings_are_exhausted(monkeypatch):
    grid, obs = combat_room(monkeypatch, [rectangle(300, -150, 400, 150)], [
        ("PunchingBagUnit", 750, 24, {}),
    ])
    # Leave ample reach at the endpoint for the enemy's small movement.
    calls = []
    legs = [planner.Leg((175, -225)), planner.Leg((525, -150)), planner.Leg((725, -50))]

    def search(*args, **_options):
        calls.append(args)
        yield legs

    monkeypatch.setattr(grid, "combat_search", search)
    route = navigation.CombatApproach()

    def step(y):
        enemy = obs["enemies"][0]
        enemy["y"] = y
        move = route.move(obs, (0, 0), enemy, 240, False, infer_stalls=True)
        route.record_move((0, 0), move)
        return move

    first = step(24)
    assert first and step(26) == first
    alternate = step(24)
    assert alternate and alternate != first  # Keep the route and steer around the stall.
    for i in range(2 * 8):
        move = step(26 if i % 2 == 0 else 24)
        assert move != first
        if move is None:
            break
    else:
        pytest.fail("Staying at the same pose should exhaust the checked headings")
    assert len(calls) == 1
    for i in range(SUPPRESS_DECISIONS):
        assert step(26 if i % 2 == 0 else 24) is None
    assert len(calls) == 1
    assert step(24)
    assert len(calls) == 2


@pytest.mark.parametrize("mode", ["route", "reflex"])
def test_blocked_combat_movement_gives_way_and_reaches_attack_range(monkeypatch, mode):
    _, obs = combat_room(monkeypatch, [rectangle(140, -180, 250, 70)], [
        ("HeavyRanged", 390, 0, {}),
    ])
    policy = HeuristicPolicy()
    nav = Navigator({}, {})
    hero = obs["hero"]
    if mode == "reflex":
        choose_combat = policy._choose

        def blocked_reflex(raw_obs, hero, hud, position):
            if position[1] < 120:
                policy.reflex_movement = True
                return 1, IDLE, 0
            return choose_combat(raw_obs, hero, hud, position)

        monkeypatch.setattr(policy, "_choose", blocked_reflex)
    # The prepared map misses this barrier in front of the approach.
    # A clear exit to the south requires a committed sidestep.
    barriers = [
        rectangle(1, -120, 28, 120), rectangle(-28, -120, 28, -1),
        rectangle(-28, -120, -1, 120),
    ]
    x, y = 0, 0
    applied_moves = []
    saw_route = False
    for frame in range(80):
        action = policy.act(obs)
        if frame < 10:
            saw_route |= policy.approach_pulse
        applied = nav.adjust(action, obs, frame=2 * frame, paused=policy.reflex_movement,
                             approach_pulse=policy.approach_pulse)
        move, button, _ = applied
        policy.note_applied_movement(move)
        if button == ATTACK:
            assert y >= 0 and math.dist((x, y), (390, 0)) <= 240
            break
        if move:
            dx, dy = combat_direction(move - 1)
            end = (x + 32 * dx, y + 32 * dy)
            if not any(planner.convex_interval((x, y), end, wall["vertices"]) for wall in barriers):
                x, y = end
                hero.update(x=x, y=y, angle=math.degrees(math.atan2(-dy, dx)))
                applied_moves.append(move)
    else:
        pytest.fail(f"No reachable attack after the blocked approach; hero {(x, y)}, moves {applied_moves}")
    assert applied_moves[:4] == [7] * 4
    assert saw_route == (mode != "reflex")


@pytest.mark.parametrize("frozen_for", [5, 28, 40, 60])
def test_combat_recovers_after_inputs_start_moving_hero(monkeypatch, frozen_for):
    _, obs = combat_room(monkeypatch, [], [("HeavyRanged", 600, 0, {})])
    policy = UnstickPolicy(HeuristicPolicy())
    nav = Navigator({}, {})
    for frame in range(frozen_for + 50):
        action = policy.act(obs)
        issued = nav.adjust(action, obs, frame=2 * frame, paused=policy.reflex_movement,
                            approach_pulse=policy.approach_pulse)
        move, button, _ = issued
        policy.note_applied_movement(move)
        if frame < frozen_for:
            continue  # inputs are issued, but the hero cannot act or turn yet
        if button == ATTACK:
            hero = obs["hero"]
            assert math.dist((hero["x"], hero["y"]), (600, 0)) <= 240
            return
        if move:
            advance(obs, move, 32)
    pytest.fail("No attack after movement resumed")


def test_vetoed_walks_do_not_start_combat_recovery(monkeypatch):
    _, obs = combat_room(monkeypatch, [], [("HeavyRanged", 600, 0, {})])
    policy = HeuristicPolicy()
    for _ in range(20):
        move, _, _ = policy.act(obs)
        assert move == 1
        policy.note_applied_movement(0)  # a late input guard withheld the walk
    for _ in range(20):
        move, button, _ = policy.act(obs)
        if button == ATTACK:
            return
        if move:
            advance(obs, move, 32)
    pytest.fail("No attack after the input guard released movement")


def test_stalled_combat_casts_at_reachable_secondary_target(monkeypatch):
    _, obs = combat_room(monkeypatch, [], [("HeavyRanged", 800, 0, {})])
    policy = HeuristicPolicy()
    for _ in range(10):
        assert policy.act(obs)[0] == 1
    obs["hero"]["castAmmo"] = 1
    obs["enemies"].append(dict(id=2, name="HeavyMelee", x=0, y=400))
    assert tuple(policy.act(obs)) == (0, CAST, 6)


def test_navigator_trap_detour_clears_plate_along_actual_diagonal(monkeypatch):
    _, obs = combat_room(monkeypatch, [], [])
    obs["traps"] = [{"name": "SpikeTrap", "x": 170, "y": 0}]
    move = int(Navigator({}, {}).adjust(np.array([1, IDLE, 0]), obs)[0])
    assert move
    end = advance(obs, move, COMBAT_GUARD_STEP)
    assert planner.zone_gap((170, 0, 100), (0, 0), end) > 100


def test_navigator_trap_exit_avoids_mapped_pit(monkeypatch):
    grid, obs = combat_room(monkeypatch, [], [], gaps=[rectangle(-195, -145, -105, 65)])
    obs["hero"].update(x=-80, y=-40)
    obs["traps"] = [{"name": "SpikeTrap", "x": 0, "y": 0}]
    nav = Navigator({}, {})
    for intent in (7, 8):
        move = nav.adjust([intent, IDLE, 0], obs)[0]
        assert move
        end = navigation.LavaView.end((-80, -40), move, COMBAT_GUARD_STEP)
        assert grid.terrain_step_clear((-80, -40), end)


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


def test_approach_keeps_closing_on_brimstone_in_cast_range(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(100, -140, 180, 140)], [
        ("HeavyRanged", 557, 0, {}),
    ])
    obs["hero"]["castAmmo"] = 3
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == IDLE and policy.reflex_movement
    obs["hero"].update(x=80, y=192, angle=22)
    assert tuple(policy.act(obs)[:2]) == (0, CAST)  # the line is clear past the corner (handoff 178)
    obs["hero"]["castAmmo"] = 0
    policy._opening_cast_until = 0
    movement, button, _ = policy.act(obs)
    assert movement and button == IDLE and policy.reflex_movement

def advance(obs, movement, stride=50):
    dx, dy = combat_direction(movement - 1)
    hero = obs["hero"]
    hero.update(x=hero["x"] + stride * dx, y=hero["y"] + stride * dy,
                angle=math.degrees(math.atan2(-dy, dx)))
    return hero["x"], hero["y"]


def test_pots_do_not_interrupt_melee(monkeypatch):
    for pots in [[(-60, 0)], [(-60, 0), (0, 60), (0, -60)]]:
        _, obs = combat_room(monkeypatch, [rectangle(35, -150, 55, 150)], [
            ("PunchingBagUnit", -190, 0, {}),
        ])
        obs["hero"]["angle"] = 180
        obs["breakables"] = [dict(name="BreakablePot", x=x, y=y) for x, y in pots]
        policy = HeuristicPolicy()
        assert policy.act(obs)[1] == ATTACK
        assert not policy.reflex_movement


def test_trap_escape_clears_wall_at_input_and_remembers_failed_sectors(monkeypatch):
    grid, obs = combat_room(monkeypatch, [rectangle(20, -150, 55, 150)], [
        ("PunchingBagUnit", 750, 0, {}),
    ])
    obs["traps"] = [dict(name="SpikeTrap", x=-50, y=0)]
    policy = HeuristicPolicy()
    navigator = Navigator({}, {})
    issued = set()
    for _ in range(2):
        action = policy.act(obs)
        assert policy.reflex_movement
        movement = navigator.adjust(action, obs, paused=policy.reflex_movement,
                              approach_pulse=policy.approach_pulse)[0]
        assert movement and movement not in issued
        issued.add(movement)
        assert policy._combat_approach._last_move == ((0, 0), movement - 1)
        angle = (movement - 1) * SECTOR_ANGLE
        end = COMBAT_GUARD_STEP * math.cos(angle), -COMBAT_GUARD_STEP * math.sin(angle)
        assert grid.terrain_step_clear((0, 0), end)
        assert abs(end[0]) < 1e-6  # 20 units of continuous clearance from the wall
    for _ in range(4):
        policy.act(obs)
        assert not policy.reflex_movement


def test_escape_uses_trigger_and_blast_ellipse(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(300, -100, 400, 100)], [
        ("PunchingBagUnit", -800, 0, {}),
    ])
    obs["traps"] = [dict(name="SpikeTrap", x=105, y=0)]
    obs["breakables"] = [dict(name="BlastCubeFused", x=0, y=250, fusing=True)]
    policy = HeuristicPolicy()
    assert tuple(policy.act(obs)) == (5, IDLE, 4)
    assert not policy.reflex_movement


def test_new_trap_invalidates_cached_route(monkeypatch):
    grid, obs = combat_room(monkeypatch, [rectangle(300, -150, 400, 150)], [
        ("PunchingBagUnit", 1000, 0, {}),
    ])
    policy = HeuristicPolicy()
    movement, _, _ = policy.act(obs)
    start = advance(obs, movement)
    old_legs = policy._combat_approach._legs
    # Put an armed plate along the upcoming pulse, outside the trigger
    # and outside the planning margin at the current position.
    x, y = old_legs[0].point
    length = math.dist(start, (x, y))
    trap = tuple(a + 112 * (b - a) / length for a, b in zip(start, (x, y)))
    obs["traps"] = [dict(name="SpikeTrap", x=trap[0], y=trap[1])]
    for _ in range(10):
        movement, _, _ = policy.act(obs)
        assert policy.reflex_movement
        if movement:
            break
        assert policy._combat_approach._pending_plans
    else:
        pytest.fail("The teacher did not replan around the armed trap")
    assert policy._combat_approach._legs and policy._combat_approach._legs != old_legs
    finish = advance(obs, movement, COMBAT_GUARD_STEP)
    assert grid.terrain_step_clear(start, finish)
    assert planner.zone_gap((*trap, 110), start, finish) > 110


def test_navigator_vetoes_fuse_seen_only_after_policy_call(monkeypatch):
    _, obs = combat_room(monkeypatch, [rectangle(300, -150, 400, 150)], [
        ("PunchingBagUnit", 1000, 0, {}),
    ])
    policy = UnstickPolicy(HeuristicPolicy())
    action = policy.act(obs)
    assert action[0] and policy.reflex_movement

    fresh = deepcopy(obs)
    x, y = advance(fresh, action[0], stride=30)
    dx, dy = combat_direction(action[0] - 1)
    offset = COMBAT_GUARD_STEP + 400 / math.hypot(dx, 2 * dy) - 10
    fuse = dict(name="BlastCubeFused", x=x + dx * offset, y=y + dy * offset, fusing=False)
    fresh["breakables"] = [fuse]
    nav = Navigator({}, {})
    flags = dict(paused=policy.reflex_movement, approach_pulse=policy.approach_pulse)
    assert nav.adjust(action, fresh, **flags)[0] == action[0]
    fuse["fusing"] = True
    old_pose = {**fresh, "hero": obs["hero"]}
    assert nav.adjust(action, old_pose, **flags)[0] == action[0]
    assert nav.adjust(action, fresh, **flags)[0] == 0


def test_non_route_reflex_turns_away_from_fresh_trap():
    action = np.array([1, IDLE, 0])
    obs = {"hero": {"x": 0, "y": 0}, "room": {"name": "TestRoom"},
           "traps": [{"name": "SpikeTrap", "x": 150, "y": 40}]}
    nav = Navigator({}, {})
    assert list(nav.adjust(action, obs, paused=True)) == [2, IDLE, 0]
    assert list(nav.adjust(action, obs, paused=True, approach_pulse=True)) == [0, IDLE, 0]
    obs["breakables"] = [{"name": "BlastCubeFused", "fusing": True, "x": 70, "y": -225}]
    assert list(nav.adjust(action, obs, paused=True)) == [0, IDLE, 0]


@pytest.mark.parametrize("distance, button", [(225, ATTACK), (540, CAST)])
def test_enemy_across_gap_can_be_hit_in_range(monkeypatch, distance, button):
    grid, obs = combat_room(monkeypatch, [], [("PunchingBagUnit", distance, 0, {})],
                            gaps=[rectangle(100, -150, 150, 150)])
    assert not grid.has_sight((0, 0), (distance, 0), ignored=())
    obs["hero"]["castAmmo"] = 3
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == button
    assert not policy.reflex_movement


def pocket(monkeypatch):
    # Opening to the west, opposite the enemy. A straight fallback remains
    # stuck at the closed end while a completed search heads out of the U.
    return combat_room(monkeypatch, [
        rectangle(-300, -250, 325, -200),
        rectangle(-300, 200, 325, 250),
        rectangle(275, -200, 325, 200),
    ], [("PunchingBagUnit", 800, 0, {})])


def test_budget_exhaustion_resumes_search_out_of_u_pocket(monkeypatch):
    grid, obs = pocket(monkeypatch)
    original = getattr(grid, "combat_search", None)
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(grid, "combat_search", counted, raising=False)
    monkeypatch.setattr(navigation, "COMBAT_PLAN_EXPANSIONS", 32, raising=False)
    # Force a timeout on the old implementation.
    clock = iter((0,))
    monkeypatch.setattr(planner, "perf_counter", lambda: next(clock, 1), raising=False)
    policy = HeuristicPolicy(infer_stalls=False)
    first = tuple(policy.act(obs))
    failed_after_first = bool(policy._combat_approach._failed_plans)
    for _ in range(199):
        action = policy.act(obs)
        if action[0] and policy.reflex_movement:
            break
    else:
        pytest.fail("Search never found the route out of the U-pocket")
    assert first == (0, IDLE, 0) and not failed_after_first
    assert combat_direction(action[0] - 1)[0] < 0
    assert len(calls) == 1
    assert not policy._combat_approach._failed_plans


@pytest.mark.parametrize("budget", [384, 32])
def test_fallback_movement_does_not_starve_u_pocket_search(monkeypatch, budget):
    if budget == 384:
        grid, obs = combat_room(monkeypatch, [
            rectangle(-600, -400, 325, -350),
            rectangle(-600, 350, 325, 400),
            rectangle(275, -350, 325, 350),
        ], [("PunchingBagUnit", 800, 0, {})])
    else:
        grid, obs = pocket(monkeypatch)
    monkeypatch.setattr(navigation, "COMBAT_PLAN_EXPANSIONS", budget)
    policy = UnstickPolicy(HeuristicPolicy())
    nav = Navigator({}, {})
    fallback_moves = 0
    for decision in range(300):
        start = obs["hero"]["x"], obs["hero"]["y"]
        if math.dist(start, (800, 0)) <= 240 and grid.attack_clear(start, (800, 0)):
            break
        action = policy.act(obs)
        move, _, _ = nav.adjust(action, obs, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse)
        if move:
            dx, dy = combat_direction(move - 1)
            end = start[0] + 50 * dx, start[1] + 50 * dy
            if not any(grid._intersecting_polygons(start, end)):
                advance(obs, move, 50)
                fallback_moves += not policy.reflex_movement
    else:
        pytest.fail(f"Budget {budget} did not reach the enemy within 300 decisions")
    assert fallback_moves
    print(f"Budget {budget}: arrived after {decision} decisions, {fallback_moves} applied fallback moves")


def test_short_interrupt_keeps_pending_work_and_hold_budget(monkeypatch):
    grid, obs = pocket(monkeypatch)
    calls = []

    def pending(*args, **_options):
        calls.append(args)
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    approach = navigation.CombatApproach()
    enemy = obs["enemies"][0]
    for _ in range(navigation.MAX_SEARCH_HOLDS):
        assert approach.move(obs, (0, 0), enemy, 240, False, infer_stalls=False) == 0
        approach.interrupt()
    assert approach.move(obs, (0, 0), enemy, 240, False, infer_stalls=False) is None
    assert len(calls) == 1

    # A new target in the same room starts its own search but gets no fresh
    # holds: the allowance spans target switches (review of 18e285d).
    enemy["id"] += 1
    assert approach.move(obs, (0, 0), enemy, 240, False, infer_stalls=False) is None
    assert len(calls) == 2


def test_alternating_targets_cannot_hold_the_hero_still(monkeypatch):
    # Review of 18e285d: two Louts trading places as the nearest each
    # decision reset the hold allowance every time, so the hero issued no
    # move in 300 decisions. Holds now total at most the cap per room.
    grid, obs = pocket(monkeypatch)

    def pending(*args, **kwargs):
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    approach = navigation.CombatApproach()
    first = dict(obs["enemies"][0])
    second = dict(first, id=first["id"] + 1, y=first["y"] + 1)
    results = [approach.move(obs, (0, 0), (first, second)[i % 2], 240, False, infer_stalls=False)
               for i in range(40)]
    assert results.count(0) <= navigation.MAX_SEARCH_HOLDS
    assert results[navigation.MAX_SEARCH_HOLDS:].count(None) == 40 - navigation.MAX_SEARCH_HOLDS


def test_pending_reverse_search_survives_fallback_cell_crossings(monkeypatch):
    grid, obs = pocket(monkeypatch)
    calls = []
    updates = []

    def pending(start, goal, *args, reverse=False, **_options):
        calls.append((start, reverse))
        while True:
            updates.append((yield planner.SEARCH_PENDING))

    monkeypatch.setattr(grid, "combat_search", pending)
    approach = navigation.CombatApproach()
    enemy = obs["enemies"][0]
    for _ in range(navigation.MAX_SEARCH_HOLDS):
        assert approach.move(obs, (0, 0), enemy, 240, False, infer_stalls=False) == 0

    # Fallback can turn the corner out of sight of the old search origin.
    for point in [(-225, 300), (-175, 300), (-125, 300)]:
        assert approach.move(obs, point, enemy, 240, False, infer_stalls=False) is None
    assert calls == [((0, 0), False), ((-225, 300), True)]
    assert updates[-2:] == [(-175, 300), (-125, 300)]


def test_dataset_route_labels_are_independent_of_clock(monkeypatch, tmp_path):
    _, obs = pocket(monkeypatch)
    capture = tmp_path / "pocket.jsonl"
    capture.write_text("".join(json.dumps({"k": "obs", "f": frame, "d": {"obs": obs}}) + "\n"
                               for frame in range(1, 201)))
    monkeypatch.setattr(navigation, "COMBAT_PLAN_EXPANSIONS", 32, raising=False)
    monkeypatch.setattr(planner, "perf_counter", lambda: 0, raising=False)
    first = build_dataset([capture], frames_per_step=1)
    ticks = count()
    monkeypatch.setattr(planner, "perf_counter", lambda: next(ticks), raising=False)
    second = build_dataset([capture], frames_per_step=1)
    np.testing.assert_array_equal(first.actions, second.actions)
    assert first.actions[0, 0] == 0
    assert np.any(np.isin(first.actions[:, 0], (4, 5, 6)))


def test_failed_search_is_cached_by_exact_endpoints_hazards_and_enemy(monkeypatch):
    grid, obs = combat_room(monkeypatch, [rectangle(300, -1500, 400, 1500)], [
        ("PunchingBagUnit", 1000, 0, {}),
    ])
    plan = grid.combat_search
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return plan(*args, **kwargs)

    monkeypatch.setattr(grid, "combat_search", counted)
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(30):
        policy.act(obs)
    assert not policy.reflex_movement
    assert len(calls) == 1
    obs["enemies"][0]["id"] += 1
    policy.act(obs)
    assert len(calls) == 2
    obs["traps"] = [dict(name="SpikeTrap", x=150, y=150)]
    policy.act(obs)
    assert len(calls) == 3

@pytest.mark.parametrize("cast", [False, True])
def test_projectile_passable_obstacle_keeps_in_range_attack(monkeypatch, cast):
    ghost = dict(rectangle(90, -100, 110, 100), stops_projectiles=False)
    grid, obs = combat_room(monkeypatch, [ghost], [
        ("PunchingBagUnit", 400 if cast else 200, 0, {}),
    ])
    obs["hero"]["castAmmo"] = int(cast)
    target = (obs["enemies"][0]["x"], 0)
    assert not grid.walk_clear((0, 0), target)
    assert HeuristicPolicy().act(obs)[1] == (CAST if cast else ATTACK)
    _, obs = combat_room(monkeypatch, [ghost, rectangle(130, -100, 150, 100)], [
        ("PunchingBagUnit", target[0], 0, {}),
    ])
    obs["hero"]["castAmmo"] = int(cast)
    assert HeuristicPolicy().act(obs)[1] == IDLE


@pytest.mark.parametrize("trap_x, expected_searches", [(5000, 1), (600, 12)])
def test_trap_jitter_bounds_holds_and_preserves_unaffected_search(monkeypatch, trap_x, expected_searches):
    grid, obs = combat_room(monkeypatch, [rectangle(300, -300, 400, 300)], [
        ("PunchingBagUnit", 1000, 0, {}),
    ])
    calls = []

    def pending(*args, **_options):
        calls.append(args)
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    policy = HeuristicPolicy(infer_stalls=False)
    holds = []
    for step in range(12):
        obs["traps"] = [dict(name="SpikeCube", x=trap_x, y=640 + 20 * (step % 2))]
        policy.act(obs)
        holds.append(policy.reflex_movement)
    assert holds == [True] * 3 + [False] * 9
    assert len(calls) == expected_searches


@pytest.mark.parametrize("moving_endpoint", ["hero", "enemy"])
def test_exhausted_search_does_not_poison_another_position_in_same_cell(monkeypatch, moving_endpoint):
    grid, obs = combat_room(monkeypatch, [rectangle(190, -300, 212, 300)], [
        ("PunchingBagUnit", 321, 0, {}),
    ])
    calls = []

    def search(start, goal, *args, **_options):
        calls.append((start, goal))
        if start == (0, 0) and goal == (321, 0):
            yield planner.SEARCH_PENDING
            yield None
        else:
            yield [planner.Leg((0, -400)), planner.Leg((280, -180))]

    monkeypatch.setattr(grid, "combat_search", search)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    if moving_endpoint == "hero":
        obs["hero"]["x"] = 12
    else:
        obs["enemies"][0]["x"] = 309
    policy.act(obs)  # the earlier search exhausts here
    policy.act(obs)
    assert len(calls) == 2
    assert policy.reflex_movement


def test_snap_tries_other_cells_when_nearest_is_disconnected():
    grid = planner.RoomGrid({"blocking_polygons": [], "gap_polygons": []})
    start = (12.5, 10)
    nearest = (0, -1)
    # A synthetic clearance raster with a one-cell pocket below the hero.
    grid.cells = {(x, y) for x in (-1, 0, 1) for y in (-2, -1, 0) if (x, y) != nearest}
    legs = grid.plan(start, (400, 12.5), 50, allow_dash=False)
    assert legs and planner.cell_at(*legs[0].point) != nearest
    assert math.dist(legs[-1].point, (400, 12.5)) <= 50


@pytest.mark.parametrize("stride, frames", [
    (50, (56622, 56867, 57117, 57365, 57627, 58702, 58961, 59234)),
    (65, (57963,)),
])
def test_live032_spawner_route_respects_plate_and_terrain(stride, frames, monkeypatch):
    log = Path("runtime/logs/live032.jsonl")
    grid = planner.load("A_Combat11")
    if grid is None or not log.exists():
        pytest.skip("requires local live032 and prepared A_Combat11 geometry")
    frames = set(frames)
    for line in log.open():
        if '"A_Combat11"' not in line:
            continue
        event = json.loads(line)
        if event["k"] != "obs" or event["f"] not in frames:
            continue
        frames.remove(event["f"])
        obs = event["d"]["obs"]
        enemy = next(row for row in obs["enemies"] if row["name"] == "LightSpawner")
        obs["enemies"] = [enemy]
        # Project walking to melee range without repeatedly spending frozen cast ammo.
        obs["hero"]["castAmmo"] = 0
        target = enemy["x"], enemy["y"]
        aligned, mirror = grid.alignment(obs["doors"])
        assert aligned and mirror is None
        policy = UnstickPolicy(HeuristicPolicy())
        nav = Navigator({}, {})
        for _ in range(100):
            start = obs["hero"]["x"], obs["hero"]["y"]
            if math.dist(start, target) <= 240 and grid.attack_clear(start, target):
                break
            action = policy.act(obs)
            issued = nav.adjust(action, obs, paused=policy.reflex_movement,
                              approach_pulse=policy.approach_pulse)
            assert policy.reflex_movement and issued[0] == action[0]
            if not issued[0]:
                assert policy.base._combat_approach._pending_plans
                continue
            dx, dy = combat_direction(issued[0] - 1)
            guarded = start[0] + dx * COMBAT_GUARD_STEP, start[1] + dy * COMBAT_GUARD_STEP
            assert grid.terrain_step_clear(start, guarded)
            assert planner.zone_gap((4805.1, 8719.5, 110), start, guarded) > 110
            advance(obs, issued[0], stride)
        else:
            pytest.fail(f"Route from frame {event['f']} did not reach the spawner")
        if not frames:
            break
    assert not frames


def test_fallback_walk_avoids_a_lit_fuse_blast(monkeypatch):
    # Fresh Codex review of 3bc6a4f: with the swing vetoed by an unlit urn and
    # no qualifying detour, the fallback walked east into a lit blast (the
    # navigator checks lit fuses only for paused movement).
    obs = adjacent_scene(monkeypatch)
    grid = planner.load(obs["room"]["name"])
    monkeypatch.setattr(grid, "terrain_step_clear", lambda *_args: False)
    policy = HeuristicPolicy()
    obs["hero"]["angle"] = 180
    obs["enemies"][0].update(x=220, firedAgo=0.12)
    obs["breakables"] = [{"name": "BlastCubeFused", "x": 100, "y": 0, "fusing": False},
                         {"name": "BlastCubeFused", "x": 450, "y": 0, "fusing": True}]
    moves = [int(policy.act(obs)[0]) for _ in range(10)]
    # The first decision is the ordinary approach walk (unchanged from main);
    # every fallback after the vetoed swing must keep out of the lit blast.
    assert 1 not in moves[1:]



def test_navigator_stops_any_walk_into_a_lit_blast():
    # Fresh Codex reviews of 71166be and a0e4f13: unpaused walks (Unstick
    # substitutes, ordinary approaches) walked into a visible lit blast, and a
    # detour heading bypassed the trap, lava and pit checks. Any walk into a
    # lit blast stops for the decision; a clear walk is untouched.
    action = np.array([1, IDLE, 0])
    obs = {"hero": {"x": 0, "y": 0}, "room": {"name": "TestRoom"},
           "breakables": [{"name": "BlastCubeFused", "fusing": True, "x": 450, "y": 0}]}
    nav = Navigator({}, {})
    assert int(nav.adjust(action, obs)[0]) == 0
    assert int(nav.adjust(action, obs, paused=True)[0]) == 0
    away = np.array([5, IDLE, 0])
    assert int(Navigator({}, {}).adjust(away, obs)[0]) == 5



def test_navigator_steps_off_a_plate_away_from_a_lit_blast():
    # Claude review of a0e4f13: on an armed plate with a lit urn nearby, a
    # blocked heading must not leave the hero standing on the plate.
    obs = {"hero": {"x": -80, "y": -40}, "room": {"name": "TestRoom"},
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0}],
           "breakables": [{"name": "BlastCubeFused", "fusing": True, "x": -375, "y": -100}]}
    for intent in range(1, 9):
        move = int(Navigator({}, {}).adjust(np.array([intent, IDLE, 0]), obs)[0])
        assert move, intent  # never stands on the plate



def test_navigator_plate_escape_prefers_the_policy_request_when_it_clears_the_blast():
    # Fresh Codex review of 8687336: on a plate with a saved exit east and an
    # urn lit to the east, the clear westward request must win over a
    # step-off that could head into unmapped hazards.
    nav = Navigator({}, {})
    obs = {"hero": {"x": 0, "y": 0}, "room": {"name": "TestRoom"},
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0}]}
    east = np.array([1, IDLE, 0])
    nav.adjust(east, obs, paused=True)  # leaves a saved way off eastwards
    obs["breakables"] = [{"name": "BlastCubeFused", "fusing": True, "x": 380, "y": 0}]
    west = np.array([5, IDLE, 0])
    assert int(nav.adjust(west, obs, paused=True)[0]) == 5



def test_navigator_plate_escape_never_picks_a_mapped_pit(monkeypatch):
    # Claude review of ccceec2: hero on a SpikeTrap at (0, 0), a lit urn at
    # (-500, -200), a mapped pit west; step_off turned request 4 into 5 (west,
    # into the pit). Approach pulses never get a replacement heading.
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [],
                             "gap_polygons": [rectangle(-200, -60, -150, 150)]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {"hero": {"x": -80, "y": -40}, "room": {"name": "TestRoom"}, "doors": [{"id": 1, "x": 0, "y": 0}],
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0}],
           "breakables": [{"name": "BlastCubeFused", "fusing": True, "x": -500, "y": -200}]}
    for kwargs in ({}, {"paused": True}):
        move = int(Navigator({}, {}).adjust(np.array([4, IDLE, 0]), obs, **kwargs)[0])
        if move:
            dx, dy = combat_direction(move - 1)
            end = -80 + dx * COMBAT_GUARD_STEP, -40 + dy * COMBAT_GUARD_STEP
            assert grid.terrain_step_clear((-80, -40), end), (kwargs, move)
