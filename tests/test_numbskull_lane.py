"""The line of a Numbskull's lunge in Tartarus, kept until it is over (handoff 225)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _hero_half_width

CUE = "EnemyWretchSwarmerAttackCharge"


def skull(ago=None, x=300.0, y=0.0, angle=180.0, ident=1, name="Swarmer"):
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "los": True}
    return row if ago is None else row | {"windup": {"name": CUE, "ago": ago}}


def act(policy, *enemies, at=(0.0, 0.0), room="A_Combat11"):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 5, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


@pytest.mark.parametrize("name", ["Swarmer", "SwarmerElite"])
def test_the_lane_lasts_from_the_pose_to_the_end_of_the_lunge(name):
    policy, kept = HeuristicPolicy(), []
    for tick in range(11):
        age = tick / 10
        act(policy, skull(age if age < 0.5 else None, name=name), at=(0, 300))
        kept.append(bool(policy._lout_lunges))
    assert kept == [True] * 9 + [False] * 2


@pytest.mark.parametrize("angle", range(0, 360, 45))
def test_the_lane_is_the_box_that_hits(angle):
    policy, turn = HeuristicPolicy(), math.radians(angle)
    ahead, across = (math.cos(turn), -math.sin(turn)), (math.sin(turn), math.cos(turn))
    act(policy, skull(0.1, x=40, y=-30, angle=angle))
    zone = policy._lout_lunges[1, "Swarmer"].zone
    half = 45 + _hero_half_width(across)

    def inside(along, side):
        point = 40 + along * ahead[0] + side * across[0], -30 + along * ahead[1] + side * across[1]
        return zone.clearance(point, point) < 1
    for along in (-38, 0, 300, 578):
        assert inside(along, 0) and inside(along, half - 2) and inside(along, 2 - half)
        assert not inside(along, half + 2) and not inside(along, -half - 2)
    assert not inside(-42, 0) and not inside(582, 0)


def test_he_walks_off_the_line_and_not_back_on_to_it():
    policy = HeuristicPolicy()
    move, button, _ = act(policy, skull(0.0))
    assert move and button != DASH and abs(combat_direction(move - 1)[1]) > 0.5
    policy = HeuristicPolicy()
    for tick in range(9):
        age = tick / 10
        # Beside the line, with the Numbskull straight across it.
        move, button, _ = act(policy, skull(age if age < 0.5 else None, x=0, y=-120, angle=0), at=(150, 0))
        down = combat_direction(move - 1)[1] if move else 0
        assert all(abs(120 + down * stride) > 69 for stride in ((227, 394) if button == DASH else (54, 105)))


@pytest.mark.parametrize("age,y,late", [(0.1, 0.0, False), (0.45, 0.0, True), (0.45, 300.0, False)])
def test_he_dashes_only_when_a_walk_is_too_late(age, y, late):
    policy = HeuristicPolicy()
    act(policy, skull(age), at=(0, 300))
    assert policy._lout_lanes([(300.0, 300.0, 0.0, skull(age))], (0.0, y))[1] is late


def test_a_pose_that_ends_early_or_a_dead_one_leaves_no_lane():
    policy = HeuristicPolicy()
    act(policy, skull(0.1))
    act(policy, skull())
    assert not policy._lout_lunges
    act(policy, skull(0.2))
    act(policy, skull(ident=2, x=900))
    assert not policy._lout_lunges


def test_each_of_several_has_its_own_lane():
    policy = HeuristicPolicy()
    act(policy, skull(0.1), skull(0.3, y=200, ident=2), skull(x=-300, ident=3))
    assert set(policy._lout_lunges) == {(1, "Swarmer"), (2, "Swarmer")}


def test_a_lout_beside_one_keeps_its_own_measures():
    policy = HeuristicPolicy()
    big = {"id": 9, "name": "PunchingBagUnit", "x": 500.0, "y": 0.0, "angle": 180.0, "hpFrac": 1.0, "los": True,
           "windup": {"name": "EnemyWretchGluttonAttackCharge", "ago": 0.1}}
    act(policy, skull(0.1), big)
    small, large = policy._lout_lunges[1, "Swarmer"], policy._lout_lunges[9, "PunchingBagUnit"]
    assert small.fires - small.began == pytest.approx(0.50) and large.fires - large.began == pytest.approx(0.66)
    assert large.zone.margin - small.zone.margin == pytest.approx(20)


def test_not_in_asphodel():
    # There a lunge costs 3 HP and the lava more; the reflex is as it was.
    policy = HeuristicPolicy()
    act(policy, skull(0.1), room="B_Combat09")
    assert not policy._lout_lunges


@pytest.mark.parametrize("age,swings", [(0.0, True), (0.3, False)])
def test_on_the_line_he_swings_only_with_time_left_to_walk_off(age, swings):
    policy = HeuristicPolicy()
    _, button, _ = act(policy, skull(age, x=120, angle=180))
    assert (button == ATTACK) is swings


def test_a_second_pose_soon_after_the_first_has_its_own_line():
    # The shortest gap between two poses of one of them was 0.71 s.
    policy = HeuristicPolicy()
    for tick in range(7):
        act(policy, skull(tick / 10 if tick < 5 else None), at=(0, 300))
    act(policy, skull(0.0, angle=90), at=(0, 300))
    (lane,) = policy._lout_lunges.values()
    assert lane.began == pytest.approx(policy._game_now) and abs(lane.zone.normals[0][0]) == pytest.approx(1)


def test_one_that_lunges_out_of_the_picture_keeps_its_lane():
    def last_seen(age, x, gone):
        policy = HeuristicPolicy()
        obs = {"room": {"name": "A_Combat11", "depth": 5, "combat": True}, "hud": {}, "elapsed_frames": 6,
               "hero": {"x": 0, "y": 40, "angle": 0, "hp": 100}, "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}}
        policy.act({**obs, "enemies": [skull(age, x=x)]})
        policy.act({**obs, "enemies": gone})
        return bool(policy._lout_lunges)
    for gone in ([], [skull(x=1300)]):  # with or without a row: he can't tell
        assert last_seen(0.4, 650, gone)
        assert not last_seen(0.1, 300, gone)  # rooted in the middle of the picture: it fell


def test_without_an_id_the_reflex_stays():
    policy = HeuristicPolicy()
    act(policy, skull(0.1, x=150, ident=None), skull(0.1, x=-150, angle=0, ident=None))
    assert not policy._lout_lunges and policy._recovery_target is not None


def test_he_leaves_a_beam_although_he_stands_on_the_line(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy, beam = HeuristicPolicy(infer_stalls=False), {"x": -100, "y": 55, "estBearing": 0, "est": True, "id": 5}
    for tick in range(3):
        move, button, _ = policy.act({
            "room": {"name": "A_Boss01", "depth": 14, "combat": True}, "hud": {}, "elapsed_frames": 2,
            "hero": {"x": 0, "y": 55, "angle": 0, "hp": 100}, "enemies": [skull(0.1 + tick / 10, x=300)],
            "beams": [beam | {"firedAt": 0.3 + tick / 10}]})
        assert policy._lout_lunges and move and combat_direction(move - 1)[1] > 0.3


def test_he_does_not_swing_on_the_line_of_one_first_seen_in_its_pose():
    policy = HeuristicPolicy()
    policy._previous_button = DASH  # no dash is left for it
    act(policy, skull(0.0, x=120))
    (lane,) = policy._lout_lunges.values()
    assert not policy._skull_soon
    lane.late = True
    policy._lout_lanes([(120.0, 120.0, 0.0, skull(0.0, x=120))], (0.0, 0.0))
    assert policy._skull_soon


@pytest.mark.parametrize("name", ["Swarmer", "SwarmerElite"])
def test_a_turn_in_the_pose_is_a_new_wind_up(name):
    """21 of 805 recorded lunges were wound up anew under the same pose (handoff 241)."""
    policy, axes = HeuristicPolicy(), []
    for tick in range(15):
        age = tick / 10
        act(policy, skull(age if age < 1.0 else None, angle=180 if age < 0.5 else 120, name=name), at=(0, 400))
        lane = policy._lout_lunges.get((1, name))
        axes.append(lane and lane.angle)
    assert axes[:13] == [180] * 5 + [120] * 8 and axes[-1] is None
