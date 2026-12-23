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


def step(approach, position, *, enemy=None, infer_stalls=False):
    """One decision whose movement the game then applied."""
    enemy = enemy or spread_shot(1, 425)
    obs = island_observation(position[0], [enemy], cast_ammo=0)
    obs["hero"]["y"] = position[1]
    action = approach.move(obs, position, enemy, 240, False, infer_stalls=infer_stalls, island=True)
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
