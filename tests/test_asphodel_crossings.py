"""Offline Asphodel regressions. Rebuild local maps with --asphodel."""
import math
from pathlib import Path

import numpy as np
import pytest

from agent.env import navigation
from agent.env.actions import DASH
from agent.macro import planner
from agent.macro.rules import _SECTORS
from agent.policy.heuristic import HeuristicPolicy
from agent.policy.unstick import UnstickPolicy
from offline_lava_replay import samples


def island_grid(width=160):
    def rectangle(left, top, right, bottom, object_id):
        return {"id": object_id, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}

    return planner.RoomGrid({
        "room": "B_Test",
        "blocking_polygons": [rectangle(-1200, -500, 1200, -70, 2),
                              rectangle(-1200, 100, 1200, 500, 3)],
        "gap_polygons": [],
        "lava_polygons": [rectangle(55, -70, 55 + width, 100, 1)],
        "anchors": {10: (425, 12.5)},
    })


@pytest.mark.parametrize("width, walking", [(160, False), (260, True)])
def test_macro_crosses_a_split_island_by_dash_before_walking(width, walking):
    grid = island_grid(width)
    route = grid.plan((12.5, 12.5), (425, 12.5), 30, allow_dash=False, tight=True, lava_crossing=True)
    crossing, = [leg for leg in route if leg.takeoff is not None]
    assert crossing.lava_walk == walking
    assert not list(grid.lava_intervals(crossing.point, crossing.point))


def test_combat_approach_dispatches_a_crossing_dash(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {"room": {"name": "B_Test", "combat": True},
           "hero": {"x": 12.5, "y": 12.5}, "doors": [{"id": 10, "x": 425, "y": 12.5}]}
    approach = navigation.CombatApproach()
    enemy = {"id": 1, "x": 425, "y": 12.5}
    # The search yields after each bounded slice while the hero is at the bank.
    for _ in range(30):
        action = approach.move(obs, (12.5, 12.5), enemy, 105, False, infer_stalls=False)
        if isinstance(action, tuple):
            break
    assert action == (1, DASH)
    sent = navigation.Navigator({}, {}).adjust(
        np.array([*action, 0]), obs, frame=1, paused=True)
    assert tuple(sent[:2]) == action


def test_input_guard_tries_another_lava_exit_when_a_fuse_blocks_the_shortest(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {"room": {"name": "B_Test", "combat": True},
           "hero": {"x": 90, "y": 12.5}, "doors": [{"id": 10, "x": 425, "y": 12.5}],
           "traps": [{"name": "BloodMine", "x": -220, "y": 12.5}]}
    view = navigation.LavaView(obs, grid)
    assert view.escape((90, 12.5), navigation.COMBAT_GUARD_STEP)[1] == 5
    nav = navigation.Navigator({}, {})
    action = nav.adjust(np.array([5, 0, 0]), obs, frame=1, paused=True)
    assert action[0] == 1


def test_unresolved_lava_escape_keeps_the_requested_walk():
    grid = planner.RoomGrid({
        "room": "B_Test", "blocking_polygons": [], "gap_polygons": [],
        "lava_polygons": [{"id": 1, "vertices": [(-3000, -3000), (3000, -3000),
                                                (3000, 3000), (-3000, 3000)]}],
    })
    view = navigation.LavaView({}, grid)
    assert view.escape((0, 0), 105) is None
    assert view.walk_move((0, 0), 5, 105) == 5


@pytest.fixture(scope="module")
def recorded_frames():
    log = Path("runtime/asphodel.jsonl")
    if not log.is_file():
        pytest.skip("requires the worktree-local live032 Asphodel extract")
    return {frame: obs for _, frame, obs in samples(log) if frame in (582265, 582300, 582400, 582899)}


def test_frame_582899_escapes_with_slowed_walks(recorded_frames):
    obs = recorded_frames[582899]
    grid = planner.load(obs["room"]["name"])
    if grid is None:
        pytest.skip("requires locally rebuilt Asphodel maps")
    aligned, mirror = grid.alignment(obs["doors"], breakables=obs["breakables"])
    assert aligned
    lava = navigation.LavaView(obs, grid, mirror)
    hero = obs["hero"] = dict(obs["hero"])
    base = HeuristicPolicy()
    policy = UnstickPolicy(base)
    base._dash_wait = 35  # model the dash cooldown during the slowed walk
    nav = navigation.Navigator({}, {})
    start = hero["x"], hero["y"]
    assert lava.intervals(start, start)
    for i in range(4):
        action = nav.adjust(policy.act(obs), obs, frame=582899 + 12 * i,
                            paused=policy.reflex_movement, approach_pulse=policy.approach_pulse)
        assert action[0] == 3 and action[1] != DASH
        hero["x"], hero["y"] = lava.end((hero["x"], hero["y"]), action[0], 27)
        hero["angle"] = (int(action[0]) - 1) * 45
    assert not lava.intervals((hero["x"], hero["y"]), (hero["x"], hero["y"]))


MAPS = sorted(planner.GEOMETRY_DIR.glob("B_*.json"))


@pytest.mark.parametrize("path", MAPS, ids=lambda path: path.stem)
def test_asphodel_boat_connectivity(path):
    if len(MAPS) != 25:
        pytest.skip("requires all 25 locally rebuilt Asphodel maps")
    grid = planner.load(path.stem).after_wrapping
    missing = []
    for spawn in grid.geometry["starts"]:
        # Authored HeroStart can be on an arriving boat before the
        # entrance animation. Use the nearest grid point on dry floor.
        sx, sy = planner.cell_at(*spawn)
        start = min((planner.centre((x, y))
                     for x in range(sx - 25, sx + 26) for y in range(sy - 25, sy + 26)
                     if (x, y) not in grid.cells), key=lambda point: math.dist(spawn, point))
        for boat, (x, y, radius) in grid.boat_interactions.items():
            route = grid.plan(start, (x, y), radius, allow_dash=False, approach=True,
                              door=True, tight=True, lava_crossing=True)
            if route is None:
                missing.append((spawn, boat))
                continue
            for leg in route:
                if leg.takeoff is None:
                    continue
                assert grid.terrain_step_clear(leg.takeoff, leg.point, include_lava=False)
                assert not list(grid.lava_intervals(leg.point, leg.point))
                if not leg.lava_walk:
                    near, far = [(leg.takeoff[0] + (leg.point[0] - leg.takeoff[0]) * f,
                                  leg.takeoff[1] + (leg.point[1] - leg.takeoff[1]) * f)
                                 for f in (0.75, 1.3)]
                    assert grid.lava_dash_clear(leg.takeoff, near, far)
    if missing and path.stem == "B_Wrapping01":
        pytest.xfail("scripted moving-platform encounter needs a recorded post-combat pose")
    assert not missing, (path.stem, missing)


@pytest.mark.parametrize("frame, boat_id", [(582265, 520284), (582300, 520284), (582400, 520280)])
@pytest.mark.parametrize("only_crossing", [False, True])
def test_live032_boat_choice_with_delayed_frames(monkeypatch, recorded_frames, frame, boat_id, only_crossing):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    obs = recorded_frames[frame]
    if planner.load(obs["room"]["name"]) is None:
        pytest.skip("requires locally rebuilt Asphodel maps")
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    hero = obs["hero"]
    if only_crossing:
        boat_id = 520280
        obs = {**obs, "doors": [door for door in obs["doors"] if door["id"] == boat_id]}
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=(hero["x"], hero["y"]), traps=False)
    snapshot = macro._snapshot

    def delayed():
        observed, n, speed, captured = snapshot()
        return {**obs, "hero": {**hero, **observed["hero"]}}, n, speed, captured

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    dashes = []

    def tap(button, **kwargs):
        assert button == "dash"
        heading = _SECTORS.index(state["held"]) + 1
        state["pos"][:] = navigation.LavaView.end(state["pos"], heading, 300)
        state["trail"].append((state["clock"], *state["pos"]))
        dashes.append(tuple(state["pos"]))

    macro.c.tap = tap
    presses = []
    macro.interact = lambda: presses.append(tuple(state["pos"]))
    assert macro.take_door(budget=20 if only_crossing else 10)["id"] == boat_id
    assert bool(dashes) == (only_crossing and frame != 582400)
    grid = planner.load(obs["room"]["name"])
    x, y, radius = grid.boat_interactions[boat_id]
    assert math.dist(presses[0], (x, y)) <= radius
    assert not any(grid.lava_intervals(presses[0], presses[0]))
    # Model a refused interaction. A second macro call must not attempt to
    # close in on the offshore anchor.
    assert macro.take_door(budget=1)["id"] == boat_id
    assert presses[0] == presses[1]


@pytest.mark.parametrize("width", [160, 260])
def test_macro_executes_the_validated_crossing(monkeypatch, width):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    grid = island_grid(width)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=(12.5, 12.5), traps=False)
    snapshot = macro._snapshot

    def delayed():
        obs, frame, speed, captured = snapshot()
        obs.update(room={"name": "B_Test", "biome": "Asphodel"},
                   doors=[{"id": 10, "x": 425, "y": 12.5}])
        return obs, frame, speed, captured

    def tap(button, **kwargs):
        assert button == "dash" and state["held"] == "right"
        state["pos"][0] += 300
        state["trail"].append((state["clock"], *state["pos"]))
        dashes.append(tuple(state["pos"]))

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    macro.c.tap = tap
    dashes = []
    assert macro._walk_geometry(425, 12.5, 30, 10.0)
    assert math.dist(state["pos"], (425, 12.5)) <= 30
    assert bool(dashes) == (width == 160)
