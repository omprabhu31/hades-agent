"""Dashing through a Longspear Shade's leap and thrust, crossing its follow-ups (handoff 221), through policy.act."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy

LEAP, THRUST = "ShadeSpear_LeapPreAttack", "ShadeSpear_PreAttack"
BESIDE = {"id": 9, "name": "ShadeShieldUnit", "x": 120, "y": 0, "los": True, "angle": 180}


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def shade(x=350, y=0, pose=None, ago=0.0, *, elite=False, angle=None):
    row = {"id": 1, "name": "ShadeSpearUnitElite" if elite else "ShadeSpearUnit", "x": x, "y": y, "los": True,
           "angle": math.degrees(math.atan2(y, -x)) % 360 if angle is None else angle}
    if pose:
        row["windup"] = {"kind": "pose", "name": pose, "ago": ago}
    return row


def act(policy, *enemies, hero=(0.0, 0.0)):
    move, button, _ = policy.act({
        "hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0, "traits": []},
        "enemies": [*enemies, BESIDE], "room": {"name": "C_Combat05", "depth": 30, "combat": True}, "elapsed_frames": 2})
    return int(move), int(button)


def drawn(policy, pose, seconds, **at):
    """The pose from its first frame on, a decision every 0.1 s, then nothing drawn: his actions."""
    frames = [shade(pose=pose, ago=0.1 * i, **at) for i in range(round(seconds * 10))]
    return [act(policy, row) for row in [*frames, *[shade(**at)] * 4]]


def dashes(actions):
    return [index for index, (_, button) in enumerate(actions) if button == DASH]


def test_he_dashes_through_a_thrust_as_it_hits():
    # It hits 0.55 s after the first frame; a dash protects from 0.05 to 0.29 s after its decision.
    actions = drawn(HeuristicPolicy(infer_stalls=False), THRUST, 0.5)
    first = dashes(actions)[0]
    assert 0.05 <= 0.55 - 0.1 * first <= 0.29
    assert actions[first][0] in (3, 7)  # across its line


def test_he_dashes_through_the_blast_of_a_leap():
    actions = drawn(HeuristicPolicy(infer_stalls=False), LEAP, 0.55)
    first = dashes(actions)[0]
    assert 0.05 <= 0.855 - 0.1 * first <= 0.29


def test_he_fights_on_until_shortly_before_the_hit():
    actions = drawn(HeuristicPolicy(infer_stalls=False), LEAP, 0.55)
    assert ATTACK in [button for _, button in actions[:4]]
    assert ATTACK not in [button for _, button in actions[5:dashes(actions)[0]]]


def test_a_leap_elsewhere_is_left_alone():
    """It flies along the facing it is drawn with, past him."""
    actions = drawn(HeuristicPolicy(infer_stalls=False), LEAP, 0.55, x=350, y=-300, angle=90)
    assert not dashes(actions)


def test_a_held_thrust_comes_at_its_second_moment():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(7):
        act(policy, shade(pose=THRUST, ago=0.1 * index))
    spear = policy._spears[1]
    assert spear.hits - spear.start == pytest.approx(1.13, abs=1e-6)


def test_a_held_leap_hits_after_its_pose_ends():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(10):
        act(policy, shade(pose=LEAP, ago=0.1 * index))
    assert policy._spears[1].hits - policy._game_now == pytest.approx(0.36, abs=1e-6)


def test_the_elites_follow_ups_are_walked_across_one_way():
    policy, hero, actions = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), []
    policy._dash_wait, policy._dash_at = 1, math.inf  # no dash left
    for step in range(22):
        t = 0.1 * step
        # Poses from 0, 0.95 and 1.8 s, drawn 0.5, 0.3 and 0.15 s long, each aimed at where he is then.
        start = next((s for s, length in ((0.0, 0.5), (0.95, 0.3), (1.8, 0.15)) if s <= t < s + length), None)
        if start is None or t - start < 0.1:
            angle = math.degrees(math.atan2(-(hero[1] - 0), hero[0] - 350)) % 360
        row = shade(pose=None if start is None else THRUST, ago=0 if start is None else t - start, elite=True, angle=angle)
        move, button = act(policy, row, hero=hero)
        actions.append((move, button))
        policy._dash_at = math.inf
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            hero = hero[0] + 54 * ux, hero[1] + 54 * uy
    follow_ups = actions[10:20]
    assert all(move and button == IDLE for move, button in follow_ups)
    assert len({math.copysign(1, combat_direction(move - 1)[1]) for move, _ in follow_ups}) == 1


def test_a_broken_off_attack_and_a_felled_shade_are_forgotten():
    for after in ([shade()], []):
        policy = HeuristicPolicy(infer_stalls=False)
        for index in range(3):
            act(policy, shade(pose=THRUST, ago=0.1 * index))
        assert policy._spears
        act(policy, *after)
        assert not policy._spears


def test_out_of_view_only_what_he_saw_counts():
    """Neither its place, its pose nor whether it still has a row (hard rule 5)."""
    seen = []
    for hidden in ([shade(1500, 0, LEAP, 0.4, angle=90)], [shade(0, 1600)], []):
        policy = HeuristicPolicy(infer_stalls=False)
        actions = [act(policy, shade(pose=LEAP, ago=0.1 * index)) for index in range(3)]
        actions.append(act(policy, shade(1500, 0)))
        actions += [act(policy, *hidden) for _ in range(8)]
        seen.append(actions)
    assert seen[0] == seen[1] == seen[2] and dashes(seen[0])


def test_the_rule_is_for_elysium():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act({"hero": {"x": 0, "y": 0, "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0, "traits": []},
                "enemies": [shade(pose=THRUST)], "room": {"name": "A_Combat05", "depth": 3, "combat": True},
                "elapsed_frames": 2})
    assert not policy._spears


def test_a_shade_he_walks_away_from_is_not_known_to_have_fallen():
    seen = []
    for row in ([shade(880, 0)], []):
        policy = HeuristicPolicy(infer_stalls=False)
        for index in range(4):
            act(policy, shade(880, pose=LEAP, ago=0.1 * index))
        seen.append([act(policy, *row, hero=(-300.0, 0.0)) for _ in range(4)])
        assert 1 in policy._spears and not policy._spears[1].view
    assert seen[0] == seen[1]
