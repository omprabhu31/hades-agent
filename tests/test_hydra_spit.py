"""Handoff 184A: the Lavamaker spits from the dart pose."""

import math

from agent.env.actions import DASH
from agent.policy import HeuristicPolicy
from test_hydra import MAIN, POSE, step


LAVAMAKER = MAIN | {"name": "HydraHeadImmortalLavamaker", "y": -200}


def spit(policy, head=LAVAMAKER, hero=(0, 0)):
    """The drawn charge, then three lobs 0.1 s apart."""
    actions = [step(policy, hero, head | {"windup": {"name": POSE, "ago": age}}) for age in (0.6, 0.7, 0.8, 0.9)]
    return actions + [step(policy, hero, head | {"firedAgo": 0.05}) for _ in range(3)]


def test_a_lavamakers_spit_is_neither_darts_nor_a_slam():
    policy = HeuristicPolicy()
    actions = spit(policy)
    assert not policy._hydra_darts and policy._hydra_heads[1].slam == -math.inf
    assert not any(button == DASH for _, button, _ in actions)


def test_the_hero_does_not_stand_against_a_head_that_spits_at_him():
    def hug(name):
        policy, head = HeuristicPolicy(), LAVAMAKER | {"name": name}
        step(policy, (0, 0), head | {"windup": {"name": POSE, "ago": 1.3}})
        return policy._hydra_hug((0, 0), 0.0, [], [(200, 0, -200, head)], [], lambda action, **_: None)
    assert hug("HydraHeadImmortal") is not None and hug("HydraHeadImmortalLavamaker") is None


def test_a_slam_that_cuts_a_spit_short_is_still_dodged():
    policy = HeuristicPolicy()
    spit(policy)
    for age in (0.15, 0.25, 0.35, 0.45, 0.55, 0.65):
        step(policy, (0, 0), LAVAMAKER | {"firedAgo": age})
    assert step(policy, (0, 0), LAVAMAKER | {"firedAgo": 0.05})[1] == DASH


def test_a_first_lob_timed_just_before_the_last_pose_row_is_no_slam():
    policy = HeuristicPolicy()
    for age in (0.7, 0.8, 0.9):
        step(policy, (0, 0), LAVAMAKER | {"windup": {"name": POSE, "ago": age}})
    step(policy, (0, 0), LAVAMAKER | {"firedAgo": 0.11})  # the rows are 0.1 s apart
    assert policy._hydra_heads[1].slam == -math.inf
