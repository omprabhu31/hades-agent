"""The line of a Thug's blow, kept until it is over (handoff 243)."""
import math

import pytest

from agent.env.actions import ATTACK
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _hero_half_width

CUE = "EnemyWretchThugAttackCharge"


def thug(ago=None, x=300.0, y=0.0, angle=180.0, ident=1, name="HeavyMelee", **more):
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "los": True, **more}
    return row if ago is None else row | {"windup": {"kind": "pose", "name": CUE, "ago": ago}}


def act(policy, *enemies, at=(0.0, 0.0), room="A_Combat11", view=None):
    return tuple(map(int, policy.act({
        **({"view": view} if view else {}),
        "room": {"name": room, "depth": 5, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


@pytest.mark.parametrize("name", ["HeavyMelee", "HeavyMeleeElite"])
def test_the_lane_lasts_from_the_pose_to_the_end_of_the_blow(name):
    policy, kept = HeuristicPolicy(), []
    for tick in range(10):
        age = tick / 10
        act(policy, thug(age if age < 0.5 else None, name=name), at=(0, 300))
        kept.append(bool(policy._lout_lunges))
    assert kept == [True] * 8 + [False] * 2  # it fires at 0.54 s and hits for 0.18 s


@pytest.mark.parametrize("angle", range(0, 360, 45))
def test_the_lane_is_the_box_that_hits(angle):
    policy, turn = HeuristicPolicy(), math.radians(angle)
    ahead, across = (math.cos(turn), -math.sin(turn)), (math.sin(turn), math.cos(turn))
    act(policy, thug(0.1, x=40, y=-30, angle=angle))
    zone, half = policy._lout_lunges[1, "HeavyMelee"].zone, 80 + _hero_half_width(across)

    def inside(along, side):
        point = 40 + along * ahead[0] + side * across[0], -30 + along * ahead[1] + side * across[1]
        return zone.clearance(point, point) < 1
    for along in (-28, 0, 200, 438):
        assert inside(along, 0) and inside(along, half - 2) and inside(along, 2 - half)
        assert not inside(along, half + 2) and not inside(along, -half - 2)
    assert not inside(-32, 0) and not inside(442, 0)


@pytest.mark.parametrize("gap", [170.0, 250.0, 330.0, 420.0])
def test_he_does_not_go_back_onto_the_line_between_the_pose_and_the_blow(gap):
    policy, at = HeuristicPolicy(), (0.0, 0.0)
    zone = None
    for tick in range(8):  # the blow falls between 0.54 and 0.72 s
        age = tick / 10
        move, button, _ = act(policy, thug(age if age < 0.5 else None, x=gap), at=at)
        zone = policy._lout_lunges[1, "HeavyMelee"].zone
        if move:
            x, y = combat_direction(move - 1)
            step = policy.config.dash_distance if button == 4 else 54.0
            at = at[0] + x * step, at[1] + y * step
        if age >= 0.4:
            assert zone.clearance(at, at) >= 1, (age, at)


@pytest.mark.parametrize("name", ["HeavyMelee", "HeavyMeleeElite"])
def test_a_turn_in_the_pose_is_a_new_wind_up(name):
    """152 of 566 recorded blows were wound up anew under the same pose, 0.56 to 0.76 s before they fell."""
    policy, axes = HeuristicPolicy(), []
    for tick in range(15):
        age = tick / 10
        act(policy, thug(age if age < 1.15 else None, angle=180 if age < 0.6 else 120, name=name), at=(0, 400))
        lane = policy._lout_lunges.get((1, name))
        axes.append(lane and lane.angle)
    assert axes == [180] * 6 + [120] * 8 + [None]


def test_the_line_stands_as_long_as_the_pose_is_drawn():
    policy = HeuristicPolicy()
    for age in (0.8, 0.9, 1.0, 1.5, 2.4):  # first seen late, and one that waits for long
        act(policy, thug(age), at=(0, 300))
        assert policy._lout_lunges, age
    act(policy, thug(None), at=(0, 300))
    act(policy, thug(None), at=(0, 300))
    assert policy._lout_lunges
    act(policy, thug(None), at=(0, 300))
    act(policy, thug(None), at=(0, 300))
    assert not policy._lout_lunges


@pytest.mark.parametrize("gap", [170.0, 250.0, 330.0])
def test_he_leaves_the_second_line_too(gap):
    policy, at, aim = HeuristicPolicy(), (0.0, 0.0), 180.0
    for tick in range(12):
        age = tick / 10
        if tick == 6:
            aim = math.degrees(math.atan2(-at[1], at[0] - gap)) % 360
        move, button, _ = act(policy, thug(age if age < 1.15 else None, x=gap, angle=aim), at=at)
        if move:
            x, y = combat_direction(move - 1)
            step = policy.config.dash_distance if button == 4 else 54.0
            at = at[0] + x * step, at[1] + y * step
        if age >= 1.0:
            assert policy._lout_lunges[1, "HeavyMelee"].zone.clearance(at, at) >= 1, (age, at)


def test_a_broken_off_wind_up_leaves_no_line():
    policy = HeuristicPolicy()
    act(policy, thug(0.1), at=(0, 300))
    assert policy._lout_lunges
    act(policy, thug(None), at=(0, 300))
    assert not policy._lout_lunges


def test_one_that_leaves_the_picture_keeps_its_line_and_one_that_falls_does_not():
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 450}
    for start, gone, kept in ((700, [thug(None, x=1400)], True), (300, [], False)):
        policy = HeuristicPolicy()
        for age in (0.0, 0.1):
            act(policy, thug(age, x=start), view=view)
            assert policy._lout_lunges
        act(policy, *gone, view=view)
        assert bool(policy._lout_lunges) == kept


def test_a_blow_far_away_changes_nothing():
    witch = {"id": 2, "name": "LightRanged", "x": 500, "y": 0, "angle": 180, "hpFrac": 1.0, "los": True}
    drawn, idle = HeuristicPolicy(), HeuristicPolicy()
    for tick in range(5):
        assert act(drawn, witch, thug(tick / 10, x=2000)) == act(idle, witch, thug(None, x=2000))


def test_the_line_goes_along_with_a_thug_that_is_pushed_in_its_pose():
    """37 of 264 elite wind-ups slid over 20 units under his blows; the box rides on the unit."""
    policy = HeuristicPolicy()
    act(policy, thug(0.1), at=(0, 300))
    lane = policy._lout_lunges[1, "HeavyMelee"]
    before, fires = lane.zone.origin, lane.fires
    act(policy, thug(0.2, y=15), at=(0, 300))
    assert lane.zone.origin == before
    act(policy, thug(0.3, x=340, y=90), at=(0, 300))
    assert policy._lout_lunges[1, "HeavyMelee"] is lane
    assert lane.zone.origin == pytest.approx((before[0] + 40, before[1] + 90)) and lane.fires == pytest.approx(fires)


@pytest.mark.parametrize("name", ["HeavyMelee", "HeavyMeleeElite"])
def test_no_swing_roots_him_on_the_line_shortly_before_the_blow(name):
    policy = HeuristicPolicy()
    for age in (0.2, 0.3, 0.4):
        _, button, _ = act(policy, thug(age, x=170, name=name), at=(0, 30))
        assert button != ATTACK, age
    assert policy._skull_soon


@pytest.mark.parametrize("name", ["HeavyMelee", "HeavyMeleeElite"])
def test_a_blow_he_saw_fire_early_keeps_its_line(name):
    policy = HeuristicPolicy()
    act(policy, thug(0.05, x=200, name=name))
    assert act(policy, thug(x=200, firedAgo=0.02, name=name))[1] != ATTACK
    assert policy._lout_lunges
    policy = HeuristicPolicy()  # a launch from before the pose is not its own
    act(policy, thug(0.05, x=200, name=name, firedAgo=0.6))
    act(policy, thug(x=200, firedAgo=0.7, name=name))
    assert not policy._lout_lunges
