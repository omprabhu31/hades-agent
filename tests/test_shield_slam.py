"""The wave of a shield Shade's slam: off its line until it has passed (handoff 242)."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _hero_half_width, _slam_reaches

CUE = "ShadeShield_PreSlam"


def shade(ago=None, x=400.0, y=0.0, angle=180.0, ident=1, name="ShadeShieldUnit"):
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "los": True}
    return row if ago is None else row | {"windup": {"kind": "pose", "name": CUE, "ago": ago}}


def act(policy, *enemies, at=(0.0, 0.0), room="C_Combat08"):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 28, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


def front(age):
    """How far out the middle of the wave is, `age` seconds after the slam."""
    return 115 + 300 * age + 725 * age * age


@pytest.mark.parametrize("distance", [300, 450, 600, 900])
def test_when_the_wave_reaches_him(distance):
    assert front(_slam_reaches(distance)) + 60 == pytest.approx(distance)
    assert _slam_reaches(100) == 0


@pytest.mark.parametrize("name", ["ShadeShieldUnit", "ShadeShieldUnitElite"])
@pytest.mark.parametrize("gap", [250.0, 400.0, 600.0])
def test_the_wave_does_not_meet_him(name, gap):
    policy, at = HeuristicPolicy(), (0.0, 0.0)
    ways = (-17, 0, 17) if name.endswith("Elite") else (0,)
    for tick in range(14):
        age = tick / 10
        move, button, _ = act(policy, shade(age if age < 0.4 else None, x=gap, name=name), at=at)
        before = at
        if move:
            x, y = combat_direction(move - 1)
            step = policy.config.dash_distance if button == DASH else 54.0
            at = at[0] + x * step, at[1] + y * step
        for part in range(6 if age >= 0.3 and button != DASH else 0):
            since, k = age + 0.05 + part / 60 - 0.37, part / 6
            if not 0 <= since <= 1:
                continue
            point = before[0] + (at[0] - before[0]) * k, before[1] + (at[1] - before[1]) * k
            for way in ways:
                turn = math.radians(180 + way)
                dx, dy = point[0] - gap, point[1]
                along, side = dx * math.cos(turn) - dy * math.sin(turn), dx * math.sin(turn) + dy * math.cos(turn)
                assert not (abs(along - front(since)) < 60 and abs(side) < 80), (age, point)


def test_behind_the_wave_the_line_is_free():
    policy, threats = HeuristicPolicy(), []
    lanes = policy._lout_lanes
    policy._lout_lanes = lambda *args: threats.append(lanes(*args)[0]) or lanes(*args)
    for tick in range(12):
        age = tick / 10
        act(policy, shade(age if age < 0.4 else None, x=300), at=(0, 170))
    line = [any(zone.clearance((0, 0), (0, 0)) < 1 for zone in zones) for zones in threats]
    assert all(line[:7])  # it leaves at 0.37 s and is 300 out 0.3 s later
    assert not any(line[10:])


@pytest.mark.parametrize("name, angle, inside", [
    ("ShadeShieldUnit", 0, True), ("ShadeShieldUnit", 12, False),
    ("ShadeShieldUnitElite", 12, True), ("ShadeShieldUnitElite", -17, True), ("ShadeShieldUnitElite", 30, False)])
def test_the_elite_sends_three(name, angle, inside):
    policy, turn = HeuristicPolicy(), math.radians(180 + angle)
    act(policy, shade(0.1, name=name), at=(-100, 300))
    zone = policy._lout_lunges[1, name].zone
    point = 400 + 700 * math.cos(turn), -700 * math.sin(turn)
    assert (zone.clearance(point, point) < 1) is inside
    assert zone.margin == 80 + _hero_half_width((0, 1))


def test_a_long_stand_in_the_pose_keeps_the_line():
    """In live112 one slammed 1.24 s after its pose began."""
    policy, kept = HeuristicPolicy(), []
    for tick in range(24):
        age = tick / 10
        act(policy, shade(age if age < 1.25 else None), at=(0, 250))
        kept.append(bool(policy._lout_lunges))
    assert all(kept[:22]) and not kept[-1]


def test_a_broken_off_slam_leaves_no_line():
    policy = HeuristicPolicy()
    act(policy, shade(0.1), at=(0, 250))
    act(policy, shade(None), at=(0, 250))
    assert not policy._lout_lunges
