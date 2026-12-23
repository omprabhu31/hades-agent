"""Handoff 184D: the Dartmaker's darts."""

import pytest

from agent.env.actions import DASH
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _HYDRA_AIMED
from test_hydra import FAR, POSE, slammer, step


def dartmaker(policy, distance, ages, *, posed=True):
    """Buttons and headings while a Dartmaker north of a held hero draws its pose, then fires every 0.6 s."""
    head = {"id": 8, "name": "HydraHeadDartmaker", "x": 0, "y": -distance, "angle": 270, "armorFrac": 1,
            "hpFrac": 0.5, "los": True}
    out = []
    for age in ages:  # seconds since the pose began; the first shot leaves at 1.6
        shot = age - 1.6
        cue = ({"firedAgo": round(shot % 0.6, 3)} if 0 <= shot < 3 else {}) | (
            {"windup": {"name": POSE, "ago": age}} if posed and shot < 0 else {})
        out.append((age, *step(policy, (0, 0), FAR, head | cue, slammer(0, 150))[:2]))
    return out


AGES = [round(1.0 + 0.1 * index, 2) for index in range(18)]


@pytest.mark.parametrize("distance, first", [(205, (1.4, 1.6)), (450, (1.65, 2.05))])
def test_dashes_across_a_dartmakers_first_dart_near_and_far(distance, first):
    policy = HeuristicPolicy()
    dashes = [(age, move) for age, move, button in dartmaker(policy, distance, AGES) if button == DASH]
    assert dashes and first[0] <= dashes[0][0] < first[1] and dashes[0][1] in (1, 5)  # across
    # Below 66% health it still fires five aimed darts, not the main head's fan.
    assert policy._hydra_heads[8].kind is _HYDRA_AIMED


def test_the_later_darts_beside_the_hero_are_dashed_on_their_beat():
    policy = HeuristicPolicy()
    dartmaker(policy, 205, (1.45, 1.5))
    policy._dash_wait = 0.5  # the first dash is spent already
    dashes = [age for age, _, button in dartmaker(policy, 205, AGES[6:]) if button == DASH]
    assert dashes and 2.0 <= dashes[0] < 2.8 and (dashes[0] - 1.6) % 0.6 >= 0.4


def test_a_dartmakers_bite_is_no_dart():
    policy = HeuristicPolicy()
    assert not any(button == DASH for _, _, button in dartmaker(policy, 205, AGES, posed=False))
    assert not policy._hydra_darts


def test_a_pose_that_outlasts_its_darts_makes_no_dart_of_the_next_bite():
    policy = HeuristicPolicy()
    head = {"id": 8, "name": "HydraHeadDartmaker", "x": 0, "y": -450, "angle": 270, "hpFrac": 0.5, "los": True}
    for index in range(60):  # five darts from 1.6 s, the pose stays, and a bite at 6.2 s
        age = round(1.0 + 0.1 * index, 2)
        shot = age - 1.6
        fired = shot % 0.6 if 0 <= shot < 3 else age - 6.2 if age >= 6.2 else None
        cue = {"firedAgo": None if fired is None else round(fired, 3)}
        step(policy, (0, 0), FAR, head | cue | {"windup": {"name": POSE, "ago": age}}, slammer(0, 150))
        if 1.6 < age < 4:
            assert policy._hydra_heads[8].release >= policy._hydra_heads[8].posed  # the pose starts no second volley
    assert policy._hydra_heads[8].fired < 1 and not policy._hydra_darts


def test_a_stale_pose_whose_darts_he_never_saw_makes_no_dart_of_a_bite():
    policy = HeuristicPolicy()
    head = {"id": 8, "name": "HydraHeadDartmaker", "x": 0, "y": -450, "angle": 270, "hpFrac": 0.5, "los": True}
    for age, fired in ((5.0, None), (5.1, None), (5.2, 0.05)):
        step(policy, (0, 0), FAR, head | {"windup": {"name": POSE, "ago": age}, "firedAgo": fired}, slammer(0, 150))
    assert policy._hydra_heads[8].fired == 0.05 and not policy._hydra_darts


def test_the_fifth_dart_is_expected_after_the_fourth():
    policy = HeuristicPolicy()
    dartmaker(policy, 205, [round(1.0 + 0.1 * index, 2) for index in range(26)])  # the fourth leaves at 3.4
    head = policy._hydra_heads[8]
    policy._game_now = head.onset + 0.5
    assert head.onset - head.release > 1.7
    assert policy._hydra_next_dart([(205.0, 0.0, -205.0, {"id": 8, "name": "HydraHeadDartmaker"})], 0.0) is not None


def test_after_the_fifth_dart_no_more_are_expected():
    policy = HeuristicPolicy()
    dartmaker(policy, 205, [round(1.0 + 0.1 * index, 2) for index in range(36)])
    goals = [(205.0, 0.0, 0.0, {"id": 8, "name": "HydraHeadDartmaker"})]
    policy._game_now = policy._hydra_heads[8].onset + 0.5
    assert policy._hydra_next_dart(goals, 0.0) is None
