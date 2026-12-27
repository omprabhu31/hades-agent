"""The bite of the Hydra's side heads: it pulls back, then snaps 0.8 s after its cue (handoff 297)."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import LavaView
from agent.policy import HeuristicPolicy
from test_hydra import MAIN, step

SIDE = ("HydraHeadSummoner", "HydraHeadDartmaker", "HydraHeadLavamaker", "HydraHeadSlammer", "HydraHeadWavemaker")
AGES = (0.03, 0.14, 0.25, 0.36, 0.47, 0.58, 0.69, 0.80, 0.91)


def attack(policy, pull, *, name=SIDE[0], hero=(0, 0), start=(-180, 0), angle=0, ages=AGES):
    """The head waits, fires, stands `pull` further from him from the second look on."""
    main = MAIN | {"x": 1500, "y": 0, "los": True, "hpFrac": 0.6}
    row = {"id": 9, "name": name, "boss": False, "hpFrac": 1, "angle": angle}
    for _ in range(3):
        step(policy, hero, row | {"x": start[0], "y": start[1]}, main)
    return [step(policy, hero, row | {"x": start[0] - (pull if age > 0.05 else pull / 3), "y": start[1], "firedAgo": age}, main)
            for age in ages]


@pytest.mark.parametrize("name", SIDE)
def test_he_dashes_out_of_a_bite_just_before_it_snaps(name):
    policy = HeuristicPolicy()
    actions = attack(policy, 110, name=name)
    dashes = [age for age, (_, button, _) in zip(AGES, actions) if button == DASH]
    assert dashes and 0.57 <= dashes[0] <= 0.7
    move = actions[AGES.index(dashes[0])][0]
    x, y = LavaView.end((0, 0), move, policy.config.dash_distance)
    assert abs(y) > 150 or not -50 <= x + 290 <= 300  # beside the jaws, behind them or out of their reach


@pytest.mark.parametrize("name", SIDE[:3])
def test_a_head_that_does_not_pull_back_does_not_bite(name):
    policy = HeuristicPolicy()
    assert not any(button == DASH for _, button, _ in attack(policy, 0, name=name))
    assert policy._hydra_heads[9].snap == -math.inf


@pytest.mark.parametrize("scene", [dict(start=(-600, 0)), dict(angle=90), dict(angle=180)])
def test_a_bite_that_cannot_reach_him_is_let_be(scene):
    policy = HeuristicPolicy()
    assert not any(button == DASH for _, button, _ in attack(policy, 110, **scene))
    assert policy._hydra_heads[9].snap > -math.inf


def test_a_wavemaker_that_pulls_back_a_little_roars():
    policy = HeuristicPolicy()
    attack(policy, 70, name="HydraHeadWavemaker")
    assert policy._hydra_heads[9].snap == -math.inf


def test_the_snap_itself_opens_no_new_bite():
    policy = HeuristicPolicy()
    attack(policy, 110)
    before = policy._hydra_heads[9].snap
    attack(policy, 110, ages=(0.02,))
    assert policy._hydra_heads[9].snap == before


def test_the_main_head_is_left_to_its_own_rules():
    policy = HeuristicPolicy()
    attack(policy, 110, name="HydraHeadImmortal")
    assert policy._hydra_heads[9].snap == -math.inf


def test_he_dashes_from_where_the_lunge_still_reaches():
    actions = attack(HeuristicPolicy(), 110, start=(-255, 0))  # 365 before the pulled-back head
    assert any(button == DASH for _, button, _ in actions)


def test_no_dash_once_the_jaws_have_shut():
    policy = HeuristicPolicy()
    attack(policy, 110, ages=AGES[:5])
    # The next look comes 0.33 s later, when a dash would protect him too late.
    assert not any(button == DASH for _, button, _ in attack(policy, 110, ages=(0.82, 0.93)))
