"""Fallback between dry banks after combat routing stalls (handoff 262)."""
import pytest

from agent.env.actions import CAST, DASH, IDLE
from agent.env.combat import bank_pulse_reach
from agent.env.navigation import ISLAND_STALL_DECISIONS, LavaView
from agent.env.observations import nearest_units
from agent.macro import planner
from agent.policy import lava_ways
from agent.policy.heuristic import HeuristicPolicy
from test_bc05_combat_approach import island_observation, spread_shot


def rectangle(left, top, right, bottom, object_id):
    return {"id": object_id, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


@pytest.fixture
def ways():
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
    result = lava_ways.for_grid(grid)
    result.scan((0, 0), seconds=float("inf"))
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
        seen.append(bank_guard)
        return 1, False, True

    monkeypatch.setattr(ways, "step", planned)
    target, = nearest_units(obs["hero"], [enemy])
    for _ in range(3):
        policy._cross_lava_bank(obs, start, target, [target])
        policy._previous_position, policy._previous_move, policy._previous_button = start, 1, IDLE
        start = LavaView.end(start, 1, 18)
        policy._observe_island_progress(obs, start)
    assert seen == [guard] * 3

    policy._cross_lava_bank(obs, start, target, [target])
    assert seen[-1] < guard
    assert policy.bank_pulse_guard == seen[-1]
    policy._previous_position = start
    policy._observe_island_progress(obs, LavaView.end(start, 1, guard))
    assert policy.bank_pulse_guard == guard
    assert not policy._lava_bank_taps
