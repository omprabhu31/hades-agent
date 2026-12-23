"""Handoff 184B: the side Slammer's slam and bite."""

import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import LavaView
from agent.policy import HeuristicPolicy
from test_hydra import MAIN, step


def side_attack(policy, moves, *, name="HydraHeadSlammer", hero=(0, 0), start=(-200, 0), ages=(0.03, 0.14, 0.25)):
    """The side head waits, fires, and at each age stands `moves` units closer to the hero."""
    main = MAIN | {"x": 1500, "y": 0, "los": True, "hpFrac": 0.6}
    row = {"id": 9, "name": name, "boss": False, "hpFrac": 1, "angle": 0}
    for _ in range(3):
        step(policy, hero, row | {"x": start[0], "y": start[1]}, main)
    return [step(policy, hero, row | {"x": start[0] + moved, "y": start[1], "firedAgo": age}, main)
            for age, moved in zip(ages, moves)]


@pytest.mark.parametrize("moves", [(0, 0, 0), (5, 60, 110), (0, -10, -10)])
def test_dashes_out_of_a_side_heads_slam(moves):
    policy = HeuristicPolicy()
    actions = side_attack(policy, moves)
    assert actions[1][1] == DASH and policy._hydra_heads[9].slam > 0
    move = actions[1][0]
    end = LavaView.end((0, 0), move, HeuristicPolicy().config.dash_distance)
    assert math.hypot(end[0] + 200, end[1] / 0.55) > 510  # out of the blast


@pytest.mark.parametrize("moves", [(-40, -106, -120), (-20, -70, -80)])
def test_a_side_heads_bite_is_no_slam(moves):
    policy = HeuristicPolicy()
    actions = side_attack(policy, moves)
    assert not any(button == DASH for _, button, _ in actions)
    assert policy._hydra_heads[9].slam == -math.inf


def test_a_bite_first_seen_when_already_pulled_back_is_no_slam():
    policy = HeuristicPolicy()
    side_attack(policy, (-121, -122, -122), ages=(0.1, 0.2, 0.3))
    assert policy._hydra_heads[9].slam == -math.inf


def test_a_slam_first_seen_late_is_dodged_at_once():
    assert side_attack(HeuristicPolicy(), (15,), ages=(0.15,))[0][1] == DASH


def test_only_the_slammer_slams():
    for name in ("HydraHeadSummoner", "HydraHeadDartmaker", "HydraHeadLavamaker"):
        policy = HeuristicPolicy()
        side_attack(policy, (0, 0, 0), name=name)
        assert policy._hydra_heads[9].slam == -math.inf


def test_the_snap_and_the_landing_open_no_new_slam():
    policy = HeuristicPolicy()
    side_attack(policy, (-40, -106, -110, -110, -110, -110, -110, -110, 0, 40),
                ages=(0.03, 0.14, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.03, 0.14))
    assert policy._hydra_heads[9].slam == -math.inf
    policy = HeuristicPolicy()
    side_attack(policy, (0, 30, 60, 60, 60, 60, 60, 60, 60),
                ages=(0.03, 0.14, 0.25, 0.35, 0.45, 0.53, 0.02, 0.13, 0.24))
    head = policy._hydra_heads[9]
    assert head.landed == (-140, 0) and policy._game_now - head.slam > 0.7


def test_a_side_slam_hidden_by_one_long_decision_still_counts():
    policy = HeuristicPolicy()
    side_attack(policy, (0, 80), ages=(0.03, 0.02))
    head = policy._hydra_heads[9]
    assert head.slam > 0 and head.landed == (-120, 0)


def test_a_bite_hidden_by_one_long_decision_is_no_slam():
    policy = HeuristicPolicy()
    side_attack(policy, (0,))
    row = {"id": 9, "name": "HydraHeadSlammer", "boss": False, "hpFrac": 1, "angle": 0, "x": -190, "y": 0}
    step(policy, (0, 0), row | {"firedAgo": 0.05}, MAIN | {"x": 1500, "y": 0}, frames=17)  # the snap, 0.8 s on
    step(policy, (0, 0), row | {"firedAgo": 0.15}, MAIN | {"x": 1500, "y": 0})
    assert policy._hydra_heads[9].slam == -math.inf
