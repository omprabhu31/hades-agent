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


def island_grid(width=130, slit=False):
    def rectangle(left, top, right, bottom, object_id):
        return {"id": object_id, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}

    return planner.RoomGrid({
        "room": "B_Test",
        "blocking_polygons": [rectangle(-1200, -500, 1200, -70, 2),
                              rectangle(-1200, 100, 1200, 500, 3)],
        "gap_polygons": [],
        # A slit too narrow for the hero still lets a straight line through.
        "lava_polygons": ([rectangle(55, -70, 55 + width, 5, 1), rectangle(55, 20, 55 + width, 100, 4)]
                          if slit else [rectangle(55, -70, 55 + width, 100, 1)]),
        "anchors": {10: (425, 12.5)},
    })


@pytest.mark.parametrize("width, walking", [(130, False), (240, True)])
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


@pytest.mark.parametrize("room, ready_at", [("B_Test", 8), ("B_Boss01", 4)])
def test_approach_crossing_keeps_its_decision_cooldown_outside_the_hydra(monkeypatch, room, ready_at):
    monkeypatch.setattr(planner, "load", lambda room: island_grid())
    policy = HeuristicPolicy(infer_stalls=False)
    obs = {"room": {"name": room, "combat": True},
           "hero": {"x": 12.5, "y": 12.5, "hp": 100, "angle": 0},
           "doors": [{"id": 10, "x": 425, "y": 12.5}], "elapsed_frames": 5}
    policy.act(obs)
    policy.note_applied_button(DASH)
    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: (1, DASH))
    obs["enemies"] = [{"id": 20, "name": "BloodlessGrenadier", "x": 425, "y": 12.5,
                       "los": True, "hpFrac": 1}]
    for _ in range(ready_at - 1):
        assert policy.act(obs)[1] != DASH
    assert policy.act(obs)[1] == DASH


def test_input_guard_tries_another_lava_exit_when_a_fuse_blocks_the_shortest(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {"room": {"name": "B_Test", "combat": True},
           "hero": {"x": 90, "y": 12.5}, "doors": [{"id": 10, "x": 425, "y": 12.5}],
           "traps": [{"name": "ImpulseMine", "x": -220, "y": 12.5}]}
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
    return {frame: obs for _, frame, obs in samples(log) if frame in (581346, 582265, 582300, 582400, 582899)}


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


class UnreachableBoat(AssertionError):
    pass


MAPS = sorted(planner.GEOMETRY_DIR.glob("B_*.json"))


@pytest.mark.parametrize("path", [
    pytest.param(path, id=path.stem, marks=pytest.mark.xfail(
        strict=True, raises=UnreachableBoat, reason="the mapped post-platform boat pad is walled off from both authored starts"
    )) if path.stem == "B_Wrapping01" else pytest.param(path, id=path.stem)
    for path in MAPS
])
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
                                 for f in (planner.LAVA_DASH_FRACTIONS[0], planner.LAVA_DASH_FRACTIONS[-1])]
                    assert grid.lava_dash_clear(leg.takeoff, near, far)
    if missing:
        raise UnreachableBoat((path.stem, missing))


@pytest.mark.parametrize("frame, boat_id, only_crossing, dash_distance", [
    (582265, 520284, False, 300), (582265, 520280, True, 300),
    (582300, 520284, False, 300), (582300, 520280, True, 300),
    (582400, 520280, False, 300), (582400, 520280, True, 300),
    (581346, 515349, False, 300),
    (582300, 520280, True, 225), (582300, 520280, True, 390),
])
def test_live032_boat_choice_with_delayed_frames(
        monkeypatch, recorded_frames, frame, boat_id, only_crossing, dash_distance):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    obs = recorded_frames[frame]
    if planner.load(obs["room"]["name"]) is None:
        pytest.skip("requires locally rebuilt Asphodel maps")
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    hero = obs["hero"]
    if only_crossing:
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
        state["pos"][:] = navigation.LavaView.end(state["pos"], heading, dash_distance)
        state["trail"].append((state["clock"], *state["pos"]))
        dashes.append(tuple(state["pos"]))

    macro.c.tap = tap
    presses = []
    macro.interact = lambda: presses.append(tuple(state["pos"]))
    assert (macro.take_door(budget=20 if only_crossing else 10) or {}).get("id") == boat_id
    assert bool(dashes) == (only_crossing and frame != 582400)
    grid = planner.load(obs["room"]["name"])
    x, y, radius = grid.boat_interactions[boat_id]
    assert all(not any(grid.lava_intervals(pose, pose)) for pose in dashes)
    if frame == 581346:
        assert any(grid.lava_intervals((hero["x"], hero["y"]), (hero["x"], hero["y"])))
    # Model a refused interaction. A second macro call must move to a
    # different dry pose while staying in range of the boat.
    assert (macro.take_door(budget=5) or {}).get("id") == boat_id
    assert math.dist(*presses) >= planner.HERO_RADIUS - 2
    for pose in presses:
        assert math.dist(pose, (x, y)) <= radius
        assert not any(grid.lava_intervals(pose, pose))
    assert not macro.__dict__.get("_geometry_failures")


@pytest.mark.parametrize("width, start_x", [(130, 12.5), (240, 12.5), (160, 7.5)])
def test_macro_executes_the_validated_crossing(monkeypatch, width, start_x):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    grid = island_grid(width)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=(start_x, 12.5), traps=False)
    snapshot = macro._snapshot

    def delayed():
        obs, frame, speed, captured = snapshot()
        obs.update(room={"name": "B_Test", "biome": "Asphodel"},
                   doors=[{"id": 10, "x": 425, "y": 12.5}])
        return obs, frame, speed, captured

    def tap(button, **kwargs):
        assert button == "dash" and state["held"] == "right"
        assert navigation.LavaView({}, grid).dash_clear(tuple(state["pos"]), 1, 300)
        state["pos"][0] += 300
        state["trail"].append((state["clock"], *state["pos"]))
        dashes.append(tuple(state["pos"]))

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    macro.c.tap = tap
    dashes = []
    assert macro._walk_geometry(425, 12.5, 30, 10.0)
    assert math.dist(state["pos"], (425, 12.5)) <= 30
    assert bool(dashes) == (width != 240)


def test_dash_enforces_clearance_along_full_landing_span():
    grid = island_grid(130)
    # The short endpoint is ten units beyond the far bank. A later endpoint
    # lies well inland, but clearance must hold throughout the interval.
    assert not grid.lava_dash_clear((-30, 12.5), (195, 12.5), (390, 12.5))


def test_macro_aborts_an_invalid_launch_at_the_bank(monkeypatch):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    grid = island_grid(160)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=(7.5, 12.5), traps=False)
    snapshot = macro._snapshot

    def with_room():
        obs, frame, speed, captured = snapshot()
        obs.update(room={"name": "B_Test", "biome": "Asphodel"},
                   doors=[{"id": 10, "x": 425, "y": 12.5}])
        return obs, frame, speed, captured

    macro._snapshot = with_room
    macro.obs = lambda: with_room()[0]
    # The live launch validation rejects the crossing after it was planned.
    monkeypatch.setattr(macro, "_lava_dash_movement", lambda *args: None)
    assert not macro._walk_geometry(425, 12.5, 30, 10.0)
    assert state["clock"] < 2.0


def test_wide_lava_channel_has_no_walking_crossing():
    grid = island_grid(260)
    assert grid.plan((12.5, 12.5), (425, 12.5), 30, allow_dash=False,
                     tight=True, lava_crossing=True) is None


def test_walking_crossing_recovers_from_wet_pose_outside_corridor(monkeypatch):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    grid = island_grid(240)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    macro, state = _plate_world(monkeypatch, speed=1, rate=270, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=(90, 45), traps=False)
    snapshot = macro._snapshot

    def delayed():
        obs, frame, speed, captured = snapshot()
        obs.update(room={"name": "B_Test"}, doors=[{"id": 10, "x": 425, "y": 12.5}])
        return obs, frame, speed, captured

    macro._snapshot = delayed
    macro.obs = lambda: delayed()[0]
    macro.walk_to(325, 12.5, radius=15, timeout=2, lava_walk=((12.5, 12.5), 1))
    assert state["pos"][0] < 55


def test_he_holds_the_key_through_a_walking_crossing(monkeypatch):
    """Not a pulse and a settle at a time, which burns him for longer (handoff 424)."""
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    grid = island_grid(140)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)

    def crossing(**options):
        macro, state = _plate_world(monkeypatch, speed=1, rate=305, captures_every=1 / 60,
                                    transport=0.034, plate=(0, 0), start=(12.5, 12.5), traps=False)
        snapshot = macro._snapshot

        def in_room():
            obs, *rest = snapshot()
            return {**obs, "room": {"name": "B_Test"}, "doors": [{"id": 10, "x": 425, "y": 12.5}]}, *rest

        macro._snapshot = in_room
        macro.obs = lambda: in_room()[0]
        assert macro.walk_to(325, 12.5, radius=15, timeout=6, lava_walk=((12.5, 12.5), 1), **options)
        assert all(abs(y - 12.5) < 1 and x < 360 for _, x, y in state["trail"])
        wet = [t for t, x, _ in state["trail"] if grid.lava_clearance((x, 12.5), (x, 12.5), 1) <= 0]
        return wet[-1] - wet[0]

    held = crossing()
    refused = crossing(step_ok=lambda *args: True)  # every step checked by the caller: pulses, as before
    assert refused > 1.5 * held


@pytest.mark.parametrize("mapped_route", [False, True])
def test_unusable_boat_route_leaves_legacy_approach_available(monkeypatch, mapped_route):
    from test_macro_walk_detours import FAKE_WALL, _plate_world

    grid = island_grid()
    grid.boat_interactions[10] = (425, 12.5, 100)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    monkeypatch.setattr(grid, "plan", lambda *args, **kwargs: [] if mapped_route else None)
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), start=(12.5, 12.5), traps=False)
    macro.obs = lambda: {"room": {"name": "B_Test", "depth": 17},
                         "hero": dict(zip(("x", "y"), state["pos"])),
                         "doors": [{"id": 10, "x": 425, "y": 12.5, "lit": True}]}
    monkeypatch.setattr(macro, "_walk_geometry", lambda *args, **kwargs: False)
    walks = []

    def walk(x, y, **kwargs):
        walks.append((x, y))
        state["pos"][:] = x, y
        return True

    macro.walk_to = walk
    macro.interact = lambda: None
    assert (macro.take_door(budget=10) or {}).get("id") == 10
    assert walks == [(425, 12.5)]


def test_lit_barrel_dodge_chooses_dry_alternate_dash(monkeypatch):
    from test_policy_heuristic import scene

    grid = planner.RoomGrid({
        "room": "B_Test", "blocking_polygons": [], "gap_polygons": [],
        "anchors": {10: (425, 12.5)},
        "lava_polygons": [{"id": 1, "vertices": [(240, -1000), (1000, -1000),
                                                (1000, 1000), (240, 1000)]}],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = scene((600, 0))
    obs.update(room={"name": "B_Test", "combat": True}, doors=[{"id": 10, "x": 425, "y": 12.5}],
               traps=[{"name": "BlastCubeFused", "x": 0, "y": 200, "fusing": True}])
    action = HeuristicPolicy().act(obs)
    assert tuple(action[:2]) == (3, DASH)
    sent = navigation.Navigator({}, {}).adjust(action, obs, frame=1, paused=True)
    assert tuple(sent[:2]) == (3, DASH)


def test_walk_clearance_reuses_start_across_headings(monkeypatch):
    grid = island_grid()
    view = navigation.LavaView({}, grid)
    clearance = grid.lava_clearance
    seen = []

    def count(start, end, limit):
        seen.append((start, end))
        return clearance(start, end, limit)

    monkeypatch.setattr(grid, "lava_clearance", count)
    start = (-300, 12.5)
    for heading in (1, 2, 8, 1):
        end = view.end(start, heading, 40)
        assert view.walk_clear(start, end, end)
    assert len(seen) == 4
    assert seen.count((start, start)) == 1


def test_bank_dash_links_reuse_static_launch_checks(monkeypatch):
    grid = island_grid()
    crossings = grid._lava_crossings
    seen = []

    def count(cell, walking):
        seen.append(cell)
        return crossings(cell, walking)

    monkeypatch.setattr(grid, "_lava_crossings", count)
    cell = planner.cell_at(12.5, 12.5)
    links = grid._bank_dash_links(cell)
    assert links and seen
    checked = len(seen)
    assert grid._bank_dash_links(cell) == links
    assert len(seen) == checked


def test_island_target_drift_keeps_crossing_and_drops_old_strike_waypoint(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    crossing = planner.Leg((312.5, 12.5), (12.5, 12.5))
    route = [planner.Leg((-80, 12.5)), crossing, planner.Leg((412.5, 12.5))]
    dry_route = [planner.Leg((600, 12.5))]
    searches = []

    def search(start, target, *args, **kwargs):
        searches.append(target)
        yield route if len(searches) == 1 else dry_route

    monkeypatch.setattr(grid, "combat_search", search)
    start = (-300, 12.5)
    obs = {"room": {"name": "B_Test", "combat": True},
           "hero": {"x": start[0], "y": start[1]},
           "doors": [{"id": 10, "x": 425, "y": 12.5}]}
    enemy = {"id": 1, "x": 500, "y": 12.5}
    approach = navigation.CombatApproach()
    assert approach.move(obs, start, enemy, 150, False, infer_stalls=False, island=True) == 1
    assert approach._legs[-1] == route[-1]

    enemy["x"] = 650
    assert approach.move(obs, start, enemy, 150, False, infer_stalls=False, island=True) == 1
    assert approach._legs[-1] == crossing
    assert searches == [(500, 12.5)]

    obs["hero"].update(x=crossing.point[0], y=crossing.point[1])
    assert approach.move(obs, crossing.point, enemy, 150, False, infer_stalls=False) == 1
    assert searches == [(500, 12.5), (650, 12.5)]
    assert approach._legs[-1] == dry_route[-1]


@pytest.mark.parametrize("pose,enemy_x,slit", [
    ((-300, 12.5), -500, True),  # the enemy came back to the hero's island
    ((312.5, 12.5), 650, False),  # the hero is already across, near-side walks unspent
])
def test_island_target_drift_drops_a_crossing_that_is_no_longer_useful(monkeypatch, pose, enemy_x, slit):
    grid = island_grid(slit=slit)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    crossing = planner.Leg((312.5, 12.5), (12.5, 12.5))
    route = [planner.Leg((-80, 12.5)), crossing, planner.Leg((412.5, 12.5))]
    searches = []

    def search(start, target, *args, **kwargs):
        searches.append((start, target))
        yield route if len(searches) == 1 else [planner.Leg((600, 12.5))]

    monkeypatch.setattr(grid, "combat_search", search)
    start = (-300, 12.5)
    obs = {"room": {"name": "B_Test", "combat": True},
           "hero": {"x": start[0], "y": start[1]},
           "doors": [{"id": 10, "x": 425, "y": 12.5}]}
    enemy = {"id": 1, "x": 500, "y": 12.5}
    approach = navigation.CombatApproach()
    assert approach.move(obs, start, enemy, 150, False, infer_stalls=False, island=True) == 1

    obs["hero"].update(x=pose[0], y=pose[1])
    enemy["x"] = enemy_x
    approach.move(obs, pose, enemy, 150, False, infer_stalls=False, island=True)
    assert crossing not in approach._legs
    assert not approach._island_failures
    assert not approach.no_route


@pytest.mark.parametrize("x", [40, 60, 70, 120])
def test_island_target_drift_finishes_a_crossing_already_under_way(monkeypatch, x):
    """With the real search: on the near bank, then with the centre in the channel."""
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    start = (12.5, 12.5)
    obs = {"room": {"name": "B_Test", "combat": True},
           "hero": {"x": start[0], "y": start[1]},
           "doors": [{"id": 10, "x": 425, "y": 12.5}]}
    enemy = {"id": 1, "x": 500, "y": 12.5}
    approach = navigation.CombatApproach()
    for _ in range(40):
        approach.move(obs, start, enemy, 150, False, infer_stalls=False, island=True)
        if any(leg.takeoff is not None for leg in approach._legs):
            break
    crossing = next(leg for leg in approach._legs if leg.takeoff is not None)

    obs["hero"].update(x=x)
    enemy["x"] = 650
    assert approach.move(obs, (x, 12.5), enemy, 150, False, infer_stalls=False, island=True) is not None
    assert crossing in approach._legs
    assert not approach._island_failures
    assert not approach.no_route
