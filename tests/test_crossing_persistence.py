"""Handoff 172: a dodge or a hit does not cost the hero its certified crossing."""
import math

import pytest

from agent.env import navigation
from agent.env.actions import DASH
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy
from test_asphodel_crossings import island_grid
from test_bc05_combat_approach import island_observation, spread_shot

CROSSING = planner.Leg((312.5, 12.5), (12.5, 12.5))
KEY = (1, "SpreadShotUnit")


@pytest.fixture
def bank(monkeypatch):
    """A split island whose search finds `bank.route` at once and counts its searches."""
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    grid.searches, grid.route = [], [CROSSING]

    def search(start, *args, **kwargs):
        grid.searches.append(start)
        yield grid.route

    monkeypatch.setattr(grid, "combat_search", search)
    return grid


def step(approach, position, *, enemy=None, infer_stalls=False, replan=False, room="B_Test"):
    """One decision whose movement the game then applied."""
    enemy = enemy or spread_shot(1, 425)
    obs = island_observation(position[0], [enemy], cast_ammo=0)
    obs["hero"]["y"] = position[1]
    obs["room"]["name"] = room
    action = approach.move(obs, position, enemy, 240, False, infer_stalls=infer_stalls, island=True,
                           replan=replan)
    if isinstance(action, int):
        approach.record_move(position, action)
    return action


def no_launch(monkeypatch):
    monkeypatch.setattr(navigation.LavaView, "dash_clear", lambda *args: False)
    monkeypatch.setattr(navigation.CombatApproach, "_bank_pulse", staticmethod(lambda *args: None))


def play(policy, monkeypatch, decisions):
    """Run act() with `decisions` in turn: "walk", "dodge" (after the approach moved) or "reflex" (before it)."""
    kinds = iter(decisions)

    def choose(raw_obs, hero, hud, position):
        kind, enemy = next(kinds), raw_obs["enemies"][0]
        if kind != "reflex":
            policy._combat_approach.move(raw_obs, position, enemy, 240, False, infer_stalls=False, island=True)
        policy._following_approach = kind == "walk"
        policy.reflex_movement = kind != "walk"
        return 1, 0, 0

    monkeypatch.setattr(policy, "_choose", choose)
    for _ in decisions:
        policy.act({**island_observation(-100, [spread_shot(1, 425)], cast_ammo=0), "elapsed_frames": 5})


@pytest.mark.parametrize("dodge", ["dodge", "reflex"])
def test_a_dodge_does_not_search_for_the_crossing_again(bank, monkeypatch, dodge):
    no_launch(monkeypatch)
    policy = HeuristicPolicy(infer_stalls=False)
    play(policy, monkeypatch, ["walk", dodge, dodge, "walk", dodge, "walk"])
    approach = policy._combat_approach
    assert len(bank.searches) == 1
    assert CROSSING in approach._legs
    assert not approach.no_route and not approach._island_failures


def test_a_takeoff_step_replaced_by_a_dodge_is_not_an_attempt(bank, monkeypatch):
    no_launch(monkeypatch)
    policy = HeuristicPolicy(infer_stalls=False)
    play(policy, monkeypatch, ["walk"] + ["dodge"] * (navigation.MAX_BANK_APPROACH_DECISIONS + 2))
    assert policy._combat_approach._bank_attempts == {KEY: 1}
    assert not policy._combat_approach._island_failures


def test_dodges_do_not_take_back_attempts_that_were_sent(bank, monkeypatch):
    """A crossing that never launches is still given up after its attempts."""
    no_launch(monkeypatch)
    monkeypatch.setattr(navigation, "MAX_BANK_APPROACH_DECISIONS", 4)
    policy = HeuristicPolicy(infer_stalls=False)
    play(policy, monkeypatch, ["walk", "reflex", "walk", "dodge", "walk", "reflex", "walk"])
    approach = policy._combat_approach
    assert approach._bank_attempts == {KEY: 4} and not approach._island_failures
    play(policy, monkeypatch, ["reflex", "walk"])
    assert approach.no_route and KEY in approach._island_failures and not approach._legs
    play(policy, monkeypatch, ["reflex", "walk", "dodge", "walk"])
    assert approach.no_route and len(bank.searches) == 1


def test_a_route_against_a_wall_still_fails_after_a_dodge(bank):
    bank.route = [planner.Leg((-40, 12.5)), CROSSING]
    approach, pose = navigation.CombatApproach(), (-300, 12.5)
    step(approach, pose, infer_stalls=True)
    approach.pause()
    for _ in range(navigation.STALLS_TO_PLAN):
        assert step(approach, pose, infer_stalls=True)
    assert step(approach, pose, infer_stalls=True) is None
    assert approach.no_route and KEY in approach._island_failures
    approach.pause()
    assert step(approach, pose, infer_stalls=True) is None
    assert len(bank.searches) == 1


def test_knockback_is_not_a_wall(bank):
    bank.route = [planner.Leg((-40, 12.5)), CROSSING]
    approach = navigation.CombatApproach()
    for x in (-300, -330, -360, -390):  # carried back against every step
        assert step(approach, (x, 12.5), infer_stalls=True)
        assert approach._last_move is not None
    assert CROSSING in approach._legs
    assert not approach._island_failures and not approach.no_route


def test_a_paused_crossing_is_dropped_when_the_ground_or_the_target_changes(bank):
    approach = navigation.CombatApproach()
    step(approach, (-100, 12.5))
    approach.pause()
    # Another enemy: its own search, not this one's route.
    step(approach, (-100, 12.5), enemy=spread_shot(2, 425))
    assert len(bank.searches) == 2
    # The hero was carried across: the near-bank takeoff is out of reach.
    approach = navigation.CombatApproach()
    step(approach, (-300, 12.5))
    approach.pause()
    bank.route = [planner.Leg((400, 12.5))]
    step(approach, (320, 12.5), enemy=spread_shot(1, 700))
    assert CROSSING not in approach._legs
    assert not approach._island_failures


def test_a_paused_crossing_yields_to_a_blast_on_its_landing(bank, monkeypatch):
    approach = navigation.CombatApproach()
    step(approach, (-100, 12.5))
    approach.pause()
    bank.route = None
    blast = (CROSSING.point[0], CROSSING.point[1], 60)
    monkeypatch.setattr(planner, "combat_zones", lambda obs: ((blast,), ()))
    action = step(approach, (-100, 12.5))
    assert not (isinstance(action, tuple) and action[1] == DASH)
    assert CROSSING not in approach._legs


def adopted(bank, position=(-300, 12.5), legs=(CROSSING,)):
    approach = navigation.CombatApproach()
    bank.route = list(legs)
    step(approach, position)
    assert approach._legs == tuple(legs) or approach._legs == list(legs)
    return approach


WALLED = planner.Leg((-600, 300))  # inside the wall below the island


def test_a_waypoint_out_of_reach_gives_way_to_a_later_one(bank):
    approach = adopted(bank)
    approach._legs = (WALLED, CROSSING)
    assert step(approach, (-300, 12.5))
    assert approach._legs == (CROSSING,)
    assert len(bank.searches) == 1 and not approach._island_failures


@pytest.mark.parametrize("before, failed", [((-300, 12.5), True),  # one ordinary step
                                            ((-450, 12.5), False),  # carried on, over 105 units
                                            ((-280, 12.5), False)])  # carried back
def test_only_a_throw_excuses_a_route_that_is_out_of_reach(bank, before, failed):
    approach = adopted(bank)
    approach._legs = (WALLED,)
    approach.record_move(before, 1)
    step(approach, (-300, 12.5))
    assert (KEY in approach._island_failures) == failed
    assert len(bank.searches) == (1 if failed else 2)


def test_a_sideways_throw_is_no_stall_and_a_forward_one_ends_the_count(bank):
    approach = adopted(bank, (-300, -40))
    approach._stalls = 1
    approach.record_move((-300, -150), 1)
    step(approach, (-300, -40), infer_stalls=True)
    assert approach._stalls == 1 and not approach._island_failures
    approach.record_move((-450, -40), 1)
    step(approach, (-300, -40), infer_stalls=True)
    assert approach._stalls == 0


def test_a_backward_step_is_still_a_stall_without_lava(bank):
    approach = adopted(bank)
    bank.lava_ids = set()
    approach.record_move((-270, 12.5), 1)
    step(approach, (-300, 12.5), infer_stalls=True)
    assert approach._stalls == 1


def test_a_replan_takes_a_new_route(bank, monkeypatch):
    for blast in (False, True):
        approach = adopted(bank)
        approach.pause()
        with monkeypatch.context() as patch:
            if blast:
                patch.setattr(planner, "combat_zones", lambda obs: (((-300, 12.5, 40),), ((-300, 12.5, 40),)))
            searched = len(bank.searches)
            step(approach, (-300, 12.5), replan=True)
        assert approach._paused_route is None
        assert len(bank.searches) == searched + (not blast)
        assert not approach._island_failures


def test_a_paused_crossing_waits_until_the_hero_has_left_a_blast(bank, monkeypatch):
    approach = adopted(bank)
    approach.pause()
    with monkeypatch.context() as patch:
        patch.setattr(planner, "combat_zones", lambda obs: (((-300, 12.5, 40),), ((-300, 12.5, 40),)))
        step(approach, (-300, 12.5))
        assert not approach._legs and approach._paused_route is not None
    step(approach, (-300, 12.5))
    assert CROSSING in approach._legs and len(bank.searches) == 1


@pytest.mark.parametrize("change", [{"enemy": spread_shot(2, 425)}, {"room": "B_Other"}])
def test_a_paused_crossing_is_not_resumed_elsewhere(bank, monkeypatch, change):
    approach = adopted(bank)
    approach.pause()
    step(approach, (-300, 12.5), **change)
    assert len(bank.searches) == 2 and approach._paused_route is None
    # In a blast too, where no route could be resumed or searched for.
    approach.pause()
    monkeypatch.setattr(planner, "combat_zones", lambda obs: (((-300, 12.5, 40),), ((-300, 12.5, 40),)))
    step(approach, (-300, 12.5), enemy=spread_shot(3, 425))
    assert approach._paused_route is None


def test_a_resumed_crossing_out_of_reach_is_searched_for_again_not_failed(bank):
    approach = adopted(bank)
    approach.pause()
    approach._paused_route = approach._paused_route[0], (planner.Leg((400, 12.5), (320, 12.5)),)
    step(approach, (-300, 12.5))
    assert len(bank.searches) == 2 and not approach._island_failures


def test_the_enemy_of_a_paused_crossing_stays_the_target(bank):
    approach = adopted(bank)
    approach.pause()
    assert approach.following(spread_shot(1, 425))
    assert not approach.following(spread_shot(2, 425))


def test_a_pause_does_not_last_for_ever(bank):
    approach = adopted(bank)
    for paused in range(navigation.MAX_ROUTE_PAUSE_DECISIONS + 1):
        approach.pause()
        assert approach._paused_route is not None
        approach.new_decision()
    assert approach._paused_route is None


def test_resuming_on_the_way_costs_a_slice_and_ends_with_the_allowance(bank):
    approach = adopted(bank)
    for _ in range(navigation.MAX_ISLAND_SEARCH_SLICES):
        approach.pause()
        step(approach, (-300, 12.5))
        assert CROSSING in approach._legs
    assert approach._island_search_slices == navigation.MAX_ISLAND_SEARCH_SLICES + 1
    approach.pause()
    step(approach, (-300, 12.5))
    assert approach.no_route and not approach._legs
    assert len(bank.searches) == 1


def test_a_crossing_broken_up_by_dodges_on_the_way_is_given_up(bank, monkeypatch):
    """The hero gains 210 units, is dodged back, and never gets near the takeoff."""
    policy = HeuristicPolicy(infer_stalls=False)
    approach = policy._combat_approach
    xs = [-600, -530, -460, -390]
    turn = iter(range(10**6))
    given_up = []

    def choose(raw_obs, hero, hud, position):
        i = next(turn) % len(xs)
        policy._following_approach = i < len(xs) - 1
        policy.reflex_movement = not policy._following_approach
        if policy.reflex_movement:
            return 5, 0, 0
        replan = policy._island_idle_decisions >= navigation.ISLAND_STALL_DECISIONS
        move = approach.move(raw_obs, position, raw_obs["enemies"][0], 240, False, infer_stalls=False,
                             island=True, replan=replan)
        given_up.append(approach.no_route)
        if move:
            approach.record_move(position, move)
        return move or 0, 0, 0

    monkeypatch.setattr(policy, "_choose", choose)
    for i in range(400):
        policy.act({**island_observation(xs[i % len(xs)], [spread_shot(1, 425)], cast_ammo=0),
                    "elapsed_frames": 5})
    assert any(given_up)


def test_at_the_bank_the_attempts_bound_a_resumed_crossing(bank, monkeypatch):
    no_launch(monkeypatch)
    approach = adopted(bank, (-100, 12.5))
    slices = approach._island_search_slices
    for _ in range(navigation.MAX_BANK_APPROACH_DECISIONS - 1):
        approach.new_decision()
        approach.pause()
        step(approach, (-100, 12.5))
    assert approach._bank_attempts == {KEY: navigation.MAX_BANK_APPROACH_DECISIONS}
    assert approach._island_search_slices == slices
    approach.new_decision()
    approach.pause()
    step(approach, (-100, 12.5))
    assert approach.no_route and KEY in approach._island_failures


def test_a_resumed_crossing_that_fails_its_checks_keeps_its_attempts(bank, monkeypatch):
    no_launch(monkeypatch)
    blast = (CROSSING.point[0], CROSSING.point[1], 60)
    for resumed in (True, False):
        approach = adopted(bank, (-100, 12.5))
        approach._bank_attempts[KEY] = 20
        if resumed:
            approach.new_decision()
            approach.pause()
        with monkeypatch.context() as patch:
            patch.setattr(planner, "combat_zones", lambda obs: ((blast,), ()))
            patch.setattr(bank, "combat_search", lambda *args, **kwargs: iter([planner.SEARCH_PENDING]))
            step(approach, (-100, 12.5))
        assert approach._bank_attempts.get(KEY, 0) == (20 if resumed else 0)


def test_an_interrupt_leaves_nothing_for_a_pause_to_take_back(bank, monkeypatch):
    no_launch(monkeypatch)
    approach = adopted(bank, (-100, 12.5))
    assert approach._bank_attempts == {KEY: 1}
    approach.interrupt()
    approach.pause()
    assert approach._bank_attempts == {KEY: 1}


def test_rejoin_needs_a_clear_way_to_a_lava_walk():
    grid = island_grid()
    legs = (planner.Leg((312.5, 12.5), (12.5, 12.5), lava_walk=True),)
    blast = ((-60, 12.5, 40),)
    rejoin = navigation.CombatApproach._rejoin
    assert rejoin(grid, (-150, 12.5), legs, (), 210) == legs
    assert rejoin(grid, (-150, 12.5), legs, blast, 210) == ()
    assert rejoin(grid, (-150, 12.5), (CROSSING,), blast, 210) == (CROSSING,)


def test_rejoin_takes_the_furthest_waypoint_in_reach_and_never_passes_the_crossing():
    grid = island_grid()
    near, bend, beyond = planner.Leg((-600, 12.5)), planner.Leg((-300, 12.5)), planner.Leg((425, 12.5))
    legs = (near, bend, CROSSING, beyond)
    rejoin = navigation.CombatApproach._rejoin
    assert rejoin(grid, (-280, 12.5), legs, (), 210) == (CROSSING, beyond)
    blast = ((-60, 12.5, 60),)
    assert rejoin(grid, (-280, 12.5), legs, blast, 210) == (bend, CROSSING, beyond)
    assert rejoin(grid, (320, 12.5), legs, (), 210) == ()
    assert math.dist((-280, 12.5), CROSSING.takeoff) > 210
