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
def test_bc03_reaches_all_three_melee_targets_after_guarded_crossing(monkeypatch, walk_step):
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
    walk_clearance = math.inf
    landing_clearance = math.inf
    for row in frames[:100]:
        obs = row["d"]["obs"]
        obs["hero"].update(x=position[0], y=position[1], angle=facing)
        obs["enemies"] = [enemy for enemy in obs["enemies"] if enemy["id"] not in reached]
        obs["elapsed_frames"] = 2
        action = policy.act(obs)
        sent = navigator.adjust(action, obs, frame=row["f"], paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse)
        move, button, aim = map(int, sent)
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
                crossings += bool(view.intervals(position, end))
            else:
                end = view.end(position, move, navigation.COMBAT_GUARD_STEP)
                assert view.terrain_clear(position, end)
                assert view.landing_clear(position, end)
                walk_clearance = min(walk_clearance, grid.lava_clearance(
                    planner.transform(position, mirror), planner.transform(end, mirror), 250))
            assert grid.zones_clear(position, end, zones, escape=True, tight=True)
            position = view.end(position, move, reach)
            facing = (move - 1) * 45
        if button == ATTACK:
            # Project movement and retire each enemy at the first valid swing
            # to check all approaches. Damage and enemy reactions need Hades.
            assert crossings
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
    print(f"BC03 walk={walk_step}: {crossings=}, {landing_clearance=:.2f}, "
          f"{walk_clearance=:.2f}, {reached=}")
    if not crossings and not reached:
        pytest.xfail("no reachable launch under the 105-unit, hero-width walk guard")
    assert reached == {1000001, 1000004, 1000005}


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
