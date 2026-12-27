"""Offline regression for the session 058 Asphodel combat stall."""
import json
import math
import random
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, CAST, DASH, IDLE, aim_sector
from agent.env.observations import nearest_units
from agent.macro import planner
from agent.env.combat import bank_pulse_reach
from agent.policy import heuristic
from agent.policy.heuristic import HeuristicConfig, HeuristicPolicy
from agent.policy.unstick import UnstickPolicy
from test_asphodel_crossings import island_grid


@pytest.fixture
def bc05(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "bc05-058-obs.jsonl"
    grid = planner.load("B_Combat05", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires the session 058 observations and B_Combat05 geometry")
    with trace.open() as log:
        obs = next(row["d"]["obs"] for line in log if (row := json.loads(line))["f"] == 130661)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    return grid, obs


@pytest.fixture
def live070(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    trace = runtime / "analysis" / "072" / "bc05_live070.jsonl"
    grid = planner.load("B_Combat05", runtime / "geometry")
    if grid is None or not trace.is_file():
        pytest.skip("requires the live070 observations and B_Combat05 geometry")
    load = planner.load
    monkeypatch.setattr(planner, "load", lambda room: grid if room == "B_Combat05" else load(room))
    frames = {}
    with trace.open() as log:
        for line in log:
            row = json.loads(line)
            if 14600 <= row["f"] <= 14828:
                frames[row["f"]] = row["d"]["obs"]
            elif row["f"] > 14828:
                break
    return grid, frames


def test_live070_leaves_failed_island_search_pose(monkeypatch, live070):
    grid, frames = live070
    # Since handoff 206 there is a way from here; this is about having none.
    monkeypatch.setattr(grid, "_fine_dash_links", lambda cell: ())
    policy = UnstickPolicy(HeuristicPolicy())
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    for frame in sorted(frames)[::2][:-1]:
        policy.act(frames[frame])

    # Hold enemies fixed and project only guard-checked motion after the
    # replay. The original frames contain no response to new actions.
    obs = frames[14828]
    hero = obs["hero"]
    origin = hero["x"], hero["y"]
    restarted_from = []
    combat_search = grid.combat_search

    def track_search(start, *args, **kwargs):
        restarted_from.append(start)
        return combat_search(start, *args, **kwargs)

    monkeypatch.setattr(grid, "combat_search", track_search)
    navigator = navigation.Navigator({}, {})
    view = navigation.LavaView(obs, grid)
    zones, _ = planner.combat_zones(obs)
    initial_range = nearest_units(hero, obs["enemies"])[0][0]
    guard = bank_pulse_reach(1.0)
    previous_start = None
    for step in range(40):
        action = policy.act(obs)
        pulse_guard = guard if policy.short_bank_pulse else None
        move, button, _ = navigator.adjust(
            action, obs, frame=14828 + 2 * step, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse, bank_guard=pulse_guard)
        policy.note_applied_movement(move)
        assert button == IDLE
        if not move:
            continue
        start = hero["x"], hero["y"]
        end = view.end(start, move, 18)  # live070 short bank pulses at normal speed
        far = view.end(start, move, pulse_guard or navigation.COMBAT_GUARD_STEP)
        assert view.terrain_clear(start, far) and view.walk_clear(start, end, far)
        assert grid.zones_clear(start, far, zones, escape=True, tight=True)
        if previous_start is not None:
            assert math.dist(end, previous_start) > 1, "bank pulses returned to the previous pose"
        previous_start = start
        hero["x"], hero["y"] = end
        if (math.dist(origin, end) >= 2 * navigation.ISLAND_RETRY_DISTANCE
                and any(math.dist(origin, start) >= navigation.ISLAND_RETRY_DISTANCE
                        for start in restarted_from)):
            assert nearest_units(hero, obs["enemies"])[0][0] < initial_range
            return
    pytest.fail("the hero did not leave the failed approach pose and restart search within 40 decisions")


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_live070_takes_the_dash_to_the_south_west_island(live070, seed, monkeypatch):
    """Handoff 206: the only takeoffs lie within 16 units of the bank's edge."""
    monkeypatch.setattr(heuristic, "_LAVA_APART", math.inf)  # no wet landing (277)
    grid, frames = live070
    policy = UnstickPolicy(HeuristicPolicy())
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    for frame in sorted(frames)[::2][:-1]:
        policy.act(frames[frame])
    obs = frames[14828]
    hero = obs["hero"]
    view = navigation.LavaView(obs, grid)
    navigator = navigation.Navigator({}, {})
    travel = random.Random(seed)
    for step in range(200):
        action = policy.act(obs)
        guard = policy.bank_pulse_guard if policy.short_bank_pulse else None
        move, button, _ = navigator.adjust(
            action, obs, frame=14828 + 2 * step, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse, bank_guard=guard)
        policy.note_applied_movement(move)
        position = hero["x"], hero["y"]
        if button == DASH:
            for share in planner.LAVA_DASH_FRACTIONS:
                end = view.end(position, move, 300 * share)
                assert end[0] < 4450 and not view.intervals(end, end)
            return
        if move:
            hero["x"], hero["y"] = view.end(position, move, min(27, travel.gauss(18, 2.5)))
            assert not any(grid.lava_intervals((hero["x"], hero["y"]), (hero["x"], hero["y"])))
    pytest.fail("no dash within 200 decisions")


def test_live070_bank_corner_does_not_reverse_an_18_unit_pulse(live070):
    grid, frames = live070
    obs = frames[14828]
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    policy._lava_view = view = navigation.LavaView(obs, grid)
    room = obs["room"]
    policy._island_recovery_visit = room["name"], room["depth"]
    # Start immediately after the north-east pulse at the review's bank corner.
    previous = 4674.7, 7929.2
    position = view.end(previous, 2, 18)
    obs["hero"]["x"], obs["hero"]["y"] = position
    policy._motion_trail.append((previous, 2))
    targets = nearest_units(obs["hero"], obs["enemies"])

    move = policy._island_reposition(obs, position, targets, cast_ammo=False)

    assert move and math.dist(view.end(position, move, 18), previous) > 1


@pytest.mark.parametrize("off_line_fuse", [False, True])
def test_bc05_can_clear_urns_and_walk_to_cast_range(bc05, off_line_fuse):
    grid, obs = bc05
    hero = obs["hero"]
    start = hero["x"], hero["y"]
    assert start == (5099.6, 7953.2)
    aligned, mirror = grid.alignment(obs["doors"], breakables=obs["breakables"])
    assert aligned and mirror is None
    view = navigation.LavaView(obs, grid)
    zones, _ = planner.combat_zones(obs)
    ends = [view.end(start, move, navigation.COMBAT_GUARD_STEP) for move in range(1, 9)]
    assert not any(
        view.terrain_clear(start, end) and not view.intervals(start, end)
        and grid.zones_clear(start, end, zones, escape=True, tight=True)
        for end in ends
    )

    if off_line_fuse:
        obs["breakables"].append({"name": "BlastCubeFused", "id": 1, "fusing": True,
                                  "x": 5600, "y": 8200})
    policy = HeuristicPolicy()
    cleared = 0
    for _ in range(40):
        position = hero["x"], hero["y"]
        move, button, aim = map(int, policy.act(obs))
        assert button != DASH  # this attack position is reachable on foot
        if button == ATTACK:
            assert move == 0
            # Model only close pots aimed at by the swing. Leave all enemies
            # and their health bars at the recorded values.
            broken = [pot for pot in obs["breakables"]
                      if pot["name"].startswith("Breakable")
                      and math.dist(position, (pot["x"], pot["y"])) <= policy.config.attack_range
                      and aim == aim_sector(math.atan2(position[1] - pot["y"], pot["x"] - position[0]))]
            assert broken
            cleared += len(broken)
            obs["breakables"] = [pot for pot in obs["breakables"] if pot not in broken]
        elif button == CAST:
            assert cleared and move == 0
            enemy = next(row for row in obs["enemies"] if row["id"] == 1000002)
            target = enemy["x"], enemy["y"]
            assert policy.config.cast_min < math.dist(position, target) <= policy.config.cast_max
            assert grid.attack_clear(position, target)
            assert aim == aim_sector(math.atan2(position[1] - target[1], target[0] - position[0]))
            assert view.intervals(position, target)
            break
        elif move:
            guarded_end = view.end(position, move, navigation.COMBAT_GUARD_STEP)
            zones, _ = planner.combat_zones(obs)
            assert view.terrain_clear(position, guarded_end)
            assert not view.intervals(position, guarded_end)
            assert grid.zones_clear(position, guarded_end, zones, escape=True, tight=True)
            hero["x"], hero["y"] = view.end(position, move, navigation.COMBAT_WALK_STEP)
            hero["angle"] = (move - 1) * 45
    else:
        pytest.fail("the projected walk never reached a cast position")


def test_bc05_crush_shot_casts_from_the_closer_bank(bc05):
    """Crush Shot still walks onto a bank inside 440 when that bank can be reached.

    Codex measured 423.8 units on decision 31 with their own step. This harness
    is the one shared with the urn-clearing walk: 50-unit steps, same fixture.
    """
    grid, obs = bc05
    hero = obs["hero"]
    hero["traits"] = [*hero.get("traits", []), {"name": "AphroditeRangedTrait", "slot": "Ranged"}]
    enemy = next(row for row in obs["enemies"] if row["id"] == 1000002)
    opening = math.dist((hero["x"], hero["y"]), (enemy["x"], enemy["y"]))
    assert opening > HeuristicPolicy().config.cast_max
    policy = HeuristicPolicy()
    view = navigation.LavaView(obs, grid)
    passed_through_far_band = False
    for step in range(1, 41):
        position = hero["x"], hero["y"]
        move, button, aim = map(int, policy.act(obs))
        dist = math.dist(position, (enemy["x"], enemy["y"]))
        if policy.config.crush_cast_max < dist <= policy.config.cast_max:
            passed_through_far_band = True
            assert button != CAST
        if button == ATTACK:
            assert move == 0
            broken = [pot for pot in obs["breakables"]
                      if pot["name"].startswith("Breakable")
                      and math.dist(position, (pot["x"], pot["y"])) <= policy.config.attack_range
                      and aim == aim_sector(math.atan2(position[1] - pot["y"], pot["x"] - position[0]))]
            assert broken
            obs["breakables"] = [pot for pot in obs["breakables"] if pot not in broken]
            continue
        if button == CAST:
            assert move == 0
            assert policy.config.cast_min < dist <= policy.config.crush_cast_max
            assert aim == aim_sector(math.atan2(position[1] - enemy["y"], enemy["x"] - position[0]))
            assert grid.attack_clear(position, (enemy["x"], enemy["y"]))
            assert passed_through_far_band
            assert step > 1
            return
        if not move:
            continue
        assert button != DASH
        guarded_end = view.end(position, move, navigation.COMBAT_GUARD_STEP)
        zones, _ = planner.combat_zones(obs)
        assert view.terrain_clear(position, guarded_end)
        assert not view.intervals(position, guarded_end)
        assert grid.zones_clear(position, guarded_end, zones, escape=True, tight=True)
        hero["x"], hero["y"] = view.end(position, move, navigation.COMBAT_WALK_STEP)
        hero["angle"] = (move - 1) * 45
    pytest.fail("Crush Shot never cast from a bank inside 440")


def _crush_obs(hero_x, enemy_x):
    obs = island_observation(hero_x, [spread_shot(1, enemy_x)])
    obs["hero"]["angle"] = 0
    obs["hero"]["traits"] = [{"name": "AphroditeRangedTrait", "slot": "Ranged"}]
    return obs


def test_crush_shot_casts_when_no_near_bank_is_reachable(monkeypatch):
    """A 400-wide channel cannot be crossed, and the near bank is past 440.

    The parent cast on decision 1. The hard 440 cap walked away for the whole
    search and never fired. The fallback fires once that search has failed.
    """
    grid = island_grid(width=400)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemy_x = 12.5 + 487.5
    obs = _crush_obs(12.5, enemy_x)
    policy = HeuristicPolicy()
    view = navigation.LavaView(obs, grid)
    hero = obs["hero"]
    for step in range(1, 33):
        position = hero["x"], hero["y"]
        assert position[0] < 55  # lava starts at x=55; the dash is only 300
        move, button, aim = map(int, policy.act(obs))
        dist = math.dist(position, (enemy_x, 12.5))
        assert button != DASH
        if button == CAST:
            assert step <= 8
            assert move == 0 and aim == 0
            assert policy.config.crush_cast_max < dist <= policy.config.cast_max
            assert grid.attack_clear(position, (enemy_x, 12.5))
            return
        if not move:
            continue
        guarded = view.end(position, move, navigation.COMBAT_GUARD_STEP)
        zones, _ = planner.combat_zones(obs)
        if not (view.terrain_clear(position, guarded) and not view.intervals(position, guarded)
                and grid.zones_clear(position, guarded, zones, escape=True, tight=True)):
            continue
        hero["x"], hero["y"] = view.end(position, move, navigation.COMBAT_WALK_STEP)
        hero["angle"] = (move - 1) * 45
    pytest.fail("Crush Shot did not cast from the near island within 32 decisions")


def test_crush_shot_still_crosses_when_a_near_bank_is_reachable(monkeypatch):
    grid = island_grid(width=130)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemy_x = 12.5 + 500
    obs = _crush_obs(12.5, enemy_x)
    move, button, _ = map(int, HeuristicPolicy().act(obs))
    assert button == DASH and move
    assert math.dist((12.5, 12.5), (enemy_x, 12.5)) > HeuristicPolicy().config.crush_cast_max


def test_crush_shot_does_not_fire_far_at_a_fresh_target_after_the_visit_cap(monkeypatch):
    """Codex review of 4378fdb: the visit-wide search cap is not a failure for
    a target whose own search never ran, so the 550 fallback must not fire."""
    grid = island_grid(width=130)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemy_x = 12.5 + 500
    obs = _crush_obs(12.5, enemy_x)
    policy = HeuristicPolicy()
    policy.act(obs)  # sets the lava view and the visible cast reach
    approach = policy._combat_approach
    approach._island_search_slices = navigation.MAX_VISIT_ISLAND_SEARCH_SLICES
    approach._escalation_spent[(99, "Decoy")] = navigation.MAX_VISIT_ESCALATION_SLICES
    approach._island_hold_counts.clear()
    approach._island_failures.clear()
    enemy = obs["enemies"][0]
    target = (500.0, None, None, enemy)
    assert not policy._crush_cast_after_failed_bank(obs, (12.5, 12.5), target, [target], [], 0)
    # If no search can start for it, a bounded wait still releases the shot
    # (Codex review of fe72629: a short bank where recovery cannot move).
    waits = [policy._crush_cast_after_failed_bank(obs, (12.5, 12.5), target, [target], [], 0)
             for _ in range(heuristic.CRUSH_NO_SEARCH_DECISIONS)]
    assert waits.index(True) == heuristic.CRUSH_NO_SEARCH_DECISIONS - 2
    policy._crush_no_search.clear()
    # Once this target's own search has spent its slices, the fallback may fire.
    approach._island_hold_counts[(enemy.get("id"), enemy.get("name"))] = navigation.MAX_ISLAND_SEARCH_SLICES
    assert policy._crush_cast_after_failed_bank(obs, (12.5, 12.5), target, [target], [], 0)


def _short_bank_grid(width):
    def rect(left, top, right, bottom, object_id):
        return {"id": object_id, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}

    return planner.RoomGrid({"room": "B_Test", "blocking_polygons": [
        rect(-1200, -500, 1200, -70, 2), rect(-1200, 100, 1200, 500, 3), rect(-1200, -70, -62, 100, 4)],
        "gap_polygons": [], "lava_polygons": [rect(55, -70, 55 + width, 100, 1)],
        "anchors": {10: (425, 12.5)}})


def _short_bank_run(monkeypatch, width, enemy_x, escalation_spent, limit=200, crush=True):
    """Drive act() on a bank cut short by a wall at x = -62 (no room for the
    150-unit bank recovery), with the visit-wide budgets seeded before the
    first decision (Claude re-check of 2c2e26a). Returns (step, button, dist)."""
    grid = _short_bank_grid(width)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = _crush_obs(12.5, enemy_x)
    obs["hero"]["castAmmo"] = 3
    if not crush:
        obs["hero"]["castAmmo"] = 0
        obs["hero"]["traits"] = []
    policy = HeuristicPolicy()
    approach = policy._combat_approach
    approach._island_visit = ("B_Test", None)  # or the new visit clears the seeds
    approach._island_search_slices = navigation.MAX_VISIT_ISLAND_SEARCH_SLICES
    if escalation_spent:
        approach._escalation_spent[(99, "Decoy")] = navigation.MAX_VISIT_ESCALATION_SLICES
    view = navigation.LavaView(obs, grid)
    hero = obs["hero"]
    for step in range(1, limit + 1):
        position = hero["x"], hero["y"]
        move, button, _ = map(int, policy.act(obs))
        if button in (CAST, DASH, ATTACK):
            return step, button, math.dist(position, (enemy_x, 12.5))
        if not move:
            continue
        guarded = view.end(position, move, navigation.COMBAT_GUARD_STEP)
        zones, _ = planner.combat_zones(obs)
        if (view.terrain_clear(position, guarded) and not view.intervals(position, guarded)
                and grid.zones_clear(position, guarded, zones, escape=True, tight=True)):
            hero["x"], hero["y"] = view.end(position, move, navigation.COMBAT_WALK_STEP)
    return None


def test_crush_shot_fires_far_from_a_short_bank_once_every_search_is_spent(monkeypatch):
    result = _short_bank_run(monkeypatch, 400, 12.5 + 487.5, escalation_spent=True)
    assert result is not None and result[1] == CAST and result[0] <= 40, result
    assert HeuristicPolicy().config.crush_cast_max < result[2] <= HeuristicPolicy().config.cast_max


def test_crush_shot_waits_for_the_escalation_crossing_on_a_short_bank(monkeypatch):
    # A 130 channel can be dashed: the escalation search must get its turn
    # before any far cast.
    result = _short_bank_run(monkeypatch, 130, 512.5, escalation_spent=False)
    assert result is not None and result[1] == DASH, result


def test_short_bank_recovery_crosses_without_crush_shot(monkeypatch):
    """074 P3 / 083: the 117-unit bank cannot meet the 150-unit recovery
    spacing, and a 105-unit guard leaves no dry pulse on it. With both budgets
    spent and no Crush Shot, main idled for 1,800 decisions. A bounded wait
    now lets recovery search from the same pose and dash the 130 channel."""
    result = _short_bank_run(monkeypatch, 130, 512.5, escalation_spent=True, crush=False)
    assert result is not None and result[1] == DASH, result
    assert result[0] == navigation.BANK_RECOVERY_WAIT_DECISIONS + 1, result


def test_timed_bank_recovery_keeps_the_per_visit_attempt_bound(monkeypatch):
    """The timed reopen draws on MAX_BANK_RECOVERY_SEARCHES: new targets at a
    pose that never moves cannot buy more searches or slices (083)."""
    grid = _short_bank_grid(130)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    starts = []

    def never_finishes(start, *args, **kwargs):
        starts.append(start)
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", never_finishes)
    obs = island_observation(12.5, [], cast_ammo=0)
    obs["room"]["name"] = "B_Test"
    approach = navigation.CombatApproach()
    approach.terrain_view(obs)
    approach._island_search_slices = navigation.MAX_VISIT_ISLAND_SEARCH_SLICES
    approach._escalation_spent[(99, "Decoy")] = navigation.MAX_VISIT_ESCALATION_SLICES
    decisions = 0
    for unit_id in range(2 * navigation.MAX_BANK_RECOVERY_SEARCHES):
        enemy = spread_shot(unit_id, 512.5)
        obs["enemies"] = [enemy]
        for _ in range(navigation.BANK_RECOVERY_WAIT_DECISIONS + navigation.MAX_BANK_RECOVERY_SLICES + 2):
            approach.move(obs, (12.5, 12.5), enemy, 240, False, infer_stalls=False, island=True)
            decisions += 1
        approach.interrupt()
        approach = approach.fresh_attempt()
    assert decisions > navigation.MAX_BANK_RECOVERY_SEARCHES * navigation.BANK_RECOVERY_WAIT_DECISIONS
    assert len(starts) == navigation.MAX_BANK_RECOVERY_SEARCHES


def test_crush_shot_far_wait_is_longer_while_escalation_is_left(monkeypatch):
    """Claude re-check of f0d850a: if the escalation never starts (the idle
    count keeps resetting), a longer bounded wait still releases the shot."""
    from agent.policy import heuristic
    grid = island_grid(width=400)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = _crush_obs(12.5, 12.5 + 487.5)
    policy = HeuristicPolicy()
    policy.act(obs)
    approach = policy._combat_approach
    approach._island_search_slices = navigation.MAX_VISIT_ISLAND_SEARCH_SLICES
    approach._island_hold_counts.clear()
    approach._island_failures.clear()
    target = (487.5, None, None, obs["enemies"][0])
    waits = [policy._crush_cast_after_failed_bank(obs, (12.5, 12.5), target, [target], [], 0)
             for _ in range(heuristic.CRUSH_ESCALATION_WAIT_DECISIONS)]
    assert not any(waits[:heuristic.CRUSH_NO_SEARCH_DECISIONS])
    assert waits.index(True) == heuristic.CRUSH_ESCALATION_WAIT_DECISIONS - 1


def test_bc05_does_not_clear_urns_through_a_fuse(bc05):
    _, obs = bc05
    hero = obs["hero"]
    obs["breakables"].append({"name": "BlastCubeFused", "id": 1, "fusing": True,
                              "x": hero["x"] + 40, "y": hero["y"] - 10})
    assert HeuristicPolicy().act(obs)[1] != ATTACK


@pytest.mark.parametrize("extra_western_enemy", [False, True])
def test_bc05_without_cast_ammo_crosses_or_defers_northern_enemy(bc05, extra_western_enemy):
    grid, obs = bc05
    hero = obs["hero"]
    hero["castAmmo"] = 0
    start = hero["x"], hero["y"]
    north = next(enemy for enemy in obs["enemies"] if enemy["id"] == 1000001)
    target = north["x"], north["y"]
    if extra_western_enemy:
        obs["enemies"].append(dict(north, id=2000000, x=4280, y=7970))
    # Begin after clearing the close urns to isolate navigation.
    obs["breakables"] = [pot for pot in obs["breakables"]
                         if math.dist(start, (pot["x"], pot["y"])) > 120]
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    navigator = navigation.Navigator({}, {})
    view = navigation.LavaView(obs, grid)
    zones, _ = planner.combat_zones(obs)
    launches = 0
    first_crossing = None
    deferred = {}
    walked_after_deferral = 0
    reached_north = False
    walk_clearance = math.inf
    landing_clearance = math.inf
    first_move = None
    closest = math.dist(start, target)
    for step in range(1, 151):
        position = hero["x"], hero["y"]
        action = policy.act(obs)
        bank_guard = policy.bank_pulse_guard if policy.short_bank_pulse else None
        sent = navigator.adjust(action, obs, frame=step * 6, paused=policy.reflex_movement,
                                approach_pulse=policy.approach_pulse, bank_guard=bank_guard)
        move, button, aim = map(int, sent)
        policy.note_applied_movement(move)
        if action[1] != button:
            policy.note_applied_button(button)
        for enemy_key in policy._combat_approach._island_failures:
            deferred.setdefault(enemy_key[0], step)
        walked_after_deferral += bool(1000001 in deferred and move and button != DASH)
        if (button == ATTACK and math.dist(position, target) <= policy.config.attack_range
                and aim == aim_sector(math.atan2(position[1] - target[1], target[0] - position[0]))
                and grid.attack_clear(position, target)):
            reached_north = True
            break
        if not move:
            continue
        if first_move is None:
            first_move = step
        if button == DASH:
            assert view.dash_clear(position, move, planner.LAVA_DASH_DISTANCE)
            near, far = view.landing_span(position, move, planner.LAVA_DASH_DISTANCE)
            assert view.landing_clear(near, far)
            landing_clearance = min(landing_clearance, grid.lava_clearance(near, far, 250))
            assert grid.zones_clear(position, far, zones, escape=True, tight=True)
            reach = planner.LAVA_DASH_DISTANCE
            launches += 1
            if view.intervals(position, view.end(position, move, reach)):
                first_crossing = first_crossing or step
        else:
            reach = min(navigation.COMBAT_WALK_STEP, bank_guard or navigation.COMBAT_GUARD_STEP)
            end = view.end(position, move, bank_guard or navigation.COMBAT_GUARD_STEP)
            assert view.terrain_clear(position, end)
            assert view.walk_clear(position, view.end(position, move, reach), end)
            walk_clearance = min(walk_clearance, grid.lava_clearance(position, end, 250))
            assert grid.zones_clear(position, end, zones, escape=True, tight=True)
        landing = hero["x"], hero["y"] = view.end(position, move, reach)
        assert not view.intervals(landing, landing)
        hero["angle"] = (move - 1) * 45
        closest = min(closest, math.dist(landing, target))
    assert first_move is not None and first_move < 45
    assert math.isfinite(walk_clearance)
    print(f"BC05 western={extra_western_enemy}: {first_move=}, {first_crossing=}, "
          f"{launches=}, {deferred=}, {walked_after_deferral=}, {reached_north=}, "
          f"end={(hero['x'], hero['y'])}, {closest=:.2f}, {landing_clearance=:.2f}, "
          f"{walk_clearance=:.2f}")
    if not reached_north:
        assert deferred.get(1000001, math.inf) <= 60
        assert walked_after_deferral > 0


def island_observation(hero_x, enemies, *, cast_ammo=3, breakables=()):
    return {"room": {"name": "B_Test", "combat": True},
            "hero": {"x": hero_x, "y": 12.5, "castAmmo": cast_ammo},
            "doors": [{"id": 10, "x": 425, "y": 12.5}],
            "enemies": enemies, "breakables": list(breakables)}


def spread_shot(unit_id, x, y=12.5):
    return {"id": unit_id, "name": "SpreadShotUnit", "x": x, "y": y}


def test_island_recovery_relatches_after_search_budgets_run_out(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemies = [dict(spread_shot(1, 425), hpFrac=1.0), spread_shot(2, 450)]
    obs = island_observation(-75, enemies, cast_ammo=0)
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    approach = policy._combat_approach
    visit = ("B_Test", None)

    def fail_search(*args, **kwargs):
        yield None

    monkeypatch.setattr(grid, "combat_search", fail_search)
    policy.act(obs)
    old_pose = -75, 12.5
    first, second = ((enemy["id"], enemy["name"]) for enemy in enemies)
    for key, enemy in zip((first, second), enemies):
        approach._island_hold_counts[key] = navigation.MAX_ISLAND_SEARCH_SLICES
        approach._island_failures[key] = (old_pose, (enemy["x"], enemy["y"]), 240, ())
        approach._failed_escalations[key] = [(old_pose, frozenset())]
    half_visit = navigation.MAX_VISIT_ESCALATION_SLICES // 2
    approach._escalation_spent.update({first: half_visit, second: half_visit})
    # The final cast landed on a different part of the bank and spent the ammo.
    policy._island_progress_visit = policy._island_recovery_visit = visit
    policy._island_hp[first] = 1.0
    enemies[0]["hpFrac"] = 0.5
    obs["hero"]["x"] = -250

    def unexpected_search(*args, **kwargs):
        pytest.fail("spent search budgets reopened")

    monkeypatch.setattr(grid, "combat_search", unexpected_search)
    move, button, _ = policy.act(obs)
    assert approach.no_route
    assert policy._island_recovery_visit == visit
    assert move and button == IDLE and policy.approach_pulse
    policy._island_idle_decisions = navigation.ISLAND_STALL_DECISIONS
    move, button, _ = policy.act(obs)
    assert approach.no_route and not approach.escalation_started
    assert move and button == IDLE and policy.approach_pulse


def test_capped_island_recovery_searches_from_a_new_pose_and_crosses(monkeypatch):
    grid = island_grid(width=130)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemies = [spread_shot(1, 425), spread_shot(2, 450)]
    obs = island_observation(-250, enemies, cast_ammo=0)
    hero = obs["hero"]
    origin = hero["x"], hero["y"]
    policy = UnstickPolicy(HeuristicPolicy())
    guard = bank_pulse_reach(1.0)
    policy.configure_bank_pulses(guard)
    approach = policy.base._combat_approach
    approach.terrain_view(obs)
    for enemy in enemies:
        key = enemy["id"], enemy["name"]
        approach._island_hold_counts[key] = navigation.MAX_ISLAND_SEARCH_SLICES
        approach._escalation_spent[key] = navigation.MAX_VISIT_ESCALATION_SLICES // 2

    starts = []
    combat_search = grid.combat_search

    def track_search(start, *args, **kwargs):
        starts.append(start)
        return combat_search(start, *args, **kwargs)

    monkeypatch.setattr(grid, "combat_search", track_search)
    navigator = navigation.Navigator({}, {})
    view = navigation.LavaView(obs, grid)
    crossed = False
    for step in range(1, 81):
        position = hero["x"], hero["y"]
        action = policy.act(obs)
        pulse_guard = guard if policy.short_bank_pulse else None
        move, button, aim = navigator.adjust(
            action, obs, frame=step * 6, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse, bank_guard=pulse_guard)
        policy.note_applied_movement(move)
        if action[1] != button:
            policy.note_applied_button(button)
        if button == ATTACK:
            assert crossed and starts
            assert any(math.dist(position, (enemy["x"], enemy["y"])) <= 240
                       and grid.attack_clear(position, (enemy["x"], enemy["y"]))
                       and aim == aim_sector(math.atan2(position[1] - enemy["y"],
                                                        enemy["x"] - position[0]))
                       for enemy in enemies)
            break
        assert button != CAST
        if not move:
            continue
        if button == DASH:
            near, far = view.landing_span(position, move, planner.LAVA_DASH_DISTANCE)
            assert view.dash_clear(position, move, planner.LAVA_DASH_DISTANCE)
            assert view.landing_clear(near, far)
            end = view.end(position, move, planner.LAVA_DASH_DISTANCE)
            crossed |= bool(view.intervals(position, end))
        else:
            end = view.end(position, move, 18)
            far = view.end(position, move, pulse_guard or navigation.COMBAT_GUARD_STEP)
            assert view.terrain_clear(position, far) and view.walk_clear(position, end, far)
        hero["x"], hero["y"] = end
        hero["angle"] = (move - 1) * 45
    else:
        pytest.fail(f"no attack within 80 decisions after {len(starts)} searches")

    assert math.dist(origin, starts[0]) >= navigation.ISLAND_RETRY_DISTANCE
    assert sum(approach._escalation_spent.values()) == navigation.MAX_VISIT_ESCALATION_SLICES
    assert all(approach.island_search_capped((enemy["id"], enemy["name"])) for enemy in enemies)


def test_bank_recovery_budget_survives_same_visit_retries(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    starts = []
    slices = []

    def never_finishes(start, *args, **kwargs):
        assert kwargs["split_crossing"]
        starts.append(start)
        while True:
            slices.append(start)
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", never_finishes)
    enemy = spread_shot(1, 425)
    obs = island_observation(-75, [enemy], cast_ammo=0)
    approach = navigation.CombatApproach()
    approach.terrain_view(obs)
    key = enemy["id"], enemy["name"]
    approach._island_hold_counts[key] = navigation.MAX_ISLAND_SEARCH_SLICES
    approach._escalation_spent[key] = navigation.MAX_TARGET_ESCALATION_SLICES

    def decide(x):
        obs["hero"]["x"] = x
        return approach.move(obs, (x, 12.5), enemy, 240, False, infer_stalls=False, island=True)

    origin = -75
    assert decide(origin) is None
    for attempt in range(1, navigation.MAX_BANK_RECOVERY_SEARCHES + 1):
        x = origin - attempt * navigation.ISLAND_RETRY_DISTANCE
        for _ in range(navigation.MAX_BANK_RECOVERY_SLICES + 1):
            decide(x)
        approach.interrupt()
        approach = approach.fresh_attempt()
        # Small pose oscillations and a moving target cannot buy a new attempt.
        enemy["x"] += navigation.ISLAND_RETRY_DISTANCE
        decide(x + 1)
        decide(origin)
        assert len(starts) == attempt
        assert slices.count((x, 12.5)) == navigation.MAX_BANK_RECOVERY_SLICES

    decide(x - navigation.ISLAND_RETRY_DISTANCE)
    assert len(starts) == navigation.MAX_BANK_RECOVERY_SEARCHES
    assert approach._escalation_spent[key] == navigation.MAX_TARGET_ESCALATION_SLICES


def test_ordinary_island_visit_cap_counts_terminal_searches_across_targets(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(navigation, "MAX_VISIT_ISLAND_SEARCH_SLICES", 3)
    calls = []

    def fail(*args, **kwargs):
        calls.append(args)
        yield None

    monkeypatch.setattr(grid, "combat_search", fail)
    approach = navigation.CombatApproach()
    obs = island_observation(-75, [], cast_ammo=0)
    for unit_id in range(6):
        enemy = spread_shot(unit_id, 425)
        approach.move(obs, (-75, 12.5), enemy, 240, False, infer_stalls=False, island=True)
        approach = approach.fresh_attempt()
    assert len(calls) == 3
    obs["room"]["depth"] = 2
    approach.move(obs, (-75, 12.5), enemy, 240, False, infer_stalls=False, island=True)
    assert len(calls) == 4


def test_cast_route_backs_out_of_dead_band(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = island_observation(12.5, [spread_shot(1, 425)])
    policy = HeuristicPolicy(HeuristicConfig(cast_min=450))
    action = policy.act(obs)
    assert policy.approach_pulse
    assert tuple(action[:2]) == (5, 0)
    obs["hero"]["x"] -= navigation.COMBAT_WALK_STEP
    assert policy.act(obs)[1] == CAST


def test_reachable_lava_target_prefers_available_cast_with_off_line_fuse(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    near, far = spread_shot(1, 188), spread_shot(2, 425)
    fuse = {"id": 3, "name": "BlastCubeFused", "fusing": True, "x": -750, "y": 12.5}
    obs = island_observation(-65, [near, far], breakables=[fuse])
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == CAST


def test_island_search_budget_survives_interrupt_and_is_independent_per_target(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(navigation, "MAX_ISLAND_SEARCH_SLICES", 1)
    obs = island_observation(-100, [spread_shot(1, 425), spread_shot(2, 450)])

    def pending(*args, **kwargs):
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    approach = navigation.CombatApproach()

    def move(enemy):
        return approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True)

    first, second = obs["enemies"]
    assert move(first) == 1
    approach.interrupt()
    assert move(first) is None and approach.no_route
    assert move(second) == 1
    assert move(second) is None and approach.no_route


def test_blocking_lava_pot_swing_checks_fuse_even_when_step_is_clear_of_blast():
    def rectangle(left, top, right, bottom, ident):
        return {"id": ident, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}

    grid = planner.RoomGrid({
        "blocking_polygons": [rectangle(-500, -400, 500, -30, 2),
                              rectangle(-500, 55, 500, 400, 3),
                              rectangle(-500, -30, -25, 55, 4)],
        "gap_polygons": [],
        "lava_polygons": [rectangle(175, -30, 310, 55, 1)],
    })
    pot = {"id": 1, "name": "BreakablePot", "x": 145, "y": 12.5}
    obs = island_observation(0, [spread_shot(2, 425)], breakables=[pot])
    policy = HeuristicPolicy()
    policy._lava_view = navigation.LavaView(obs, grid)
    hero = obs["hero"]
    targets = nearest_units(hero, obs["enemies"])
    position = 0, 12.5
    hazards = nearest_units(hero, [pot])
    assert policy._blocking_lava_pot(obs, position, hazards, targets, []) == 0

    # The helper's final shot check is exercised separately from its movement
    # zones. A fuse in the swing arc would catch Zagreus in its blast.
    fuse = {"id": 3, "name": "BlastCubeFused", "fusing": True, "x": 150, "y": 12.5}
    fuses = nearest_units(hero, [fuse])
    assert policy._blocking_lava_pot(obs, position, hazards + fuses, targets, fuses) is None


def test_island_dash_launches_before_reaching_takeoff_centre(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemy = spread_shot(1, 425)
    obs = island_observation(-18, [enemy], cast_ammo=0)
    policy = HeuristicPolicy()
    navigator = navigation.Navigator({}, {})
    view = navigation.LavaView(obs, grid)
    start = -18, 12.5
    for step in range(30):
        action = policy.act(obs)
        if action[1] == DASH:
            break
        assert action[0] == 0
    else:
        pytest.fail("the island route never launched its dash")
    takeoff = policy._combat_approach._legs[0].takeoff
    assert planner.DASH_RADIUS < math.dist(start, takeoff) <= navigation.COMBAT_WALK_STEP
    sent = navigator.adjust(action, obs, frame=step * 2, paused=policy.reflex_movement)
    assert tuple(sent[:2]) == (1, DASH)
    assert view.landing_clear(*view.landing_span(start, 1, planner.LAVA_DASH_DISTANCE))
    landing = obs["hero"]["x"], obs["hero"]["y"] = view.end(start, 1, planner.LAVA_DASH_DISTANCE)
    assert not view.intervals(landing, landing)
    assert math.dist(landing, (enemy["x"], enemy["y"])) == 143
    assert policy.act(obs)[1] == ATTACK


def test_capped_island_search_is_not_restarted_while_enemy_drifts(monkeypatch):
    # Grok review of 1fd2e82: failures were keyed by exact coordinates, so a
    # capped search restarted on any drift and the hero idled in 64-step blocks.
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(navigation, "MAX_ISLAND_SEARCH_SLICES", 4)
    searches = []

    def pending(*args, **kwargs):
        searches.append(args)
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(grid, "combat_search", pending)
    approach = navigation.CombatApproach()
    enemy = spread_shot(1, 425)
    obs = island_observation(-100, [enemy])
    idle = 0
    for step in range(200):
        enemy["y"] = 12.5 + (step % 4) * 160
        result = approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True)
        idle += result == 0
    assert len(searches) == navigation.MAX_ISLAND_SEARCH_SLICES
    assert idle <= navigation.MAX_ISLAND_SEARCH_SLICES
    # A changed pose still cannot replenish this visit's slice budget.
    obs["hero"]["x"] = -100 - navigation.ISLAND_RETRY_DISTANCE - 1
    approach.move(obs, (obs["hero"]["x"], 12.5), enemy, 240, False, infer_stalls=False, island=True)
    assert len(searches) == navigation.MAX_ISLAND_SEARCH_SLICES


def test_island_failure_record_lapses_when_reachability_can_change(monkeypatch):
    # Antigravity review of 4b9e7ff: returning cast ammo, a cleared hazard or a
    # relocated enemy must allow a fresh search near the failed pose.
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    searches = []

    def fail(*args, **kwargs):
        searches.append(args)
        yield None

    monkeypatch.setattr(grid, "combat_search", fail)
    enemy = spread_shot(1, 425)
    obs = island_observation(-100, [enemy])

    approach = navigation.CombatApproach()
    assert approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True) is None
    count = len(searches)
    approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True)
    assert len(searches) == count  # suppressed at the same pose
    approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True,
                  cast_range=550, cast_ok=lambda point: True)
    assert len(searches) == count + 1  # cast ammo back: longer reach

    approach = navigation.CombatApproach()
    assert approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True) is None
    count = len(searches)
    enemy["x"] = 425 - navigation.ISLAND_RETRY_DISTANCE - 1
    approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True)
    assert len(searches) == count + 1  # enemy relocated


def test_island_failure_record_lapses_when_a_recorded_hazard_clears(monkeypatch):
    # Grok and Antigravity reviews of 0153227: a broken pot must allow a fresh
    # search at the failed pose; an added pot must not.
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    searches = []

    def fail(*args, **kwargs):
        searches.append(args)
        yield None

    monkeypatch.setattr(grid, "combat_search", fail)
    enemy = spread_shot(1, 425)
    pot = {"id": 7, "name": "BreakablePot", "x": 60, "y": 12.5}
    obs = island_observation(-100, [enemy], breakables=[pot])
    approach = navigation.CombatApproach()

    def move():
        return approach.move(obs, (-100, 12.5), enemy, 240, False, infer_stalls=False, island=True)

    assert move() is None
    assert approach._island_failures[(1, "SpreadShotUnit")][3], "the pot should be a recorded zone"
    count = len(searches)
    obs["breakables"] = [pot, {"id": 8, "name": "BreakablePot", "x": 120, "y": 12.5}]
    move()
    assert len(searches) == count  # an added hazard keeps the record
    obs["breakables"] = []
    move()
    assert len(searches) == count + 1  # the recorded pot broke
