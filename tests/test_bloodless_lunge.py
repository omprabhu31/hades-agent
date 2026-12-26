"""The line of a plain Bloodless's lunge, kept until the blow is over (handoff 241)."""
import math

import pytest

from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _hero_half_width

CUE = "EnemySkellyAttackCharge"


def bloodless(ago=None, x=300.0, y=0.0, angle=180.0, ident=1, name="BloodlessNaked", **more):
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "los": True, **more}
    return row if ago is None else row | {"windup": {"kind": "pose", "name": CUE, "ago": ago}}


def act(policy, *enemies, at=(0.0, 0.0), room="B_Combat01"):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 16, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


@pytest.mark.parametrize("name", ["BloodlessNaked", "BloodlessNakedElite"])
def test_the_lane_lasts_from_the_pose_to_the_end_of_the_blow(name):
    policy, kept = HeuristicPolicy(), []
    for tick in range(10):
        age = tick / 10
        act(policy, bloodless(age if age < 0.5 else None, name=name), at=(0, 300))
        kept.append(bool(policy._lout_lunges))
    assert kept == [True] * 8 + [False] * 2  # it fires at 0.52 s and hits for 0.15 s


@pytest.mark.parametrize("angle", range(0, 360, 45))
def test_the_lane_is_the_box_that_hits(angle):
    policy, turn = HeuristicPolicy(), math.radians(angle)
    ahead, across = (math.cos(turn), -math.sin(turn)), (math.sin(turn), math.cos(turn))
    act(policy, bloodless(0.1, x=40, y=-30, angle=angle))
    zone, half = policy._lout_lunges[1, "BloodlessNaked"].zone, 90 + _hero_half_width(across)

    def inside(along, side):
        point = 40 + along * ahead[0] + side * across[0], -30 + along * ahead[1] + side * across[1]
        return zone.clearance(point, point) < 1
    for along in (-18, 0, 200, 448):
        assert inside(along, 0) and inside(along, half - 2) and inside(along, 2 - half)
        assert not inside(along, half + 2) and not inside(along, -half - 2)
    assert not inside(-22, 0) and not inside(452, 0)


@pytest.mark.parametrize("gap", [170.0, 250.0, 330.0, 420.0])
def test_he_does_not_go_back_onto_the_line_between_the_pose_and_the_blow(gap):
    """In 27 recorded hits he had mostly left its reach and come back in this gap."""
    policy, at = HeuristicPolicy(), (0.0, 0.0)
    zone = None
    for tick in range(7):
        age = tick / 10
        move, button, _ = act(policy, bloodless(age if age < 0.5 else None, x=gap), at=at)
        zone = policy._lout_lunges[1, "BloodlessNaked"].zone
        if move:
            x, y = combat_direction(move - 1)
            step = policy.config.dash_distance if button == 4 else 54.0
            at = at[0] + x * step, at[1] + y * step
        if age >= 0.4:
            assert zone.clearance(at, at) >= 1, (age, at)


@pytest.mark.parametrize("name", ["BloodlessNaked", "BloodlessNakedElite"])
def test_a_turn_in_the_pose_is_a_new_wind_up(name):
    """In 100 of 330 it turned at about 0.55 s with the same pose drawn, and fired 0.56 s later."""
    policy, axes = HeuristicPolicy(), []
    for tick in range(15):
        age = tick / 10
        act(policy, bloodless(age if age < 1.15 else None, angle=180 if age < 0.6 else 120, name=name), at=(0, 400))
        lane = policy._lout_lunges.get((1, name))
        axes.append(lane and lane.angle)
    assert axes == [180] * 6 + [120] * 8 + [None]


def test_the_line_stands_as_long_as_the_pose_is_drawn():
    policy = HeuristicPolicy()
    for age in (0.8, 0.9, 1.0, 1.5, 2.4):  # first seen late, and one that waits for long
        act(policy, bloodless(age), at=(0, 300))
        assert policy._lout_lunges, age
    act(policy, bloodless(None), at=(0, 300))
    act(policy, bloodless(None), at=(0, 300))
    assert policy._lout_lunges
    act(policy, bloodless(None), at=(0, 300))
    assert not policy._lout_lunges


@pytest.mark.parametrize("gap", [170.0, 250.0, 330.0])
def test_he_leaves_the_second_line_too(gap):
    policy, at, aim = HeuristicPolicy(), (0.0, 0.0), 180.0
    for tick in range(12):
        age = tick / 10
        if tick == 6:
            aim = math.degrees(math.atan2(-at[1], at[0] - gap)) % 360
        move, button, _ = act(policy, bloodless(age if age < 1.15 else None, x=gap, angle=aim), at=at)
        if move:
            x, y = combat_direction(move - 1)
            step = policy.config.dash_distance if button == 4 else 54.0
            at = at[0] + x * step, at[1] + y * step
        if age >= 1.0:
            assert policy._lout_lunges[1, "BloodlessNaked"].zone.clearance(at, at) >= 1, (age, at)


def test_a_broken_off_wind_up_leaves_no_line():
    policy = HeuristicPolicy()
    act(policy, bloodless(0.1), at=(0, 300))
    act(policy, bloodless(None), at=(0, 300))
    assert not policy._lout_lunges


def test_a_skeleton_with_the_same_pose_and_other_bloodless_have_no_such_line():
    policy = HeuristicPolicy()
    act(policy, bloodless(0.1, name="TrainingMelee"), bloodless(0.1, ident=2, name="BloodlessNakedBerserker"))
    assert not policy._lout_lunges
