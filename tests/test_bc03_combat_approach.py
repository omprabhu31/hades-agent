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


def test_bc03_reaches_all_three_melee_targets_after_guarded_crossing(monkeypatch):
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
                _, end = view.landing_span(position, move, reach)
                assert view.dash_clear(position, move, reach)
                crossings += bool(view.intervals(position, end))
            else:
                end = view.end(position, move, navigation.COMBAT_GUARD_STEP)
                assert view.terrain_clear(position, end)
                assert not view.intervals(position, end)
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
    assert reached == {1000001, 1000004, 1000005}
