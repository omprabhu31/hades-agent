"""Fallback between dry banks after combat routing stalls (handoff 262)."""
import json
import math

import pytest

from agent.env import navigation
from agent.env.actions import CAST, DASH, IDLE
from agent.env.combat import bank_pulse_reach
from agent.env.navigation import ISLAND_STALL_DECISIONS, LavaView, Navigator
from agent.env.observations import nearest_units
from agent.macro import planner
from agent.policy import heuristic, lava_ways
from agent.policy.heuristic import HeuristicPolicy
from agent.policy.unstick import UnstickPolicy
from test_bc05_combat_approach import island_observation, spread_shot


def rectangle(left, top, right, bottom, object_id):
    return {"id": object_id, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


@pytest.fixture
def ways(monkeypatch):
    grid = planner.RoomGrid({
        "room": "B_Test",
        "blocking_polygons": [
            rectangle(-500, -250, 1050, -120, 1), rectangle(-500, 120, 1050, 250, 2),
            rectangle(-500, -120, -380, 120, 3), rectangle(900, -120, 1050, 120, 4),
        ],
        "gap_polygons": [],
        "lava_polygons": [rectangle(55, -120, 185, 120, 10),
                          rectangle(455, -120, 585, 120, 11)],
    })
    result = lava_ways.LavaWays(grid, *lava_ways.build_atlas(grid))
    monkeypatch.setattr(lava_ways, "for_grid", lambda grid: result)
    return result


@pytest.mark.parametrize("mirror", [None, 1500])
def test_bank_route_rechecks_the_pose_and_spans_two_crossings(ways, mirror, monkeypatch):
    monkeypatch.setattr(lava_ways, "_WALK_SECONDS", 0.1)
    view = LavaView({}, ways.grid, mirror)
    start, goal = (planner.transform(p, mirror) for p in ((-180, 0), (825, 0)))
    assert ways.hops_to(ways.bank((825, 0)))[ways.bank((-180, 0))] == 2
    guard = bank_pulse_reach(1.0)
    landings = iter([278, 353])
    dashes = 0
    for _ in range(30):
        # The target can move along the last bank while the hero walks.
        goal = goal[0], -goal[1] if goal[1] else 40
        move, dash, short = ways.step(view, start, goal, (), guard)
        if dash:
            near, far = view.landing_span(start, move, planner.LAVA_DASH_DISTANCE)
            assert view.landing_clear(near, far)
            start = view.end(start, move, next(landings))
            dashes += 1
        else:
            end = view.end(start, move, 18 if short else 50)
            assert not view.intervals(start, end)
            start = end
        if dashes == 2:
            break
    assert dashes == 2
    assert ways.step(view, start, goal, (), guard) is None


def test_map_link_does_not_send_a_dash_into_a_new_splash(ways):
    view = LavaView({}, ways.grid)
    start, goal = (12.5, 0), (400, 0)
    assert ways.step(view, start, goal, (), None) == (1, True, False)
    # Covers the landing zone across the whole corridor in this observation.
    splash = ((300, 0, 180),)
    assert ways.step(view, start, goal, splash, None) is None
    assert ways.step(view, start, goal, (), None) == (1, True, False)


def test_short_landing_cannot_remain_in_a_hazard_the_dash_would_escape(ways):
    view = LavaView({}, ways.grid)
    start, goal = (12.5, 0), (400, 0)
    fuse = ((*start, 260),)
    assert ways.grid.zones_clear(start, (start[0] + 420, 0), fuse, escape=True, tight=True)
    assert ways.step(view, start, goal, fuse, None) is None


def test_crossing_is_unused_when_walks_or_landings_fail_live_checks(ways):
    view = LavaView({}, ways.grid)
    assert ways.step(view, (12.5, 0), (400, 0), (), None, first_clear=lambda *args: False) is None
    assert ways.step(view, (100, 0), (400, 0), (), None) is None


@pytest.mark.parametrize("state, button", [
    ("route", IDLE), ("fresh", IDLE), ("cast", CAST), ("own bank", None), ("failed", DASH),
])
def test_policy_uses_bank_links_only_after_stalling_with_no_ordinary_route(ways, state, button, monkeypatch):
    policy = HeuristicPolicy()
    start = 12.5, 0
    enemy = spread_shot(1, 400)
    enemy["y"] = 0
    enemies = [enemy]
    if state == "own bank":
        enemies.append({**enemy, "id": 2, "x": -100, "lastSeen": True})
    obs = island_observation(start[0], enemies, cast_ammo=int(state == "cast"))
    obs["hero"]["y"] = start[1]
    policy._lava_view = LavaView(obs, ways.grid)
    policy._island_stuck_decisions = 0 if state == "fresh" else ISLAND_STALL_DECISIONS
    policy._combat_approach.no_route = state != "route"
    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: 5 if state == "route" else None)
    monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: state == "cast")
    monkeypatch.setattr(policy, "_island_reposition", lambda *args: None)
    targets = nearest_units(obs["hero"], enemies)
    target = next(row for row in targets if row[3]["id"] == 1)
    result = policy._choose_combat(obs, obs["hero"], {"castAmmo": int(state == "cast")}, start,
                                   0, [target], [], [], False, combined=False, adjacent=None,
                                   threats=targets)
    if button is not None:
        assert result[1] == button
    assert policy._island_repositioning == (state == "failed")
    if state == "failed":
        assert policy._lava_unreachable[(enemy["id"], enemy["name"])] == (start, (400, 0))
        assert policy._lava_failed_target is None


def test_narrow_guard_requires_observed_taps_and_does_not_carry_to_ordinary_routes(ways, monkeypatch):
    policy = HeuristicPolicy()
    guard = bank_pulse_reach(1.0)
    policy.configure_bank_pulses(guard)
    start = -180, 0
    enemy = spread_shot(1, 400, 0)
    obs = island_observation(start[0], [enemy])
    obs["room"] = {"name": "B_Test", "depth": 1, "combat": True}
    policy._island_progress_visit = "B_Test", 1
    policy._island_stuck_decisions = ISLAND_STALL_DECISIONS
    policy._lava_view = LavaView(obs, ways.grid)
    policy._following_approach = True
    seen = []

    def planned(view, position, goal, zones, bank_guard, **kwargs):
        seen.append((bank_guard, kwargs["narrow_move"]))
        return 1, False, True

    monkeypatch.setattr(ways, "step", planned)
    target, = nearest_units(obs["hero"], [enemy])
    for _ in range(3):
        policy._cross_lava_bank(obs, start, target, [target])
        policy._previous_position, policy._previous_move, policy._previous_button = start, 1, IDLE
        start = LavaView.end(start, 1, 18)
        policy._observe_island_progress(obs, start)
    assert seen == [(guard, 0)] * 3

    policy._cross_lava_bank(obs, start, target, [target])
    assert seen[-1] == (guard, 1)
    assert policy.bank_pulse_guard < guard
    obs["hero"]["petrified"] = True
    policy.act(obs)
    assert policy.bank_pulse_guard == guard
    assert not policy._lava_bank_taps


def test_blocked_heading_is_not_used_for_a_dash(ways):
    view = LavaView({}, ways.grid)
    result = ways.step(view, (12.5, 0), (400, 0), (), None, blocked={1})
    assert result != (1, True, False)


def test_a_crowded_landing_can_use_another_launch_or_take_the_only_way(ways):
    view = LavaView({}, ways.grid)
    start, goal = (12.5, 0), (400, 0)
    action = ways.step(view, start, goal, (), None, crowded=lambda near, far: abs(near[1]) < 20)
    assert action is not None and action != (1, True, False)
    plan = lava_ways.BankPlan()
    for _ in range(5):
        assert ways.step(view, start, goal, (), None, plan=plan, crowded=lambda near, far: True) == (0, False, False)
    assert ways.step(view, start, goal, (), None, plan=plan, crowded=lambda near, far: True) == (1, True, False)


def test_motivating_pose_crosses_without_prior_tap_evidence(monkeypatch):
    grid = planner.load("B_Combat05")
    if grid is None or lava_ways.for_grid(grid) is None:
        pytest.skip("requires the local B_Combat05 map and built lava ways")
    lava_ways.for_grid.cache_clear()
    ways = lava_ways.for_grid(grid)
    monkeypatch.setattr(grid, "dry_ground", lambda *args: pytest.fail("unexpected runtime flood"))
    # Exercise the bounded search on real geometry without depending on
    # scheduler delays. The separate cold-run timing uses the real clock.
    ticks = iter(range(1_000_000))


    def clock():
        return next(ticks) * 0.00001

    monkeypatch.setattr(heuristic, "perf_counter", clock)
    monkeypatch.setattr(lava_ways, "perf_counter", clock)
    view = LavaView({}, grid)
    start, goal = (4674.4, 7706.5), (3800, 7700)
    here = ways.bank(start)
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    enemy = spread_shot(1, *goal)
    obs = island_observation(start[0], [enemy], cast_ammo=0)
    obs["room"] = {"name": "B_Combat05", "depth": 22, "combat": True}
    policy._island_progress_visit = "B_Combat05", 22
    policy._island_stuck_decisions = ISLAND_STALL_DECISIONS
    policy._lava_view = view
    policy._following_approach = True
    for _ in range(80):
        obs["hero"]["x"], obs["hero"]["y"] = start
        target, = nearest_units(obs["hero"], [enemy])
        action = policy._cross_lava_bank(obs, start, target, [target])
        assert action is not None
        move, button = action
        end = view.end(start, move, 300 if button == DASH else 18 if policy.short_bank_pulse else 50)
        if button == DASH:
            assert view.dash_clear(start, move, 300)
            assert ways.bank(end) != here
            return
        assert not view.intervals(start, end)
        policy._previous_position, policy._previous_move, policy._previous_button = start, move, button
        policy._observe_island_progress(obs, end)
        if policy._lava_bank_saved_guard is not None:
            policy.bank_pulse_guard, policy._lava_bank_saved_guard = policy._lava_bank_saved_guard, None
        start = end
    pytest.fail(f"no certified crossing from the motivating pose, ended at {start}")


def test_selected_launch_survives_a_small_change_in_the_nearest_takeoff(ways):
    view = LavaView({}, ways.grid)
    plan = lava_ways.BankPlan()
    goal = (400, 0)
    assert ways.step(view, (-120, -20), goal, (), None, plan=plan)
    chosen = plan.launch
    assert ways.step(view, (-110, 20), goal, (), None, plan=plan)
    assert plan.launch == chosen


def test_hazard_can_cover_more_than_the_old_nearest_launch_limit(ways):
    start, goal = (-180, 0), (400, 0)
    here, there = ways.bank(start), ways.bank(goal)
    ways.links[here] = tuple((there, (12.5, 0), 1) for _ in range(97)) + ((there, (12.5, 70), 1),)
    plan = lava_ways.BankPlan()
    view = LavaView({}, ways.grid)
    ways.step(view, start, goal, ((300, 0, 30),), None, plan=plan)
    assert plan.launch == ((12.5, 70), 1)


@pytest.mark.parametrize("other, distance", [(3, 18), (1, 5), (0, 0)])
def test_turn_wall_clip_and_cancel_break_tap_evidence(other, distance):
    policy = HeuristicPolicy()
    obs = island_observation(0, [], cast_ammo=0)
    obs["room"] = {"name": "B_Test", "combat": True, "depth": 1}
    policy._island_progress_visit = "B_Test", 1
    policy._following_approach = policy.approach_pulse = policy._island_repositioning = True
    policy._combat_approach.short_bank_pulse = True
    policy._lava_bank_taps.extend((1, 1))
    policy._previous_position = (0, 0)
    policy._lava_bank_tap = other or 1
    policy._previous_move = policy._lava_bank_tap
    policy._previous_button = IDLE
    if other:
        end = LavaView.end((0, 0), other, distance)
    else:
        policy.note_applied_movement(0)
        end = (0, 0)
    policy._observe_island_progress(obs, end)
    assert list(policy._lava_bank_taps) == ([3] if other == 3 else [])


def test_crowded_dash_waits_when_options_scan_hits_deadline(ways, monkeypatch):
    start, goal = (12.5, 0), (400, 0)
    plan = lava_ways.BankPlan()
    call = iter(range(100))
    monkeypatch.setattr(lava_ways, "perf_counter", lambda: 0 if next(call) < 9 else 1)
    assert ways.step(LavaView({}, ways.grid), start, goal, (), None, plan=plan,
                     crowded=lambda near, far: abs(near[1]) < 20) == (0, False, False)
    assert plan.crowded_wait == 1


def test_knock_off_launch_line_ends_tap_in(ways):
    view = LavaView({}, ways.grid)
    start, goal = (-100, 80), (400, 0)
    here, there = ways.bank(start), ways.bank(goal)
    launch = next((point, heading) for bank, point, heading in ways.links[here]
                  if bank == there and heading == 1 and abs(point[1]) < 20)
    plan = lava_ways.BankPlan()
    plan.key, plan.launch = (here, there), launch
    plan.staging = plan.tapping = True
    ways.step(view, start, goal, (), bank_pulse_reach(1.0), plan=plan)
    assert plan.launch == launch and not plan.tapping


@pytest.mark.parametrize("button", [IDLE, DASH])
def test_hit_or_sent_dash_drops_tap_state(button):
    policy = HeuristicPolicy()
    obs = island_observation(0, [])
    obs["hero"]["hp"] = 90
    policy._previous_hp = 100
    room = obs.get("room") or {}
    policy._island_progress_visit = room.get("name"), room.get("depth")
    plan = policy._lava_bank_plan
    policy._lava_bank_plan.tapping = True
    policy._lava_bank_taps.extend((1, 1, 1))
    if button == IDLE:
        policy.act(obs)
    else:
        policy.note_applied_button(button)
    assert not policy._lava_bank_taps
    assert policy._lava_bank_plan is plan and not plan.tapping


def only_launch(ways):
    """A plan at the brink of a bank with one way off it."""
    start, goal = (-30, 0), (400, 0)  # too far off to dash from here
    here, there = ways.bank(start), ways.bank(goal)
    launch = ((44, 0), 1)
    ways.links[here] = ((there, *launch),)
    plan = lava_ways.BankPlan()
    plan.key, plan.launch = (here, there), launch
    return plan, launch, start, goal


def test_failed_tap_in_is_skipped_for_a_while_even_when_it_is_the_only_launch(ways, monkeypatch):
    view = LavaView({}, ways.grid)
    plan, launch, start, goal = only_launch(ways)
    monkeypatch.setattr(LavaView, "walk_clear", lambda self, point, end, limit: end[0] <= point[0])
    for _ in range(2):
        plan.staging = plan.tapping = True
        ways.step(view, start, goal, (), bank_pulse_reach(1.0), plan=plan)
    assert set(plan.skipped) == {launch}
    for _ in range(lava_ways._SKIP - 1):
        assert ways.step(view, start, goal, (), bank_pulse_reach(1.0), plan=plan) is None
    ways.step(view, start, goal, (), bank_pulse_reach(1.0), plan=plan)
    assert not plan.skipped and plan.launch == launch
    plan.skip_launch()
    assert plan.skipped == {launch: 2 * lava_ways._SKIP}  # it failed again: longer


def test_a_shot_in_the_way_of_the_tap_in_does_not_count_against_the_launch(ways):
    view = LavaView({}, ways.grid)
    plan, launch, start, goal = only_launch(ways)
    for _ in range(4):
        plan.staging = plan.tapping = True
        plan.stall = 0
        ways.step(view, start, goal, (), bank_pulse_reach(1.0), plan=plan,
                  first_clear=lambda move, dash: move != 1)
        assert not plan.tapping
    assert not plan.skipped and plan.launch == launch


def test_missed_phase_changes_the_run_up_on_real_b_combat05(monkeypatch):
    grid = planner.load("B_Combat05")
    ways = lava_ways.for_grid(grid) if grid is not None else None
    if ways is None:
        pytest.skip("requires the local B_Combat05 atlas")
    view = LavaView({}, grid)
    start, goal = (4666.4, 7706.5), (3800, 7700)
    here, there = ways.bank(start), ways.bank(goal)
    plan = lava_ways.BankPlan()
    plan.key = here, there
    point, move = min(((point, move) for target, point, move in ways.links[here] if target == there),
                      key=lambda link: math.dist(start, link[0]))
    plan.launch = point, move
    plan.staging = plan.tapping = True
    ticks = iter(range(1_000_000))
    monkeypatch.setattr(lava_ways, "perf_counter", lambda: next(ticks) * 0.00001)
    guard = bank_pulse_reach(1.0)
    assert ways.step(view, start, goal, (), guard, plan=plan, narrow_move=5) == (1, False, False)
    assert plan.run_up != lava_ways._RUN_UP
    start = view.end(start, 1, 50)
    for _ in range(16):
        action = ways.step(view, start, goal, (), guard, plan=plan, narrow_move=5)
        assert action is not None
        move, dash, short = action
        end = view.end(start, move, 300 if dash else 18 if short else 50)
        if dash:
            assert view.dash_clear(start, move, 300)
            assert ways.bank(end) == there
            return
        assert not view.intervals(start, end)
        start = end
    pytest.fail(f"shifted run-up did not reach a certified launch from {start}")


def test_atlas_missing_stale_or_corrupt_cache(monkeypatch, tmp_path):
    directory = tmp_path / "geometry"
    directory.mkdir()
    source = directory / "B_Test.json"
    grid = planner.RoomGrid({"room": "B_Test", "blocking_polygons": [], "gap_polygons": []})
    monkeypatch.setattr(planner, "GEOMETRY_DIR", directory)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    cache = tmp_path / "analysis" / "262" / "lava-ways" / source.name
    cache.parent.mkdir(parents=True)
    source.write_text("{}")
    assert lava_ways.for_grid.__wrapped__(grid) is None
    cache.write_text(json.dumps({"key": lava_ways.cache_key(source), "rows": {}, "links": {}}))
    assert lava_ways.for_grid.__wrapped__(grid) is not None
    source.write_text('{"changed": true}')
    assert lava_ways.for_grid.__wrapped__(grid) is None
    cache.write_text("{broken")
    assert lava_ways.for_grid.__wrapped__(grid) is None


def stalled(ways, position, enemies, decisions):
    policy = HeuristicPolicy()
    obs = island_observation(position[0], enemies)
    obs["hero"]["y"] = position[1]
    policy._lava_view = LavaView(obs, ways.grid)
    policy._island_stuck_decisions = decisions
    return policy, obs, nearest_units(obs["hero"], enemies)


HOVERING = 520, 0  # over the second lava


@pytest.mark.parametrize("mirror", [None, 1500])
def test_the_goal_for_a_hovering_target(ways, mirror):
    def at(x, y=0):
        return planner.transform((x, y), mirror)

    def goal(hero, *enemies):
        policy, _, targets = stalled(ways, at(*hero), [spread_shot(n, *at(*e)) for n, e in enumerate(enemies)], 12)
        policy._lava_view = LavaView({}, ways.grid, mirror)
        target = next(row for row in targets if row[3]["id"] == 0)
        place = policy._lava_bank_goal(ways, ways.bank(hero), target, targets)
        return place and planner.transform(place, mirror)

    assert ways.bank(HOVERING) is None
    beside = goal((12.5, 0), HOVERING, (825, 0))
    assert ways.bank(beside) == ways.bank((400, 0)) and math.dist(beside, HOVERING) < 120
    # An enemy on a bank is the goal itself, whoever hovers nearer.
    assert goal((12.5, 0), (825, 0), HOVERING) == (825, 0)
    # From this bank he can strike it, or fight somebody else.
    assert goal((-340, 0), (90, 0)) is None
    assert goal((12.5, 0), HOVERING, (-340, 0)) is None
    # Nothing dry near it: the enemy nearest to it on a bank he can get to.
    assert goal((12.5, 0), (520, 900), (825, 0), (400, 0)) == (400, 0)
    assert goal((12.5, 0), (520, 900)) is None


def test_a_bank_without_a_link_is_no_goal(ways, monkeypatch):
    monkeypatch.setattr(ways, "links", dict.fromkeys(ways.links, ()))
    policy, _, targets = stalled(ways, (12.5, 0), [spread_shot(1, *HOVERING), spread_shot(2, 825, 0)], 12)
    assert policy._lava_bank_goal(ways, ways.bank((12.5, 0)), targets[0], targets) is None


def test_the_sooner_start_stays_with_the_hovering_target(ways):
    hovering, far = spread_shot(1, *HOVERING), spread_shot(2, 825, 0)
    policy, obs, targets = stalled(ways, (12.5, 0), [hovering, far], 12)
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[0], targets) == (1, DASH)
    assert not policy._lava_bank_stalled
    # The other enemy is two banks on, so this crossing was not for it.
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[1], targets) is None
    # On the next bank the old goal is done with.
    assert not policy._crossing_due((400, 0), nearest_units(obs["hero"], [spread_shot(3, 400, 0)])[0], ())
    assert policy._lava_bank_kept is None


def test_the_goal_is_kept_while_he_is_on_his_way(ways):
    policy, obs, targets = stalled(ways, (12.5, 0), [spread_shot(1, *HOVERING)], 12)
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[0], targets) == (1, DASH)
    kept = policy._lava_bank_kept
    drifted = nearest_units(obs["hero"], [spread_shot(1, 540, 0)])
    policy._island_stuck_decisions = 0  # a few steps of progress on the way
    assert policy._cross_lava_bank(obs, (12.5, 0), drifted[0], drifted) == (1, DASH)
    assert policy._lava_bank_kept == kept


def test_he_strikes_what_hovers_in_reach_before_he_crosses(ways, monkeypatch):
    enemies = [spread_shot(1, 120, 0), spread_shot(2, 400, 0)]
    policy, obs, targets = stalled(ways, (12.5, 0), enemies, ISLAND_STALL_DECISIONS)
    assert ways.bank((120, 0)) is None
    clear = [True]
    monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: clear[0])
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[1], targets) is None
    clear[0] = False
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[1], targets) == (1, DASH)


@pytest.mark.parametrize("enemy, decisions, crosses", [
    (HOVERING, 11, False), (HOVERING, 12, True), ((400, 0), 12, False), ((400, 0), ISLAND_STALL_DECISIONS, True),
])
def test_only_a_hovering_target_brings_the_crossing_forward(ways, enemy, decisions, crosses):
    policy, obs, targets = stalled(ways, (12.5, 0), [spread_shot(1, *enemy)], decisions)
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[0], targets) == ((1, DASH) if crosses else None)


@pytest.mark.parametrize("waiting, skipped, cast, action", [
    (False, False, 0, (5, IDLE)), (True, False, 0, (1, DASH)), (True, True, 0, (5, IDLE)), (True, False, 1, (5, IDLE)),
])
def test_a_crossing_goes_on_when_a_route_comes_back_until_a_launch_has_failed(
        ways, waiting, skipped, cast, action, monkeypatch):
    policy, obs, targets = stalled(ways, (12.5, 0), [spread_shot(1, 400, 0)], 0)
    policy._lava_bank_stalled = waiting
    if skipped:
        policy._lava_bank_plan.skipped[(0, 0), 1] = 60
    policy._combat_approach.no_route = False
    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: 5)
    monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: bool(cast))
    result = policy._choose_combat(obs, obs["hero"], {"castAmmo": cast}, (12.5, 0), 0, targets, [], [], False,
                                   combined=False, adjacent=None, threats=targets)
    assert result[:2] == action


@pytest.fixture
def dead_end():
    """Two banks, with a wall across the first that is open only at the bottom."""
    grid = planner.RoomGrid({
        "room": "B_Test",
        "blocking_polygons": [
            rectangle(-500, -400, 900, -300, 1), rectangle(-500, 300, 900, 400, 2),
            rectangle(-500, -300, -400, 300, 3), rectangle(800, -300, 900, 300, 4),
            rectangle(-20, -300, 20, 150, 5),
        ],
        "gap_polygons": [], "lava_polygons": [rectangle(300, -300, 420, 300, 10)],
    })
    return lava_ways.LavaWays(grid, *lava_ways.build_atlas(grid))


def test_the_way_to_a_launch_is_measured_along_the_bank(dead_end):
    ways = dead_end
    start, launch = (-100, -200), (100, -200)
    field = ways._field(launch, ways.bank(launch))
    assert 700 < ways._walk_left(field, start) < 950
    # Down and round the wall is progress, up into the corner is not.
    assert ways._walk_left(field, (-100, 0)) < ways._walk_left(field, start) < ways._walk_left(field, (-100, -250))
    assert ways._field(launch, ways.bank(launch)) is field


def test_every_launch_is_known_to_its_field(ways, dead_end):
    for atlas in ways, dead_end:
        for bank, links in atlas.links.items():
            for _, point, _ in links:
                assert len(atlas._field(point, bank)) > 25


def test_the_launch_is_chosen_by_the_way_along_the_bank(dead_end):
    ways, plan = dead_end, lava_ways.BankPlan()
    ways.step(LavaView({}, ways.grid), (-100, -250), (600, -200), (), None, plan=plan)
    assert plan.launch[0][1] > 0  # below the wall; the nearest in a straight line lie behind it


def test_he_walks_round_the_wall_to_the_launch_and_keeps_it(dead_end, monkeypatch):
    """Handoff 276: the straight line to the launch led him into a dead end."""
    ways, plan = dead_end, lava_ways.BankPlan()
    # Only launches behind the wall, and the same small search on every machine.
    monkeypatch.setattr(ways, "links", {bank: tuple(link for link in links if link[1][1] < -200)
                                        for bank, links in ways.links.items()})
    assert ways.links[ways.bank((-100, -250))]
    clock = [0.0]

    def tick():
        clock[0] += 0.0001
        return clock[0]

    monkeypatch.setattr(lava_ways, "perf_counter", tick)
    view = LavaView({}, ways.grid)
    position, launches = (-100, -250), set()
    for _ in range(60):
        move, dash, short = ways.step(view, position, (600, -200), (), None, plan=plan)
        if dash:
            break
        launches.add(plan.launch)
        position = view.end(position, move, 50)
        assert ways.grid.terrain_step_clear(position, position)
    assert dash and position[0] > 20 and len(launches) == 1
    assert not plan.skips  # he gained ground all the way, though not in a straight line


# From here the shortest dash ends some 40 units short of the second bank (handoff 277).
SHORT = -80, 0


def test_a_landing_may_be_a_little_short_of_the_bank_but_not_far(ways):
    view = LavaView({}, ways.grid)
    distance = planner.LAVA_DASH_DISTANCE
    assert not view.dash_clear(SHORT, 1, distance) and view.wade_clear(SHORT, 1, distance)
    assert view.intervals(*[view.landing_span(SHORT, 1, distance)[0]] * 2)
    assert not view.wade_clear((-150, 0), 1, distance)  # 110 units short
    assert not view.wade_clear(SHORT, 3, distance)  # into the wall
    assert not view.wade_clear(SHORT, 1, distance, ((250, 0, 60, 1.0),))
    # A pool that grows beside the landing: as much room as at a dry dash.
    edge = navigation.MAGMA_RADIUS * navigation.MAGMA_Y_SCALE
    for y, clear in (edge + planner.HERO_RADIUS - 5, False), (edge + planner.HERO_RADIUS + 5, True):
        pool = LavaView({}, ways.grid, magma=((250, y),))
        assert pool.wade_clear(SHORT, 1, distance) == clear


def test_only_a_wet_crossing_leaves_from_further_back(ways):
    view, here = LavaView({}, ways.grid), ways.bank(SHORT)
    closer = {ways.bank((400, 0))}
    assert 0 < ways._soft_landing(SHORT, 1, here, closer) <= lava_ways._WET
    assert ways._soft_landing((-150, 0), 1, here, closer) is None
    assert ways._soft_landing((12.5, 0), 5, here, closer) is None  # back onto his own bank
    assert ways.step(view, SHORT, (400, 0), (), None, wet=True) == (1, True, False)
    assert ways.step(view, SHORT, (400, 0), (), None)[1] is False
    # A dry launch at hand is still the better one.
    assert ways.step(view, (12.5, 0), (400, 0), (), None, wet=True) == (1, True, False)
    # Too far back he walks up first.
    move, dash, _ = ways.step(view, (-320, 0), (400, 0), (), None, wet=True)
    assert move in (8, 1, 2) and not dash


def test_the_field_leads_to_the_nearest_wet_launch(ways):
    here, closer = ways.bank(SHORT), {ways.bank((400, 0))}
    field = ways._soft_field(here, closer)
    launches = [cell for cell, left in field.items() if not left]
    assert launches and all(any(ways._soft_landing(planner.centre(cell), move, here, closer) is not None
                                for move in range(1, 9)) for cell in launches)
    assert ways._walk_left(field, (-320, 0)) > 150 > 100 > ways._walk_left(field, (-140, 0)) > 0
    # The first dry launch is some 60 units further on.
    assert min(planner.centre(cell)[0] for cell in launches) < -60 and ways.step(
        LavaView({}, ways.grid), (-60, 0), (400, 0), (), None)[1] is False


def test_no_wet_landing_from_which_the_nearest_shore_is_his_own(ways, monkeypatch):
    here, closer = ways.bank(SHORT), {ways.bank((400, 0))}
    assert ways._soft_landing(SHORT, 1, here, closer)
    label, landing = ways._label, planner.cell_at(SHORT[0] + 225, 20)
    monkeypatch.setattr(ways, "_label", lambda cell: here if cell == landing else label(cell))
    assert ways._soft_landing(SHORT, 1, here, closer) is None


def test_no_wet_landing_before_a_strip_that_ends_at_once(ways, monkeypatch):
    here, closer = ways.bank(SHORT), {ways.bank((400, 0))}
    label = ways._label
    monkeypatch.setattr(ways, "_label", lambda cell: None if 9 <= cell[0] < 12 else label(cell))
    assert ways._soft_landing(SHORT, 1, here, closer) is None


def test_two_pools_with_a_chink_between_them_are_one_on_the_way_out():
    def grid(second):
        return planner.RoomGrid({"room": "B_Test", "blocking_polygons": [], "gap_polygons": [], "lava_polygons": [
            rectangle(-400, -300, 20, 300, 1), rectangle(second, -300, second + 30, 300, 2)]})

    assert (55, 1) in [(round(d), m) for d, m in LavaView({}, grid(25)).escapes((0, 0), 105)]
    # With room to stand between them he would step from one into the other.
    assert 1 not in [m for _, m in LavaView({}, grid(60)).escapes((0, 0), 105)]


def apart(ways, seconds, health=100, position=SHORT):
    policy, obs, targets = stalled(ways, position, [spread_shot(1, 400, 0)], 0)
    obs["hero"]["hp"], obs["hud"] = health, True
    policy._game_now = 50.0
    policy._lava_apart_at, policy._lava_apart_bank = 50.0 - seconds, ways.bank(position)
    return policy, obs, targets


@pytest.mark.parametrize("seconds, health, crosses", [
    (heuristic._LAVA_APART - 0.1, 100, False), (heuristic._LAVA_APART, 100, True),
    (heuristic._LAVA_APART, heuristic._WADE_HEALTH, False),
])
def test_after_seconds_apart_he_takes_a_wet_crossing_if_he_can_afford_it(ways, seconds, health, crosses):
    policy, obs, targets = apart(ways, seconds, health)
    step = policy._cross_lava_bank(obs, SHORT, targets[0], targets)
    assert (step == (1, DASH)) == crosses and policy.wading == (1 if crosses else 0)


def test_he_does_not_leave_somebody_on_his_own_bank(ways):
    policy, obs, _ = apart(ways, 60)
    near = [spread_shot(1, 400, 0), spread_shot(2, -360, 0)]
    targets = nearest_units(obs["hero"], near)
    assert policy._cross_lava_bank(obs, SHORT, targets[0], targets) is None
    near[1]["lastSeen"] = 5
    targets = nearest_units(obs["hero"], near)
    target = next(row for row in targets if row[3]["id"] == 1)
    assert policy._cross_lava_bank(obs, SHORT, target, targets) == (1, DASH)


def test_a_dry_dash_is_not_marked_as_wading(ways):
    policy, obs, targets = apart(ways, 60, position=(12.5, 0))
    assert policy._cross_lava_bank(obs, (12.5, 0), targets[0], targets) == (1, DASH)
    assert policy.wading == 0


def test_a_wet_launch_he_cannot_get_to_is_given_up_for_a_while(ways, monkeypatch):
    policy, obs, targets = apart(ways, 60, position=(-320, 0))
    decisions = 0
    while policy._lava_apart(ways.bank(SHORT), targets):
        policy._cross_lava_bank(obs, (-320, 0), targets[0], targets)  # something holds him back
        decisions += 1
        assert decisions <= lava_ways._SOFT_STALL + 1
    assert decisions == lava_ways._SOFT_STALL + 1
    policy._game_now += heuristic._WADE_REST
    assert policy._lava_apart(ways.bank(SHORT), targets)


def test_the_meant_wet_dash_reaches_the_unstick_wrapper_and_ends_with_the_decision(monkeypatch):
    base = HeuristicPolicy()
    policy = UnstickPolicy(base)
    base.wading = 1
    assert policy.wading == 1
    policy.act({"hero": {}, "enemies": []})
    assert policy.wading == base.wading == 0


def test_the_seconds_apart_begin_anew_on_the_next_bank_and_with_a_hit(ways):
    policy, obs, targets = apart(ways, 60)
    assert policy._crossing_due(SHORT, targets[0], targets)
    assert not policy._crossing_due((250, 0), targets[0], targets)
    policy, obs, targets = apart(ways, 60)
    obs["room"] = {"name": "B_Test", "depth": 1, "combat": True}
    policy._island_progress_visit = "B_Test", 1
    for health in 1.0, 0.8:
        obs["enemies"][0]["hpFrac"] = health
        policy._observe_island_progress(obs, SHORT)
    assert policy._lava_apart_at == 50.0


def test_the_later_checks_let_only_the_meant_dash_land_wet(ways, monkeypatch):
    policy, obs, _ = apart(ways, 60)
    policy._lava_failed_target = None
    for wading, kept in (0, False), (1, True), (2, False):
        policy.wading = wading
        assert (policy._guard_lava(obs, SHORT, 1, DASH, 0, None) == (1, DASH)) == kept

    navigator = Navigator({}, {})
    monkeypatch.setattr(navigator._lava_alignment, "terrain_view", lambda obs: (None, ways.grid, (True, None)))
    obs["room"] = {"name": "B_Test", "depth": 1, "combat": True}
    for frame, (wading, kept) in enumerate([(0, False), (1, True)]):
        applied = navigator.adjust((1, DASH, 0), obs, frame=2 * frame, paused=True, wading=wading)
        assert (tuple(applied[:2]) == (1, DASH)) == kept
    assert "wading" in vars(HeuristicPolicy())
