"""Offline regression for the session 059 Asphodel bank stall."""
import json
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, DASH, aim_sector
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy
from test_asphodel_crossings import island_grid
from test_bc05_combat_approach import island_observation, spread_shot


def test_island_search_survives_target_crossing_grid_cells(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    searches = []

    def sliced_search(start, target, *args, **kwargs):
        searches.append(target)
        yield planner.SEARCH_PENDING
        yield planner.SEARCH_PENDING
        yield None

    monkeypatch.setattr(grid, "combat_search", sliced_search)
    enemy = spread_shot(1, 425)
    obs = island_observation(-100, [enemy], cast_ammo=0)
    approach = navigation.CombatApproach()

    def move():
        return approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True)

    assert move() == 0
    enemy["x"] += planner.CELL
    assert move() == 0
    enemy["x"] += planner.CELL
    assert move() is None and approach.no_route
    assert searches == [(425, 12.5)]


@pytest.mark.parametrize("walk_step", [50, 35])
def test_bc03_crosses_or_defers_the_bank_approach(monkeypatch, walk_step):
    monkeypatch.setattr(navigation, "COMBAT_WALK_STEP", walk_step)
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat03", runtime / "geometry")
    trace = runtime / "analysis" / "bc03-059-obs.jsonl"
    if grid is None or not trace.is_file():
        pytest.skip("requires the session 059 observations and B_Combat03 geometry")
    with trace.open() as log:
        frames = [row for line in log if 138755 <= (row := json.loads(line))["f"] <= 139255][::2]
    monkeypatch.setattr(planner, "load", lambda room: grid)

    initial = frames[0]["d"]["obs"]
    start = initial["hero"]["x"], initial["hero"]["y"]
    assert start == (3433, 7402.4) and initial["hud"] is False
    aligned, mirror = grid.alignment(initial["doors"], breakables=initial["breakables"])
    assert aligned and mirror is not None
    view = navigation.LavaView(initial, grid, mirror)
    assert all(view.intervals(start, (e["x"], e["y"])) for e in initial["enemies"])

    policy = UnstickPolicy(HeuristicPolicy())
    navigator = navigation.Navigator({}, {})
    position, facing = start, initial["hero"]["angle"]
    reached = set()
    crossings = 0
    first_crossing = None
    deferred = {}
    walked_after_deferral = 0
    walk_clearance = math.inf
    landing_clearance = math.inf
    for step, row in enumerate(frames[:100], start=1):
        obs = row["d"]["obs"]
        obs["hero"].update(x=position[0], y=position[1], angle=facing)
        obs["enemies"] = [enemy for enemy in obs["enemies"] if enemy["id"] not in reached]
        obs["elapsed_frames"] = 2
        action = policy.act(obs)
        sent = navigator.adjust(action, obs, frame=row["f"], paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse)
        move, button, aim = map(int, sent)
        for enemy_key in policy.base._combat_approach._island_failures:
            deferred.setdefault(enemy_key[0], step)
        walked_after_deferral += bool(deferred and move and button != DASH)
        policy.note_applied_movement(move)
        if action[1] != button:
            policy.note_applied_button(button)

        zones, _ = planner.combat_zones(obs)
        if move:
            reach = navigation.COMBAT_WALK_STEP
            if button == DASH:
                reach = planner.LAVA_DASH_DISTANCE
                near, end = view.landing_span(position, move, reach)
                landing_clearance = min(landing_clearance, grid.lava_clearance(
                    planner.transform(near, mirror), planner.transform(end, mirror), 250))
                assert view.dash_clear(position, move, reach)
                if view.intervals(position, end):
                    crossings += 1
                    first_crossing = first_crossing or step
            else:
                end = view.end(position, move, navigation.COMBAT_GUARD_STEP)
                assert view.terrain_clear(position, end)
                assert view.walk_clear(position, view.end(position, move, reach), end)
                walk_clearance = min(walk_clearance, grid.lava_clearance(
                    planner.transform(position, mirror), planner.transform(end, mirror), 250))
            assert grid.zones_clear(position, end, zones, escape=True, tight=True)
            position = view.end(position, move, reach)
            facing = (move - 1) * 45
        if button == ATTACK:
            # Project movement and retire each enemy at the first valid swing
            # to check all approaches. Damage and enemy reactions need Hades.
            candidates = []
            for enemy in obs["enemies"]:
                target = enemy["x"], enemy["y"]
                distance = math.dist(position, target)
                if (distance <= policy.base.config.attack_range
                        and aim == aim_sector(math.atan2(position[1] - target[1], target[0] - position[0]))
                        and grid.attack_clear(planner.transform(position, mirror),
                                              planner.transform(target, mirror))):
                    candidates.append((distance, enemy["id"]))
            assert candidates
            reached.add(min(candidates)[1])
            if reached == {1000001, 1000004, 1000005}:
                break
    assert math.isfinite(walk_clearance)
    print(f"BC03 walk={walk_step}: {first_crossing=}, {crossings=}, {deferred=}, "
          f"{walked_after_deferral=}, {position=}, {landing_clearance=:.2f}, "
          f"{walk_clearance=:.2f}, {reached=}")
    assert min([*deferred.values(), first_crossing or math.inf]) <= 60
    if not crossings and len(reached) < 3:
        assert set(deferred) | reached == {1000001, 1000004, 1000005}
        assert walked_after_deferral > 0
        assert math.dist(start, position) >= navigation.ISLAND_RETRY_DISTANCE


def test_island_failure_uses_latest_observed_poses(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    searches = []

    def pending(start, target, *args, **kwargs):
        searches.append((start, target))
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    hero = -100, 12.5
    enemy = spread_shot(1, 425)
    obs = island_observation(hero[0], [enemy], cast_ammo=0)
    approach = navigation.CombatApproach()

    def move():
        obs["hero"]["x"] = hero[0]
        return approach.move(obs, hero, enemy, 240, False, infer_stalls=False, island=True)

    assert move() == 0
    for _ in range(navigation.MAX_ISLAND_SEARCH_HOLDS - 1):
        assert move() == 0
    hero = -110, 12.5
    enemy["x"] += navigation.ISLAND_RETRY_DISTANCE - 1
    assert move() is None and approach.no_route
    assert approach._island_failures[(1, "SpreadShotUnit")][:2] == (hero, (enemy["x"], enemy["y"]))
    enemy["x"] += 1
    assert move() is None and approach.no_route
    assert len(searches) == 1


def test_short_dash_advances_the_crossed_leg_at_observed_landing(monkeypatch):
    grid = island_grid(width=60)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    planned_crossing = planner.Leg((312.5, 12.5), (12.5, 12.5))
    monkeypatch.setattr(grid, "combat_search", lambda *args, **kwargs: iter(
        [[planned_crossing, planner.Leg((412.5, 12.5))]]))
    enemy = spread_shot(1, 625)
    obs = island_observation(-80, [enemy], cast_ammo=0)
    approach = navigation.CombatApproach()

    def move():
        return approach.move(obs, (obs["hero"]["x"], 12.5), enemy, 240, False,
                             infer_stalls=False, island=True)

    assert move() == (1, DASH)
    assert move() == (1, DASH)  # The launch command alone does not consume the leg.
    obs["hero"]["x"] = 145
    assert move() == 1
    assert planned_crossing not in approach._legs


def test_bank_search_can_take_more_than_eight_short_pulses():
    def safe_steps(point):
        # Model a corridor where only the forward sector is clear.
        yield (point[0] + 35, point[1]), 0

    assert navigation.CombatApproach._bank_pulse(
        (-175, 0), (0, 0), 35, 210, safe_steps, lambda point: point[0] >= 175) == 1


@pytest.mark.parametrize("stride", [35, 25, 20])
def test_bank_search_explores_a_two_dimensional_bank_at_short_strides(stride):
    def safe_steps(point):
        for sector in range(8):
            end = navigation.LavaView.end(point, sector + 1, stride)
            if end[0] <= 105:
                yield end, sector

    assert navigation.CombatApproach._bank_pulse(
        (-175, 0), (0, 0), stride, 210, safe_steps,
        lambda point: math.dist(point, (0, 175)) <= 25) is not None


def test_dry_walk_inside_clearance_margin_can_retreat_but_not_approach():
    grid = planner.RoomGrid({
        "blocking_polygons": [],
        "gap_polygons": [],
        "lava_polygons": [{"id": 1, "vertices": [(0, -500), (120, -500), (120, 500), (0, 500)]}],
    })
    view = navigation.LavaView({}, grid)
    assert view.walk_clear((-5, 0), (-55, 0), (-110, 0))
    assert not view.walk_clear((-5, 0), (-5, 50), (-5, 105))
    assert not view.walk_clear((-60, 0), (-10, 0), (45, 0))
    assert not view.walk_clear((-9, 0), (-9, 50), (-9, 105))
    assert view.walk_clear((-10, 0), (-10, 50), (-10, 105))


def test_bank_defers_despite_movement_without_a_launch(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    crossing = planner.Leg((312.5, 12.5), (12.5, 12.5))
    searches = []

    def search(*args, **kwargs):
        searches.append(args)
        yield [crossing]

    monkeypatch.setattr(grid, "combat_search", search)
    monkeypatch.setattr(navigation.LavaView, "dash_clear", lambda *args: False)
    monkeypatch.setattr(navigation.CombatApproach, "_bank_pulse", staticmethod(lambda *args: None))
    monkeypatch.setattr(navigation, "MAX_BANK_APPROACH_DECISIONS", 4)
    enemy = spread_shot(1, 425)
    obs = island_observation(-100, [enemy], cast_ammo=0)
    approach = navigation.CombatApproach()

    def move(i):
        # Drift beyond the old trail tolerance on every observation.
        position = -100, 12.5 + 11 * i
        return approach.move(obs, position, enemy, 240, False, infer_stalls=False, island=True)

    for i in range(4):
        assert move(i) in range(1, 9)
    assert move(4) is None and approach.no_route
    approach.interrupt()
    assert move(5) is None and approach.no_route
    assert len(searches) == 1


def test_recorded_bc03_replay_bounds_search_holds_and_idle(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat03", runtime / "geometry")
    trace = runtime / "analysis" / "bc03-059-obs.jsonl"
    inputs = runtime.parent / "runs" / "20261205T095423Z-heuristic-live059" / "inputs.jsonl"
    if grid is None or not trace.is_file() or not inputs.is_file():
        pytest.skip("requires session 059 observations, input log and B_Combat03 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    with trace.open() as log:
        observations = {row["f"]: row["d"]["obs"] for line in log if (row := json.loads(line))}
    with inputs.open() as log:
        frames = [row["frame"] for line in log if (row := json.loads(line)).get("event") == "action"
                  and row["frame"] in observations]
    assert len(frames) == 1800

    holds = 0
    original = navigation.CombatApproach.move

    def count_holds(self, *args, **kwargs):
        nonlocal holds
        result = original(self, *args, **kwargs)
        holds += kwargs.get("island", False) and result == 0
        return result

    monkeypatch.setattr(navigation.CombatApproach, "move", count_holds)
    policy = UnstickPolicy(HeuristicPolicy())
    navigator = navigation.Navigator({}, {})
    idle = 0
    for frame in frames:
        obs = observations[frame]
        action = policy.act(obs)
        sent = navigator.adjust(action, obs, frame=frame, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse)
        move, button, _ = map(int, sent)
        policy.note_applied_movement(move)
        if action[1] != button:
            policy.note_applied_button(button)
        idle += move == button == 0
    print(f"Recorded BC03: {holds} holds and {idle} idle of {len(frames)} decisions")
    assert holds < 180 and idle < 180
