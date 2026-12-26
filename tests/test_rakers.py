"""Keeping out of a Bone-Raker's chain of strikes (handoff 224)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RAKER_CLEAR

START = "Enemy_BloodlessNakedBerserkAttacks_Start"
AGAIN = "Enemy_BloodlessNakedBerserkAttacks_PreFire2"
STRIKES = (0.50, 0.90, 1.25, 1.65, 2.00, 2.40)


def raker(clock=None, x=150.0, y=0.0, name="BloodlessNakedBerserker", ident=1):
    """The unit `clock` seconds into its chain, as the bridge reports it."""
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": 180.0, "hpFrac": 1.0, "los": True}
    if clock is None:
        return row
    if clock < 0.48:
        row["windup"] = {"name": START, "ago": clock}
    for began in (0.80, 1.55, 2.29):
        if began <= clock < began + 0.08:
            row["windup"] = {"name": AGAIN, "ago": clock - began}
    fired = [clock - strike for strike in STRIKES if strike <= clock]
    return row | ({"firedAgo": fired[-1]} if fired else {})


def act(policy, *enemies, at=(0.0, 0.0)):
    return tuple(map(int, policy.act({
        "room": {"name": "B_Combat99", "depth": 20, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


def gap(action, enemy, stride=54.0):
    move = combat_direction(action[0] - 1) if action[0] else (0, 0)
    return math.hypot(move[0] * stride - enemy["x"], move[1] * stride - enemy["y"])


@pytest.mark.parametrize("name", ["BloodlessNakedBerserker", "BloodlessNakedBerserkerElite"])
def test_the_chain_lasts_from_the_first_pose_to_the_last_strike(name):
    policy, seen = HeuristicPolicy(), []
    for tick in range(29):
        act(policy, raker(tick / 10, x=300, name=name))
        seen.append(bool(policy._raker_chains))
    assert seen == [True] * 25 + [False] * 4


@pytest.mark.parametrize("clock", [0.0, 0.3, 0.7, 1.0, 1.4, 2.1])
def test_he_walks_out_of_its_reach_and_does_not_swing(clock):
    # It keeps up with him: 150 to his right in every decision.
    policy, x, y = HeuristicPolicy(), 0.0, 0.0
    for tick in range(round(clock * 10) + 1):
        action = act(policy, raker(tick / 10, x=x + 150, y=y), at=(x, y))
        dx, dy = combat_direction(action[0] - 1) if action[0] else (0, 0)
        stride = 303 if action[1] == DASH else 54
        x, y = x + dx * stride, y + dy * stride
    assert action[1] != ATTACK and math.hypot(150 - dx * stride, dy * stride) > 150 + 25


def test_he_does_not_walk_into_it():
    policy = HeuristicPolicy()
    for tick in range(24):
        enemy = raker(tick / 10, x=_RAKER_CLEAR + 40)
        action = act(policy, enemy)
        assert gap(action, enemy, 227 if action[1] == DASH else 54) >= _RAKER_CLEAR - 1


def test_he_fights_it_before_and_after_the_chain():
    policy = HeuristicPolicy()
    assert ATTACK in {act(policy, raker())[1] for _ in range(6)}
    for tick in range(28):
        act(policy, raker(tick / 10, x=400))
    assert ATTACK in {act(policy, raker())[1] for _ in range(8)}


def test_a_dash_waits_for_the_strike():
    # 0.24 s of protection is spent on nothing if he dashes at the first pose.
    policy = HeuristicPolicy()
    buttons = [act(policy, raker(tick / 10))[1] for tick in range(5)]
    assert DASH not in buttons[:2] and DASH in buttons[2:]


def test_a_chain_broken_off_is_over():
    policy = HeuristicPolicy()
    for tick in range(10):
        act(policy, raker(tick / 10, x=300))
    for _ in range(7):  # stunned in the third strike: no pose, and the last strike gets older
        act(policy, raker(x=300))
    assert not policy._raker_chains


def test_a_chain_first_seen_half_way():
    policy = HeuristicPolicy()
    act(policy, raker(0.82))
    (chain,), = [list(policy._raker_chains.values())]
    assert policy._game_now - chain.began == pytest.approx(0.82)


def test_a_dead_one_has_no_reach():
    policy = HeuristicPolicy()
    act(policy, raker(0.3), raker(x=900, ident=2))
    act(policy, raker(x=900, ident=2))
    assert not policy._raker_chains


def test_out_of_the_picture_it_stays_where_he_last_saw_it():
    policy = HeuristicPolicy()
    act(policy, raker(0.3, x=600))
    act(policy, raker(0.4, x=5000))
    (chain,), = [list(policy._raker_chains.values())]
    assert chain.origin == (600, 0)


def test_far_from_it_nothing_changes():
    policy, plain = HeuristicPolicy(), HeuristicPolicy()
    other = {"id": 9, "name": "BloodlessNaked", "x": 120.0, "y": 0.0, "angle": 180.0, "hpFrac": 1.0, "los": True}
    for tick in range(24):
        assert act(policy, raker(tick / 10, x=0, y=900), other) == act(plain, raker(x=0, y=900), other)
