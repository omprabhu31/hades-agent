"""The line of a Lout's lunge, kept until the lunge is over (handoff 201)."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

CUE = "EnemyWretchGluttonAttackCharge"


def lout(ago=None, x=500.0, y=0.0, angle=180.0, ident=1, name="PunchingBagUnit"):
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "los": True}
    return row if ago is None else row | {"windup": {"name": CUE, "ago": ago}}


def act(policy, *enemies, at=(0.0, 0.0), room="A_Combat11"):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 5, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


def side(at, action, stride=54.0):
    """How far from the line y = 0 the step ends."""
    return abs(at[1] + (combat_direction(action[0] - 1)[1] * stride if action[0] else 0))


@pytest.mark.parametrize("name", ["PunchingBagUnit", "PunchingBagUnitElite"])
def test_the_lane_lasts_from_the_pose_to_the_end_of_the_lunge(name):
    policy, seen = HeuristicPolicy(), []
    for tick in range(13):
        age = tick / 10
        act(policy, lout(age if age < 0.66 else None, name=name), at=(0, 300))
        seen.append(bool(policy._lout_lunges))
    assert seen == [True] * 11 + [False] * 2


def test_the_lane_is_the_box_that_hits():
    policy = HeuristicPolicy()
    act(policy, lout(0.1))
    zone = next(iter(policy._lout_lunges.values())).zone
    inside = lambda x, y: zone.clearance((x, y), (x, y)) < 1  # noqa: E731
    assert inside(0, 0) and inside(0, 80) and inside(0, -80) and inside(-200, 0) and inside(560, 0)
    assert not inside(0, 110) and not inside(0, -110) and not inside(-400, 0) and not inside(800, 0)


def test_he_leaves_the_line():
    assert side((0, 0), act(HeuristicPolicy(), lout(0.0))) > 0


def test_he_does_not_walk_back_on_to_it():
    policy = HeuristicPolicy()
    for tick in range(11):
        age = tick / 10
        # Beside the line, with the Lout, his target, straight across it.
        action = act(policy, lout(age if age < 0.66 else None, x=0, y=-150, angle=0), at=(150, 0))
        assert all(side((150, 150), action, stride) > 89
                   for stride in ((227, 303, 394) if action[1] == DASH else (54, 105)))


def test_off_the_line_he_need_not_step_aside():
    # Before, any Lout within 600 units that wound up made him step or dash.
    policy, plain = HeuristicPolicy(), HeuristicPolicy()
    away = {"x": 0.0, "y": -550.0, "angle": 0.0}
    assert act(policy, lout(0.1, **away)) == act(plain, lout(**away))


@pytest.mark.parametrize("age,y,late", [(0.1, 0.0, False), (0.6, 0.0, True), (0.6, 300.0, False)])
def test_he_dashes_only_when_a_walk_is_too_late(age, y, late):
    policy = HeuristicPolicy()
    act(policy, lout(age), at=(0, 900))
    assert policy._lout_lanes([(500.0, 500.0, 0.0, lout(age))], (0.0, y))[1] is late


def test_a_pose_that_ends_early_or_a_dead_lout_leaves_no_lane():
    policy = HeuristicPolicy()
    act(policy, lout(0.2))
    act(policy, lout())
    assert not policy._lout_lunges
    act(policy, lout(0.2))
    act(policy, lout(ident=2, x=900))
    assert not policy._lout_lunges


VIEW = {"y": 0, "halfWidth": 1066, "halfHeight": 600}


def seen(policy, view, *enemies, at=(0.0, 0.0)):
    """With a picture round (view, 0): the policy withholds the pose of a Lout outside it."""
    return tuple(map(int, policy.act({
        "room": {"name": "A_Combat11", "depth": 5, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2,
        "view": {**VIEW, "x": view}})))


def test_one_that_leaves_the_picture_keeps_its_lane():
    policy, kept = HeuristicPolicy(), []
    for tick in range(13):
        age = tick / 10
        view = 0 if tick < 3 else -1000
        move, _, _ = seen(policy, view, lout(age if age < 0.66 else None), at=(0, 200))
        kept.append(bool(policy._lout_lunges))
        assert move not in (6, 7, 8)  # not south, back on to the line
    assert policy._cue_view.lost_sight(1) and kept == [True] * 11 + [False] * 2


def test_a_pose_first_seen_late_keeps_its_lane_through_the_lunge():
    policy, kept = HeuristicPolicy(), []
    for tick in range(12):
        age = tick / 10  # the camera reaches him 0.5 s into the pose; he fires at 0.66
        seen(policy, -1000 if tick < 5 else 0, lout(age if age < 0.66 else None), at=(0, 200))
        kept.append(bool(policy._lout_lunges))
    assert kept == [False] * 5 + [True] * 6 + [False]


def test_a_lane_keeps_its_place_and_time_through_the_pose():
    policy = HeuristicPolicy()
    act(policy, lout(0.1), at=(0, 300))
    lane = policy._lout_lunges[1, "PunchingBagUnit"]
    before = lane.zone, lane.fires
    act(policy, lout(0.2, x=520, angle=170), at=(0, 300))
    assert (policy._lout_lunges[1, "PunchingBagUnit"].zone, lane.fires) == before


def test_a_lane_he_cannot_reach_changes_nothing():
    near = {"id": 2, "name": "HeavyRangedElite", "x": 0, "y": -210, "angle": 270, "hpFrac": 1.0, "los": True}
    policy, plain = HeuristicPolicy(), HeuristicPolicy()
    far = {"x": 700.0, "y": 420.0, "angle": 0.0}
    assert act(policy, near, lout(0.2, **far)) == act(plain, near, lout(**far))
    assert policy._lout_lunges and not policy._lout_near


def test_the_late_dash_is_wired_in():
    policy = HeuristicPolicy()
    act(policy, lout(), at=(0, 0))
    move, button, _ = act(policy, lout(0.6), at=(0, 0))
    assert move and button == DASH


def test_a_new_room_forgets_them():
    policy = HeuristicPolicy()
    act(policy, lout(0.2))
    act(policy, room="A_Combat12")
    assert not policy._lout_lunges


def test_without_a_facing_the_old_sidestep_stays():
    policy = HeuristicPolicy()
    row = lout(0.1)
    del row["angle"]
    move, _, _ = act(policy, row)
    assert move and not policy._lout_lunges


def test_two_lanes_at_once():
    policy = HeuristicPolicy()
    at = (0.0, 0.0)
    for tick in range(7):
        age = tick / 10
        move, button, _ = act(policy, lout(age), lout(age, x=0, y=-500, angle=270, ident=2), at=at)
        if move:
            way, reach = combat_direction(move - 1), 303 if button == DASH else 54
            at = at[0] + way[0] * reach, at[1] + way[1] * reach
    assert all(zone.clearance(at, at) >= 1 for zone in [lane.zone for lane in policy._lout_lunges.values()])
    assert math.dist(at, (0, 0)) > 100
