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

from agent.env import navigation
from agent.env.actions import CAST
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
    """Advance the hero along issued walks; a pulse into mapped terrain leaves him put, and a cast costs a stone."""
    hero = obs["hero"]
    for decision in range(limit):
        position = hero["x"], hero["y"]
        if (math.dist(position, goal) <= ATTACK_REACH
                and grid.attack_clear(planner.transform(position, mirror), planner.transform(goal, mirror))):
            return decision
        obs["elapsed_frames"] = 2
        action = policy.act(obs)
        if int(action[1]) == CAST and hero.get("castAmmo"):
            hero["castAmmo"] -= 1  # as in the game: he cannot cast without end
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


# Round 2 (Antigravity and Grok reviews of 2c60ea0).


def widening(grid, start, target, **options):
    widened = []
    search = grid.combat_search(start, target, 190.0, (), COMBAT_PLAN_EXPANSIONS,
                                on_widen=lambda: widened.append(True), **options)
    legs, slices = run_search(search)
    return legs, slices, widened


@pytest.mark.parametrize("case", ["no goal", "unsnapped start"])
def test_failures_a_wider_box_cannot_fix_end_at_once(monkeypatch, case):
    # A target sealed inside a block has no goal cell, and a start deep inside
    # one has no free entry. Neither runs the A*, so neither widens: the
    # search ends on its first slice and the next decision starts afresh.
    walls = [*ROOM, rectangle(-60, -660, 60, -540) if case == "no goal" else rectangle(-120, -120, 120, 120)]
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": walls, "gap_polygons": []})
    legs, slices, widened = widening(grid, (0.0, 0.0), ENEMY)
    assert legs is None and slices == 0 and not widened


def test_an_exhausted_padded_search_widens(monkeypatch):
    grid, _ = synthetic(monkeypatch)
    legs, slices, widened = widening(grid, (0.0, 0.0), ENEMY)
    assert legs and widened == [True] and slices >= 1


def test_reverse_search_widens_and_follows_the_hero(monkeypatch):
    grid, _ = synthetic(monkeypatch)
    box = grid._search_box(planner.cell_at(0, 0), planner.cell_at(*ENEMY))
    widened = []
    search = grid.combat_search((0.0, 0.0), ENEMY, 190.0, (), COMBAT_PLAN_EXPANSIONS, reverse=True,
                                on_widen=lambda: widened.append(True))
    hero = (0.0, 0.0)
    legs = next(search)
    while legs is planner.SEARCH_PENDING:
        hero = (hero[0] + 5, hero[1])  # the fallback walk keeps moving him
        legs = search.send(hero)
    assert legs and widened == [True]
    cells = [planner.cell_at(*leg.point) for leg in legs]
    assert max(x for x, _ in cells) > box[1]
    assert grid.terrain_step_clear(hero, legs[0].point)  # joined from the latest pose


def test_unstalled_lava_rooms_and_bosses_do_not_widen(monkeypatch):
    # Handoff 180 lets a stalled hero widen in a lava room; see
    # tests/test_lava_room_search.py for that side.
    grid, obs = synthetic(monkeypatch)
    grid.lava_ids = {"lava"}
    legs, _, widened = widening(grid, (0.0, 0.0), ENEMY, widen=False)
    assert legs is None and not widened
    grid.lava_ids = set()
    _, _, widened = widening(grid, (0.0, 0.0), ENEMY, widen=False)
    assert not widened

    seen = []
    original = grid.combat_search

    def spy(*args, **options):
        seen.append(options.get("widen"))
        return original(*args, **options)

    monkeypatch.setattr(grid, "combat_search", spy)
    enemy = obs["enemies"][0]
    for boss in (True, False):
        approach = navigation.CombatApproach()
        approach.move(obs, (0.0, 0.0), dict(enemy, boss=boss), 240, False, infer_stalls=False)
    assert seen == [False, True]
    grid.lava_ids = {"lava"}
    navigation.CombatApproach().move(obs, (0.0, 0.0), obs["enemies"][0], 240, False, infer_stalls=False)
    assert seen == [False, True, False]


def test_widened_search_neither_holds_nor_turns_reverse(monkeypatch):
    # A wall between the old origin and the hero's later pose would turn an
    # ordinary pending search into a reverse one (see test_combat_approach).
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "gap_polygons": [],
                             "blocking_polygons": [*ROOM, rectangle(-60, 40, 200, 60)]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    _, obs = synthetic(monkeypatch)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    calls = []

    def widened_at_once(start, goal, *args, reverse=False, on_widen=None, **_options):
        calls.append(reverse)
        on_widen()
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", widened_at_once)
    approach = navigation.CombatApproach()
    enemy = obs["enemies"][0]
    results = [approach.move(obs, (0.0, 0.0), enemy, 240, False, infer_stalls=False) for _ in range(3)]
    results += [approach.move(obs, (0.0, 120.0), enemy, 240, False, infer_stalls=False) for _ in range(3)]
    assert results == [None] * 6  # no holds: he keeps walking
    assert calls == [False]  # one forward search, never restarted as a reverse one


@pytest.mark.parametrize("budget, walking", [(16, False), (16, True), (384, False), (384, True)])
def test_reverse_flip_after_spent_holds_still_reaches_the_room_wide_route(monkeypatch, budget, walking):
    # Antigravity review of 2c60ea0: with the holds spent, the hero walks
    # while the padded search is pending; once he cannot step back to its
    # origin the search turns reverse. The reverse search must widen too, and
    # (Grok review of 252dd00) resume as a reverse search: the room-wide legs
    # come from it, with no later forward restart, also while he keeps walking.
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "gap_polygons": [],
                             "blocking_polygons": [*ROOM, rectangle(-60, 40, 200, 60)]})
    _, obs = synthetic(monkeypatch)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(navigation, "COMBAT_PLAN_EXPANSIONS", budget)
    reverse = []
    original = grid.combat_search

    def spy(*args, **options):
        reverse.append(options.get("reverse", False))
        return original(*args, **options)

    monkeypatch.setattr(grid, "combat_search", spy)
    approach = navigation.CombatApproach()
    approach._failure_context = None
    enemy = obs["enemies"][0]
    # Spend the holds on the padded forward search (or a quick first one).
    approach.move(obs, (0.0, 0.0), enemy, 240, False, infer_stalls=False)
    approach._search_holds = navigation.MAX_SEARCH_HOLDS
    approach._legs = ()
    hero = (0.0, 120.0)
    for decision in range(2000):
        approach.move(obs, hero, enemy, 240, False, infer_stalls=False)
        if approach._legs:
            break
        if walking:
            hero = (max(hero[0] - 3, -50.0), hero[1])  # the fallback walk west under the divider
    else:
        pytest.fail("no room-wide route after the reverse flip")
    assert reverse == [False, True], reverse
    box = grid._search_box(planner.cell_at(*hero), planner.cell_at(*ENEMY))
    assert max(planner.cell_at(*leg.point)[0] for leg in approach._legs) > box[1]


def test_reverse_room_search_joins_the_pose_it_widened_at(monkeypatch):
    # Antigravity review of 252dd00: the room-wide phase started from the
    # stale origin, so its legs joined (0, 0) on the far side of a divider
    # from the hero and were dropped. It must join from the pose sent when it
    # widened.
    divider = rectangle(140, -250, 160, 200)
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "gap_polygons": [],
                             "blocking_polygons": [*ROOM, divider]})
    widened = []
    # An unbounded slice joins on the room-wide search's first slice, before
    # any later pose could be sent to it.
    search = grid.combat_search((0.0, 0.0), ENEMY, 190.0, (), math.inf, reverse=True,
                                on_widen=lambda: widened.append(True))
    hero = (0.0, 0.0)
    legs = next(search)
    slices = 0
    while legs is planner.SEARCH_PENDING:
        if widened:
            hero = (280.0, -40.0)  # walked round the divider meanwhile
        legs = search.send(hero)
        slices += 1
    assert widened and legs and slices == 1
    assert not grid.terrain_step_clear((0.0, 0.0), hero)
    assert grid.terrain_step_clear(hero, legs[0].point), legs[0]


def test_a_start_with_no_free_entry_does_not_widen(monkeypatch):
    # Antigravity review of 252dd00: a hero inside a SpikeCube buffer, whose
    # 7x7 escape cells are all inside it too, never runs the A*. That is not
    # an exhaustion and must not start a room-wide search.
    grid, obs = synthetic(monkeypatch)
    obs["traps"] = [{"id": 9, "name": "SpikeCube", "x": 0.0, "y": 0.0}]
    zones, _ = planner.combat_zones(obs)
    assert (0.0, 0.0, planner.SPIKE_CUBE_RADIUS) in zones
    widened = []
    legs, slices = run_search(grid.combat_search((0.0, 0.0), ENEMY, 190.0, tuple(zones), COMBAT_PLAN_EXPANSIONS,
                                                 on_widen=lambda: widened.append(True)))
    assert legs is None and slices == 0 and not widened


def test_widened_search_restarts_for_a_new_hazard_outside_the_box(monkeypatch):
    # Review P3: the search context only keeps zones inside the padded box.
    # A room-wide search restarts when a hazard appears anywhere, but not
    # for a zone that only shifts within the match distance.
    grid, obs = synthetic(monkeypatch)
    calls = []

    def widened_at_once(*args, on_widen=None, **_options):
        calls.append(args[3])
        on_widen()
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", widened_at_once)
    approach = navigation.CombatApproach()
    enemy = obs["enemies"][0]
    far = 1300.0, 300.0  # outside the padded box round (0, 0) and the enemy
    obs["traps"] = [{"name": "SpikeTrap", "id": 7, "x": far[0], "y": far[1]}]
    approach.move(obs, (0.0, 0.0), enemy, 240, False, infer_stalls=False)
    obs["traps"][0]["x"] += 20  # the same plate, seen a little apart
    approach.move(obs, (0.0, 0.0), enemy, 240, False, infer_stalls=False)
    assert len(calls) == 1
    obs["traps"].append({"name": "SpikeTrap", "id": 8, "x": 1300.0, "y": -800.0})
    approach.move(obs, (0.0, 0.0), enemy, 240, False, infer_stalls=False)
    assert len(calls) == 2
