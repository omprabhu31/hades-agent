"""Offline regression for the session 059 Asphodel bank stall."""
from copy import deepcopy
import json
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, CAST, DASH, aim_sector
from agent.macro import planner
from agent.env.combat import bank_pulse_reach
from agent.policy import HeuristicPolicy, UnstickPolicy, heuristic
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

    assert move() == 1
    enemy["x"] += planner.CELL
    assert move() == 1
    enemy["x"] += planner.CELL
    assert move() is None and approach.no_route
    assert searches == [(425, 12.5)]


def test_new_hazard_on_hero_takes_precedence_over_pending_approach(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(grid, "combat_search", lambda *args, **kwargs: iter([planner.SEARCH_PENDING]))
    hero = -100, 12.5
    enemy = spread_shot(1, 425)
    obs = island_observation(hero[0], [enemy])
    approach = navigation.CombatApproach()

    assert approach.move(obs, hero, enemy, 240, False, infer_stalls=False, island=True) == 1
    obs["breakables"] = [{"id": 3, "name": "BlastCubeFused", "fusing": True, "x": -50, "y": hero[1]}]
    movement = approach.move(obs, hero, enemy, 240, False, infer_stalls=False, island=True)
    assert movement in range(1, 9) and navigation.LavaView.end(hero, movement, 50)[0] < hero[0]


@pytest.fixture
def live068_bank(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat03", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat03 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Combat03", "depth": 17, "combat": True},
        "hero": {"x": 3348, "y": 7362, "angle": 206.6, "castAmmo": 3},
        "hud": True,
        "doors": [{"id": 520276, "x": 4897.9, "y": 6230.6},
                  {"id": 520280, "x": 5427.2, "y": 6478}],
        "breakables": [{"id": 430005, "name": "BlastCubeFused", "x": 3418.5, "y": 7507.9}],
        "enemies": [
            {"id": i, "name": "BloodlessNaked", "x": x, "y": y, "hpFrac": 1.0}
            for i, x, y in ((2, 5669, 7418), (4, 5280, 6933), (5, 4256, 6840))
        ],
        "elapsed_frames": 4,
    }
    aligned, mirror = grid.alignment(obs["doors"], breakables=obs["breakables"])
    assert aligned and mirror is not None
    return obs, grid, navigation.LavaView(obs, grid, mirror)


@pytest.mark.parametrize("stride", [20, 25, 35, 50])
def test_live068_approach_crosses_from_the_stuck_pose(live068_bank, stride):
    obs, grid, view = live068_bank
    guard = bank_pulse_reach(1.0)
    policy = UnstickPolicy(HeuristicPolicy())
    policy.configure_bank_pulses(guard)
    navigator = navigation.Navigator({}, {})
    hero = obs["hero"]
    hero["hp"] = 100  # a wet landing (277) needs to know that he can afford it
    crossing = None
    swings = {}
    for step in range(1, 221):
        start = hero["x"], hero["y"]
        action = policy.act(obs)
        bank_guard = guard if policy.short_bank_pulse else None
        sent = navigator.adjust(action, obs, frame=4 * step, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse, bank_guard=bank_guard,
                                wading=policy.wading)
        movement, button, aim = map(int, sent)
        policy.note_applied_movement(movement)
        if action[1] != button:
            policy.note_applied_button(button)
        if movement and button == DASH:
            wet = not view.dash_clear(start, movement, planner.LAVA_DASH_DISTANCE)
            # A dash that may end short of the bank is only ever the policy's own choice (handoff 277).
            assert not wet or movement == policy.wading and view.wade_clear(
                start, movement, planner.LAVA_DASH_DISTANCE)
            end = view.end(start, movement, planner.LAVA_DASH_DISTANCE)
            if crossing is None and view.intervals(start, end):
                assert start[0] > 3360 and step <= 20
                assert wet or policy.base._combat_approach._legs[0].takeoff is not None
                crossing = step
        elif movement:
            reach = bank_guard or navigation.COMBAT_GUARD_STEP
            end = view.end(start, movement, min(stride, reach))
            guarded = view.end(start, movement, reach)
            assert view.terrain_clear(start, guarded)
            assert view.walk_clear(start, end, guarded)
        else:
            end = start
        if movement:
            hero.update(x=end[0], y=end[1], angle=(movement - 1) * 45)
        if step == 2:
            assert hero["x"] > 3360
        if button == CAST:
            # Spend the ammo without assuming that the shot hits.
            hero["castAmmo"] -= 1
        if button == ATTACK:
            for enemy in obs["enemies"]:
                target = enemy["x"], enemy["y"]
                if (math.dist(end, target) <= policy.base.config.attack_range
                        and aim == aim_sector(math.atan2(end[1] - target[1], target[0] - end[0]))
                        and grid.attack_clear(planner.transform(end, view.mirror),
                                              planner.transform(target, view.mirror))):
                    # Retire the enemy on the first geometrically valid swing.
                    # Damage and enemy reactions are outside the projection.
                    swings[enemy["id"]] = step
                    obs["enemies"].remove(enemy)
                    break
            if not obs["enemies"]:
                break
    print(f"live068 stride {stride}: crossed at decision {crossing}, valid swings {swings}")
    assert crossing is not None and set(swings) == {2, 4, 5}


def test_live068_drifting_targets_share_a_visit_budget(live068_bank, monkeypatch):
    obs, grid, _ = live068_bank
    monkeypatch.setattr(navigation, "MAX_ISLAND_SEARCH_SLICES", 3)
    searched = []

    def pending(start, target, *args, **kwargs):
        searched.append(target)
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    approach = navigation.CombatApproach()
    start = obs["hero"]["x"], obs["hero"]["y"]
    for turn in range(20):
        for target in obs["enemies"]:
            target["x"] += 170 if turn % 2 == 0 else -170
            result = approach.move(obs, start, target, 220, False, infer_stalls=False,
                                   island=True, bank_guard=bank_pulse_reach(1.0))
            if turn < 3:
                assert result in range(1, 9)
            else:
                assert result is None and approach.no_route
    assert len(searched) == 9

    approach = approach.fresh_attempt()
    assert approach.move(obs, start, obs["enemies"][0], 220, False,
                         infer_stalls=False, island=True) is None
    assert approach.no_route and len(searched) == 9

    obs["room"]["depth"] += 1
    assert approach.move(obs, start, obs["enemies"][0], 220, False, infer_stalls=False,
                         island=True, bank_guard=bank_pulse_reach(1.0)) in range(1, 9)
    assert len(searched) == 10


def test_live068_stall_slices_escalation_and_changes_target_after_failure(live068_bank, monkeypatch):
    obs, grid, _ = live068_bank
    monkeypatch.setattr(navigation, "MAX_ISLAND_SEARCH_SLICES", 0)
    search = grid.combat_search
    pop = planner.heappop
    searches = []
    expansions = 0

    def recorded_search(start, target, radius, zones, budget, **options):
        searches.append((target, budget))
        if len(searches) == 1:
            # A longer search still gives its result a full window to move.
            for _ in range(navigation.ISLAND_STALL_DECISIONS + 1):
                yield planner.SEARCH_PENDING
        yield from search(start, target, radius, zones, budget, **options)

    def counted_pop(queue):
        nonlocal expansions
        expansions += 1
        return pop(queue)

    monkeypatch.setattr(grid, "combat_search", recorded_search)
    monkeypatch.setattr(planner, "heappop", counted_pop)
    policy = UnstickPolicy(HeuristicPolicy())
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    budget = navigation.ISLAND_ESCALATION_EXPANSIONS
    holds = 0
    followed = set()
    approach = policy.base._combat_approach
    for _ in range(300):
        expansions = 0
        policy._escape, policy._escape_move = 1, 1
        action = policy.act(obs)  # Positions stay fixed despite the policy's walk requests.
        assert expansions <= budget
        if approach.escalation_holding:
            holds += 1
            assert tuple(action[:2]) == (0, 0)
            assert policy.base._island_idle_decisions == 0
        elif action[0] and approach._legs:
            followed.add(approach._route_key[1][0])
    assert holds > 1 and len(followed) >= 2
    # Each target gets a second search, round the slot he stood before (422).
    assert [target for target, _ in searches[::2]] == [target for target, _ in searches[1::2]]
    assert len(searches) == 6
    assert len({target for target, _ in searches}) == 3
    assert {slice_budget for _, slice_budget in searches} == {budget}


def test_live068_hazard_defers_escalation_without_resetting_idle_count(live068_bank, monkeypatch):
    obs, grid, _ = live068_bank
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._island_idle_decisions = navigation.ISLAND_STALL_DECISIONS
    combat_zones = planner.combat_zones
    hero = obs["hero"]
    monkeypatch.setattr(planner, "combat_zones", lambda obs: ([], [(hero["x"], hero["y"], 100)]))
    monkeypatch.setattr(grid, "combat_search", lambda *a, **kw: iter([planner.SEARCH_PENDING]))

    policy.act(obs)
    assert not policy._combat_approach.escalation_started
    assert policy._island_idle_decisions >= navigation.ISLAND_STALL_DECISIONS

    monkeypatch.setattr(planner, "combat_zones", combat_zones)
    action = policy.act(obs)
    assert policy._combat_approach.escalation_started
    assert policy._island_idle_decisions == 0
    assert tuple(action[:2]) == (0, 0)


def test_live068_fuse_invalidates_route_until_it_clears(live068_bank):
    obs, _, view = live068_bank
    hero = obs["hero"]["x"], obs["hero"]["y"]
    enemy = obs["enemies"][0]
    obs["enemies"] = [enemy]
    approach = navigation.CombatApproach()
    guard = bank_pulse_reach(1.0)

    def move(approach, position=hero, *, replan=False):
        return approach.move(obs, position, enemy, 220, False, infer_stalls=False,
                             cast_range=850, island=True, bank_guard=guard, replan=replan)

    move(approach, replan=True)
    while approach.escalation_holding:
        movement = move(approach)
    assert movement in range(1, 9) and len(approach._legs) == 4
    x, y = planner.transform(approach._legs[-1].point, view.mirror)
    obs["breakables"].append({"name": "BlastCubeFused", "fusing": True, "x": x, "y": y})

    move(approach)
    assert approach._escalation is None
    retry = approach.fresh_attempt()
    obs["breakables"].pop()
    for candidate in (approach, retry):
        position = hero
        for _ in range(32):
            movement = move(candidate, position)
            assert not candidate.no_route
            if isinstance(movement, tuple):
                direction, button = movement
                assert button == DASH and view.dash_clear(position, direction, planner.LAVA_DASH_DISTANCE)
                assert view.intervals(position, view.end(position, direction, planner.LAVA_DASH_DISTANCE))
                break
            if movement:
                candidate.record_move(position, movement)
                position = view.end(position, movement, 35)
        else:
            pytest.fail("the recovered route did not reach the crossing")


@pytest.mark.parametrize("change", ["cast_ammo", "target_drift"])
def test_live068_replans_when_strike_endpoint_becomes_invalid(live068_bank, change):
    obs, _, view = live068_bank
    hero = obs["hero"]["x"], obs["hero"]["y"]
    enemy = obs["enemies"][-1]
    approach = navigation.CombatApproach()

    def move(*, replan=False):
        target = enemy["x"], enemy["y"]
        cast_range = 850 if obs["hero"]["castAmmo"] else 0
        return approach.move(obs, hero, enemy, 220, False, infer_stalls=False,
                             cast_range=cast_range,
                             cast_ok=(lambda point: math.dist(point, target) <= cast_range) if cast_range else None,
                             island=True, bank_guard=bank_pulse_reach(1.0), replan=replan)

    move(replan=True)
    while approach.escalation_holding:
        move()
    previous = planner.transform(approach._legs[-1].point, view.mirror)
    if change == "cast_ammo":
        obs["hero"]["castAmmo"] = 0
    else:
        # Move just beyond the old cast endpoint's reach.
        target = enemy["x"], enemy["y"]
        dx, dy = target[0] - previous[0], target[1] - previous[1]
        distance = math.hypot(dx, dy)
        enemy.update(x=previous[0] + dx * 851 / distance, y=previous[1] + dy * 851 / distance)
        assert math.dist(target, (enemy["x"], enemy["y"])) < navigation.ISLAND_RETRY_DISTANCE

    for _ in range(navigation.MAX_ISLAND_SEARCH_SLICES):
        movement = move()
        assert not approach.no_route
        assert approach._escalation is None
        if approach._legs:
            break
    assert movement in range(1, 9) and approach.following(enemy)
    assert planner.transform(approach._legs[-1].point, view.mirror) != previous


def test_live068_escalation_exhaustion_is_capped_until_a_fuse_clears(live068_bank, monkeypatch):
    obs, grid, _ = live068_bank
    hero = obs["hero"]["x"], obs["hero"]["y"]
    enemy = obs["enemies"][-1]
    obs["breakables"].append({"name": "BlastCubeFused", "fusing": True, "x": 4103, "y": 6862})
    combat_search = grid.combat_search
    searches = []
    monkeypatch.setattr(navigation, "MAX_ISLAND_ESCALATION_SLICES", 3)

    def search(start, target, radius, zones, budget, **options):
        searches.append(zones)
        if len(searches) == 1:
            while True:
                yield planner.SEARCH_PENDING
        else:
            yield from combat_search(start, target, radius, zones, budget, **options)

    monkeypatch.setattr(grid, "combat_search", search)
    approach = navigation.CombatApproach()

    def move(approach, *, replan):
        return approach.move(obs, hero, enemy, 220, False, infer_stalls=False, island=True,
                             bank_guard=bank_pulse_reach(1.0), replan=replan)

    assert move(approach, replan=True) == 0
    assert move(approach, replan=False) == 0
    for _ in range(10):
        assert move(approach, replan=True) is None and approach.no_route
    retry = approach.fresh_attempt()
    assert move(retry, replan=True) is None and retry.no_route
    assert len(searches) == 1

    obs["breakables"].pop()
    for candidate in (approach, retry):
        for _ in range(navigation.MAX_ISLAND_SEARCH_SLICES):
            movement = move(candidate, replan=False)
            assert not candidate.no_route
            if candidate._legs:
                break
        assert movement in range(1, 9) and candidate.following(enemy)
    assert len(searches) == 3


@pytest.mark.parametrize("walk_step", [50, 35, 25, 20])
def test_bc03_movement_projection_crosses_the_bank_without_stalling(monkeypatch, walk_step):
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
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    navigator = navigation.Navigator({}, {})
    position, facing = start, initial["hero"]["angle"]
    reached = set()
    crossings = 0
    first_crossing = None
    walk_clearance = math.inf
    landing_clearance = math.inf
    idle = idle_run = longest_idle = 0
    for step in range(1, 301):
        row = frames[min(step - 1, len(frames) - 1)]
        obs = deepcopy(row["d"]["obs"])
        obs["hero"].update(x=position[0], y=position[1], angle=facing)
        obs["enemies"] = [enemy for enemy in obs["enemies"] if enemy["id"] not in reached]
        obs["elapsed_frames"] = 2
        action = policy.act(obs)
        bank_guard = policy.base.bank_pulse_guard if policy.short_bank_pulse else None
        sent = navigator.adjust(action, obs, frame=frames[0]["f"] + 2 * step, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse, bank_guard=bank_guard)
        move, button, aim = map(int, sent)
        idle += move == button == 0
        idle_run = idle_run + 1 if move == button == 0 else 0
        longest_idle = max(longest_idle, idle_run)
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
                if bank_guard is not None:
                    reach = min(reach, bank_guard)
                end = view.end(position, move, bank_guard or navigation.COMBAT_GUARD_STEP)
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
    print(f"BC03 walk={walk_step}: {first_crossing=}, {crossings=}, {landing_clearance=:.2f}, "
          f"{walk_clearance=:.2f}, {reached=}, {step=}, {idle=}, {longest_idle=}")
    assert idle / step < 0.10 and longest_idle <= 10
    assert first_crossing is not None and first_crossing <= 60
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

    assert move() == 1
    for _ in range(navigation.MAX_ISLAND_SEARCH_SLICES - 1):
        assert move() == 1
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


def test_mapped_takeoff_does_not_merge_visible_lava_intervals(monkeypatch):
    grid = island_grid(width=60)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    crossing = planner.Leg((312.5, 12.5), (12.5, 12.5))
    monkeypatch.setattr(grid, "combat_search", lambda *args, **kwargs: iter(
        [[crossing, planner.Leg((412.5, 12.5))]]))
    start = -80, 12.5
    near = navigation.LavaView.end(start, 1, planner.LAVA_DASH_DISTANCE * planner.LAVA_DASH_FRACTIONS[0])
    intervals = navigation.LavaView.intervals
    checks = []

    def count(self, a, b, **kwargs):
        if (a, b) == (start, near):
            checks.append(kwargs)
        return intervals(self, a, b, **kwargs)

    monkeypatch.setattr(navigation.LavaView, "intervals", count)
    enemy = spread_shot(1, 625)
    obs = island_observation(start[0], [enemy], cast_ammo=0)
    approach = navigation.CombatApproach()
    assert approach.move(obs, start, enemy, 240, False, infer_stalls=False, island=True) == (1, DASH)
    assert checks == []


def test_a_takeoff_over_lava_the_map_does_not_show_still_counts(monkeypatch):
    # No mapped lava ahead of him: the visible lava alone makes the dash a crossing (review of 323).
    grid = island_grid(width=60)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    crossing = planner.Leg((312.5, 12.5), (12.5, 12.5))
    monkeypatch.setattr(grid, "combat_search", lambda *args, **kwargs: iter(
        [[crossing, planner.Leg((412.5, 12.5))]]))
    start = -80, 12.5
    near = navigation.LavaView.end(start, 1, planner.LAVA_DASH_DISTANCE * planner.LAVA_DASH_FRACTIONS[0])
    mapped, intervals, live = grid.lava_intervals, navigation.LavaView.intervals, []
    monkeypatch.setattr(grid, "lava_intervals", lambda a, b: iter(()) if (a, b) == (start, near) else mapped(a, b))

    def visible(self, a, b, **kwargs):
        if (a, b) == (start, near) and kwargs == {"live_only": True}:
            live.append((a, b))
            return [(0.4, 0.6)]
        return intervals(self, a, b, **kwargs)

    monkeypatch.setattr(navigation.LavaView, "intervals", visible)
    enemy = spread_shot(1, 625)
    obs = island_observation(start[0], [enemy], cast_ammo=0)
    assert navigation.CombatApproach().move(
        obs, start, enemy, 240, False, infer_stalls=False, island=True) == (1, DASH)
    assert live


def test_bank_search_can_take_more_than_eight_short_pulses():
    def safe_steps(point):
        # Model a corridor where only the forward sector is clear.
        yield (point[0] + 35, point[1]), 0

    assert navigation.CombatApproach._bank_pulse(
        (-175, 0), (0, 0), 35, 210, safe_steps, lambda point: point[0] >= 175) == (1, False)


def test_bank_search_skips_known_rejects_before_queueing(monkeypatch):
    pushed = []
    push = navigation.heapq.heappush

    def count(queue, entry):
        pushed.append(entry)
        push(queue, entry)

    def steps(point):
        assert point == (0, 0)
        yield (-100, 0), 4  # Outside the launch disk.
        yield (1, 0), 0  # Already in the starting bucket.
        yield (20, 0), 1, lambda: False
        yield (21, 0), 2, lambda: True  # Same bucket, reached on a safe edge.

    monkeypatch.setattr(navigation.heapq, "heappush", count)
    assert navigation.CombatApproach._bank_pulse(
        (0, 0), (20, 0), 20, 30, steps, lambda point: True) == (3, False)
    assert len(pushed) == 2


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
    assert view.walk_clear((-9.9999999, 0), (-10, 0), (-11, 0))
    assert not view.walk_clear((-0.0000001, 0), (0.0000001, 0), (1, 0))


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


@pytest.mark.parametrize("timed_pulses", [False, True])
def test_recorded_bc03_replay_bounds_search_holds_and_idle(monkeypatch, timed_pulses):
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
    guard = bank_pulse_reach(1.0) if timed_pulses else None
    policy.configure_bank_pulses(guard)
    navigator = navigation.Navigator({}, {})
    idle = 0
    for frame in frames:
        obs = observations[frame]
        action = policy.act(obs)
        sent = navigator.adjust(action, obs, frame=frame, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse,
                                bank_guard=policy.bank_pulse_guard if policy.short_bank_pulse else None)
        move, button, _ = map(int, sent)
        policy.note_applied_movement(move)
        if action[1] != button:
            policy.note_applied_button(button)
        idle += move == button == 0
    print(f"Recorded BC03 ({timed_pulses=}): {holds} holds and {idle} idle of {len(frames)} decisions")
    assert holds < 180 and idle < 180


def test_four_unreachable_enemies_do_not_pull_the_hero_back_to_the_bank(monkeypatch):
    grid = island_grid(width=450)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemies = [spread_shot(i, x, y) for i, (x, y) in enumerate(
        [(630, -5), (640, 10), (650, 25), (660, 40)], start=1)]
    obs = island_observation(-200, enemies, cast_ammo=0)
    policy = HeuristicPolicy()
    view = navigation.LavaView(obs, grid)
    positions = []
    for _ in range(45):
        hero = obs["hero"]
        start = hero["x"], hero["y"]
        move, button, _ = map(int, policy.act(obs))
        if move:
            assert button != DASH
            end = view.end(start, move, navigation.COMBAT_WALK_STEP)
            assert view.walk_clear(start, end, view.end(start, move, navigation.COMBAT_GUARD_STEP))
            rejected = policy._lava_failed_target
            if rejected is not None:
                assert math.dist(end, rejected) >= math.dist(start, rejected)
            hero.update(x=end[0], y=end[1], angle=(move - 1) * 45)
        positions.append((hero["x"], hero["y"]))

    # The old controller repeatedly returned to x=-10.6 and x=-155.3.
    assert max(x for x, _ in positions) <= -200
    assert min(x for x, _ in positions) < -500
    assert len({(round(x), round(y)) for x, y in positions}) > 20


def test_escalation_failure_survives_a_drifting_zone_but_not_a_cleared_one():
    approach = navigation.CombatApproach()
    enemy = {"id": 7, "name": "BloodlessNaked"}
    fuse, other = (100.0, 200.0, 55.0), (400.0, 200.0, 55.0)
    approach._failed_escalations[(7, "BloodlessNaked")] = [((0.0, 0.0), frozenset({fuse, other}))]
    drifted = frozenset({fuse, (400.01, 200.0, 55.0)})
    assert approach.escalation_failed_at((0.0, 0.0), enemy, drifted)
    # The blocking fuse has gone: the failed search may run again.
    assert not approach.escalation_failed_at((0.0, 0.0), enemy, frozenset({other}))
    # A zone that has moved well away no longer stands where it blocked the route.
    assert not approach.escalation_failed_at((0.0, 0.0), enemy, frozenset({fuse, (600.0, 200.0, 55.0)}))
    # A different hazard kind near the cleared one does not keep the failure.
    assert not approach.escalation_failed_at((0.0, 0.0), enemy, frozenset({fuse, (410.0, 200.0, 110.0)}))
    assert not approach.escalation_failed_at((0.0, 0.0), enemy, frozenset({fuse, (410.0, 200.0, 55.0, 1.0, 0.0)}))



def test_spent_escalation_budget_blocks_new_escalations_only():
    approach = navigation.CombatApproach()
    key = 7, "BloodlessNaked"
    other = 8, "BloodlessNaked"
    assert approach._escalation_allowed(key)
    approach._escalation_spent[key] = navigation.MAX_TARGET_ESCALATION_SLICES
    assert not approach._escalation_allowed(key)
    assert approach._escalation_allowed(other)
    # Same-room retries keep the charge, cancelled escalations included.
    assert not approach.fresh_attempt()._escalation_allowed(key)
    # The cap gates escalation only: a cleared blockage is not a recorded failure.
    assert not approach.escalation_failed_at((0.0, 0.0), {"id": 7, "name": "BloodlessNaked"}, frozenset())
    approach._escalation_spent[other] = navigation.MAX_VISIT_ESCALATION_SLICES
    assert not approach._escalation_allowed((9, "BloodlessNaked"))


def _run_visit_budget_cutoff(live068_bank, monkeypatch, *, ordinary_spent=None):
    """Cut an escalation off on the visit budget with the hero pinned in place.

    Production defaults (stall inference on): the hero never moves, so the
    walk pulses sent while the handed-over search runs read as wall stalls.
    """
    obs, grid, _ = live068_bank
    # One target, so ordinary target switching cannot abandon the frontier.
    obs = {**obs, "enemies": [enemy for enemy in obs["enemies"] if enemy["id"] == 4]}
    key = 4, "BloodlessNaked"
    search = grid.combat_search
    handed_over = []  # routes the cut-off escalation frontier produced after the hand-over

    def recorded_search(start, target, radius, zones, budget, **options):
        escalation = options.get("split_crossing", False)
        for legs in search(start, target, radius, zones, budget, **options):
            if escalation and legs is not planner.SEARCH_PENDING and legs:
                handed_over.append(legs)
            yield legs

    monkeypatch.setattr(grid, "combat_search", recorded_search)
    policy = UnstickPolicy(HeuristicPolicy())
    assert policy.base.infer_stalls
    guard = bank_pulse_reach(1.0)
    policy.configure_bank_pulses(guard)
    navigator = navigation.Navigator({}, {})
    approach = policy.base._combat_approach
    abandon = approach.abandon_stalled_route
    stalls_during_hand_over = []

    def recorded_abandon():
        spent = sum(approach._escalation_spent.values())
        if (spent >= navigation.MAX_VISIT_ESCALATION_SLICES and approach._escalation is None
                and approach._island_pending and not handed_over):
            stalls_during_hand_over.append(approach._pending_plans.get(key))
        abandon()

    monkeypatch.setattr(approach, "abandon_stalled_route", recorded_abandon)
    policy.act(obs)  # binds the visit, so the seeded spend is not cleared
    # Start at the stall threshold before an ordinary route can be adopted.
    # These cases exercise a budget cutoff with and without ordinary slices left.
    policy.base._island_idle_decisions = navigation.ISLAND_STALL_DECISIONS
    # Two slices of visit budget remain: any escalation is cut off mid-search.
    approach._escalation_spent = {(1, "Spent"): navigation.MAX_VISIT_ESCALATION_SLICES - 2}
    if ordinary_spent is not None:
        approach._island_hold_counts[key] = ordinary_spent
    started = cut_off = False
    adopted = None
    first_sent = None
    adopted_at = None
    for step in range(1, 401):
        policy._escape, policy._escape_move = 1, 1
        action = policy.act(obs)
        sent = navigator.adjust(action, obs, frame=4 * step, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse,
                                bank_guard=guard if policy.short_bank_pulse else None)
        movement, button, _ = map(int, sent)
        policy.note_applied_movement(movement)
        if button != action[1]:
            policy.note_applied_button(button)
        started |= approach.escalation_started
        cut_off |= started and sum(approach._escalation_spent.values()) >= navigation.MAX_VISIT_ESCALATION_SLICES
        if handed_over and adopted is None:
            adopted = list(approach._legs)
            first_sent = movement
            adopted_at = step
        if adopted_at is not None:
            # Model a pin with one open heading, the route's own, after adoption.
            if movement and movement == first_sent:
                hero = obs["hero"]
                hero["x"], hero["y"] = navigation.LavaView.end((hero["x"], hero["y"]), movement, 25)
            if step >= adopted_at + 2:
                break
    assert started and cut_off
    assert not any(approach._failed_escalations.values())
    assert sum(approach._escalation_spent.values()) <= navigation.MAX_VISIT_ESCALATION_SLICES
    return approach, handed_over, adopted, stalls_during_hand_over, first_sent


def test_live068_visit_budget_cutoff_mid_search_records_no_failure(live068_bank, monkeypatch):
    _, handed_over, adopted, _, _ = _run_visit_budget_cutoff(live068_bank, monkeypatch)
    # The ordinary search continued the same frontier and its route was taken up.
    assert handed_over
    assert adopted == list(handed_over[0])


@pytest.mark.parametrize("check", ["heading", "route retained"])
def test_live068_hand_over_survives_pulse_stalls_with_hero_pinned(live068_bank, monkeypatch, check):
    monkeypatch.setattr(heuristic, "_LAVA_APART", math.inf)  # the route alone, no wet landing (277)
    # A smaller slice keeps the handed-over frontier running for long enough
    # that the pinned hero's walk pulses trigger stall inference first.
    monkeypatch.setattr(navigation, "ISLAND_ESCALATION_EXPANSIONS", 300)
    approach, handed_over, adopted, stalls, first_sent = _run_visit_budget_cutoff(live068_bank, monkeypatch)
    assert stalls and all(pending is not None for pending in stalls)
    assert handed_over
    assert adopted == list(handed_over[0])
    if check == "heading":
        assert first_sent  # it moves off at once; the detour may start away from the takeoff
    else:
        assert (4, "BloodlessNaked") not in approach._island_failures


def test_live068_hand_over_after_ordinary_allowance_spent(live068_bank, monkeypatch):
    key = 4, "BloodlessNaked"
    approach, handed_over, adopted, _, _ = _run_visit_budget_cutoff(
        live068_bank, monkeypatch, ordinary_spent=navigation.MAX_ISLAND_SEARCH_SLICES)
    assert handed_over
    assert adopted == list(handed_over[0])
    # The frontier used its own bounded allowance: the ordinary one is not replenished.
    assert approach._island_hold_counts[key] == navigation.MAX_ISLAND_SEARCH_SLICES


def test_hand_over_keeps_both_frontiers_when_target_and_visit_caps_land_in_turn(live068_bank, monkeypatch):
    obs, grid, view = live068_bank
    approach = navigation.CombatApproach()
    approach.terrain_view(obs)
    hero = obs["hero"]["x"], obs["hero"]["y"]
    first, second = obs["enemies"][:2]
    first_key, second_key = ((enemy["id"], enemy["name"]) for enemy in (first, second))
    approach._escalation_spent = {first_key: 191, second_key: 127}
    approach._island_hold_counts = dict.fromkeys((first_key, second_key), navigation.MAX_ISLAND_SEARCH_SLICES)
    slices = {}

    def sliced_search(start, target, *args, **options):
        assert options["split_crossing"]
        for count in range(1, navigation.MAX_ISLAND_ESCALATION_SLICES + 1):
            slices[target] = count
            yield planner.SEARCH_PENDING
        pytest.fail("frontier continued beyond its escalation attempt allowance")

    monkeypatch.setattr(grid, "combat_search", sliced_search)
    for _ in range(navigation.MAX_ISLAND_ESCALATION_SLICES + 1):
        for enemy in (first, second):
            approach.move(obs, hero, enemy, 240, False, infer_stalls=False, island=True, replan=True)

    first_goal, second_goal = (planner.transform((enemy["x"], enemy["y"]), view.mirror)
                               for enemy in (first, second))
    assert slices == dict.fromkeys((first_goal, second_goal), navigation.MAX_ISLAND_ESCALATION_SLICES)


def test_combat_approach_discards_a_substituted_heading(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = island_observation(-100, [spread_shot(1, 425)], cast_ammo=0)
    policy = HeuristicPolicy()
    navigator = navigation.Navigator({}, {})
    action = policy.act(obs)
    assert action[0] == 1 and policy.approach_pulse
    approach = policy._combat_approach
    assert approach._last_move is not None and approach._trail
    # The fresher input snapshot puts the hero in lava, where the guard
    # replaces the eastward approach with the westward escape.
    input_obs = {**obs, "hero": {**obs["hero"], "x": 90},
                 "traps": [{"name": "ImpulseMine", "x": 400, "y": 12.5}]}
    sent = navigator.adjust(action, input_obs, paused=policy.reflex_movement,
                            approach_pulse=policy.approach_pulse)
    assert sent[0] == 5
    policy.note_applied_movement(sent[0])
    assert approach._last_move is None and not approach._trail


@pytest.mark.parametrize("withheld", [True, False], ids=["withheld", "sent"])
def test_live068_retires_stalled_adopted_route(live068_bank, monkeypatch, withheld):
    monkeypatch.setattr(heuristic, "_LAVA_APART", math.inf)  # the route alone, no wet landing (277)
    obs, _, view = live068_bank
    enemy = next(enemy for enemy in obs["enemies"] if enemy["id"] == 4)
    obs["enemies"] = [enemy]
    hero = (3200, 7362) if withheld else (3348, 7362)
    obs["hero"].update(x=hero[0], y=hero[1])
    key = enemy["id"], enemy["name"]
    policy = HeuristicPolicy()
    guard = bank_pulse_reach(1.0)
    policy.configure_bank_pulses(guard)
    navigator = navigation.Navigator({}, {})
    approach = policy._combat_approach
    approach.terrain_view(obs)
    if withheld:
        # Two escalation slices remain before the search must hand over.
        approach._escalation_spent[(1, "Spent")] = navigation.MAX_VISIT_ESCALATION_SLICES - 2
        approach._island_hold_counts[key] = navigation.MAX_ISLAND_SEARCH_SLICES
        # Model a visible lit fuse at input time, after the policy chose its
        # dry eastward pulse. Keep the hero outside the fuse's blast.
        input_obs = {**obs, "breakables": [*obs["breakables"], {
            "name": "BlastCubeFused", "fusing": True, "x": 3620, "y": 7362,
        }]}
    else:
        input_obs = obs

    adopted_at = retired_at = None
    pulses = 0
    for step in range(1, 151):
        action = policy.act(obs)
        sent = navigator.adjust(action, input_obs, frame=4 * step, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse,
                                bank_guard=guard if policy.short_bank_pulse else None)
        policy.note_applied_movement(sent[0])
        if sent[1] != action[1]:
            policy.note_applied_button(sent[1])
        if approach.route_adopted:
            assert adopted_at is None, f"route re-adopted at decision {step}"
            adopted_at = step
            if withheld:
                assert approach._escalation is None and len(approach._legs) == 4
                takeoff = next(leg.takeoff for leg in approach._legs if leg.takeoff is not None)
                assert math.dist(hero, planner.transform(takeoff, view.mirror)) > 2 * navigation.COMBAT_GUARD_STEP
        if adopted_at is not None and approach._legs:
            assert action[0] and action[1] != DASH
            assert sent[0] == (0 if withheld else action[0])
            pulses += 1
        if adopted_at is not None and not approach._legs and retired_at is None:
            retired_at = step
            # The first look for a way round that slot comes before the enemy is given up (422).
            assert approach._shut_slots.get(key) and key not in approach._island_failures
            break
    assert adopted_at is not None and retired_at is not None, (adopted_at, retired_at, pulses)
    assert retired_at - adopted_at == (navigation.ISLAND_STALL_DECISIONS if withheld else navigation.STALLS_AFTER_HELD_WALKS)


def test_bank_search_weighs_timed_walks_against_taps_at_every_step():
    def steps(reach):
        return lambda point: iter([((point[0] + reach, point[1]), 0)])

    def search(launch, walk_steps):
        return navigation.CombatApproach._bank_pulse(
            (0, 0), (100, 0), 18, 210, steps(18), lambda point: launch[0] <= point[0] <= launch[1], walk_steps)

    assert search((90, 110), None) == (1, False)
    assert search((90, 110), steps(50)) == (1, True)
    # A walk would pass the only launch pose, so the hero taps up to it.
    assert search((34, 38), steps(50)) == (1, False)
    # Two walks and a tap reach 118; a search that allowed a walk only as its
    # first step would need three taps more.
    assert search((116, 120), steps(50)) == (1, True)
