"""The wave of a shield Shade's slam: off its line until it has passed (handoff 242)."""
import math
from dataclasses import replace

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.macro import planner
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


def flat(degrees):
    """Where a wave of the elite's fan really goes (ProjectileAngleOffsetScaleY)."""
    return math.atan2(0.5 * math.sin(math.radians(degrees)), math.cos(math.radians(degrees)))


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
        # A dash protects him until 0.29 s after its decision.
        for part in range(6 if age >= 0.3 else 0):
            since, k = age + 0.05 + part / 60 - 0.37, part / 6
            if button == DASH:
                since, k = age + 0.29 + part / 60 - 0.37, 1
            if not 0 <= since <= 1:
                continue
            point = before[0] + (at[0] - before[0]) * k, before[1] + (at[1] - before[1]) * k
            for way in ways:
                turn = flat(180 + way) if len(ways) > 1 else math.pi
                dx, dy = point[0] - gap, point[1]
                along, side = dx * math.cos(turn) - dy * math.sin(turn), dx * math.sin(turn) + dy * math.cos(turn)
                size = _hero_half_width((math.cos(turn), -math.sin(turn)))
                assert not (abs(along - front(since)) < 60 + size and abs(side) < 80), (age, point)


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


@pytest.mark.parametrize("name, facing, heading, inside", [
    ("ShadeShieldUnit", 180, 180, True), ("ShadeShieldUnit", 180, 194, False),
    ("ShadeShieldUnitElite", 180, 188, True), ("ShadeShieldUnitElite", 180, 171, True),
    ("ShadeShieldUnitElite", 180, 210, False),
    # live112: facing 68.5, its waves ended at about 35 and 53 degrees.
    ("ShadeShieldUnitElite", 68.5, 35, True), ("ShadeShieldUnitElite", 68.5, 53, True),
    ("ShadeShieldUnitElite", 68.5, 81, True), ("ShadeShieldUnitElite", 68.5, 100, False)])
def test_the_elite_sends_three_on_the_foreshortened_floor(name, facing, heading, inside):
    policy, turn = HeuristicPolicy(), math.radians(heading)
    act(policy, shade(0.1, name=name, angle=facing), at=(-100, 300))
    zone = policy._lout_lunges[1, name].zone
    point = 400 + 700 * math.cos(turn), -700 * math.sin(turn)
    assert (zone.clearance(point, point) < 1) is inside


def test_the_line_goes_along_with_a_shade_that_walks_in_its_pose():
    """In live112 one walked 127 units in a pose of 1.22 s and hit him (Grok)."""
    policy = HeuristicPolicy()
    for tick in range(9):
        act(policy, shade(tick / 10, x=400 - 15 * tick, y=8.0 * tick), at=(0, 250))
    lane = policy._lout_lunges[1, "ShadeShieldUnit"]
    assert lane.zone.origin == (280, 64) and lane.began == pytest.approx(policy._game_now - 0.8, abs=0.02)


def test_he_does_not_swing_with_the_wave_almost_there():
    """live112, 0.14 s before the hit: he stood and swung at a sword Shade 98 off (Grok)."""
    policy, near = HeuristicPolicy(), {"id": 3, "name": "ShadeSwordUnit", "x": 98.0, "y": 0.0, "angle": 180.0,
                                       "hpFrac": 1.0, "los": True}
    policy._dash_wait, policy._dash_at = 9, 0.0
    buttons = [act(policy, shade(tick / 10 if tick < 4 else None, x=330), near)[1] for tick in range(6)]
    assert ATTACK not in buttons[3:]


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


def test_two_waves_and_a_landing_behind_both():
    """A dash ended with his front still in the ordinary Shade's wave (Codex)."""
    policy, at = HeuristicPolicy(), (0.0, 0.0)
    for tick in range(8):
        pose = tick / 10 if tick < 4 else None
        move, button, _ = act(policy, shade(pose, x=473, y=45), shade(pose, ident=2, name="ShadeShieldUnitElite"), at=at)
        if button == DASH:
            x, y = combat_direction(move - 1)
            since = tick / 10 + 0.29 - 0.37
            for part in (0.75, 1.0, 1.3):
                reach = policy.config.dash_distance * part
                along = 473 - (at[0] + x * reach)
                side = abs(at[1] + y * reach - 45)
                size = _hero_half_width((1, 0))
                assert not (abs(along - front(since)) < 60 + size and side < 80 + _hero_half_width((0, 1)))
            return
        if move:
            x, y = combat_direction(move - 1)
            at = at[0] + 54 * x, at[1] + 54 * y


def test_a_slam_that_he_did_not_see_leaves_no_wave():
    """Hard rule 5: a pose seen in the picture is no launch."""
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 450}
    for gone in ([], [shade(None, x=1200)]):
        policy = HeuristicPolicy()
        for tick, enemies in enumerate([[shade(0.05, x=600)], gone, gone]):
            policy.act({"room": {"name": "C_Combat08", "depth": 28, "combat": True}, "hud": {}, "enemies": enemies,
                        "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 2, "view": view})
            assert bool(policy._lout_lunges) is (tick == 0)


def test_a_wave_seen_leaving_is_followed_when_the_shade_is_out_of_view():
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 450}
    policy = HeuristicPolicy()
    for enemies in ([shade(0.2, x=600)], [shade(0.3, x=600)], [shade(None, x=600)], [shade(None, x=1200)]):
        policy.act({"room": {"name": "C_Combat08", "depth": 28, "combat": True}, "hud": {}, "enemies": enemies,
                    "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 2, "view": view})
    assert policy._lout_lunges


def test_a_pose_seen_late_does_not_cost_the_dash_far_off():
    policy = HeuristicPolicy()
    seen = shade(0.1, x=700)
    seen["windup"]["late"] = True
    move, button, _ = act(policy, seen)
    assert move and button != DASH



@pytest.mark.parametrize("slam", [False, True])
def test_a_ballista_keeps_its_dodge_on_a_fresh_slam_line(monkeypatch, slam):
    """Every step began on the slam's line, so the dodge of the bolt refused them all (Codex)."""
    monkeypatch.setattr(planner, "load", lambda _name: None)
    policy = HeuristicPolicy(infer_stalls=False)
    trap = {"id": 7, "name": "ArcherTrap", "x": 400.0, "y": 410.0, "angle": 90.0,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.3}}
    move, _, _ = policy.act({
        "room": {"name": "C_Combat14", "depth": 33, "combat": True}, "traps": [trap], "breakables": [],
        "enemies": [shade(0.0, x=700.0, y=10.0)] if slam else [],
        "hero": {"x": 400.0, "y": 10.0, "angle": 0}, "elapsed_frames": 2})
    assert policy.escape_reason and policy.escape_reason[0] == "ballista"
    assert abs(combat_direction(move - 1)[0]) > 0.5  # off the bolt's line


@pytest.mark.parametrize("poses", [(0.0, 0.1, 0.2, 0.3), (0.3,), (0.0, 0.1, 0.2, 0.3, 0.4)])
@pytest.mark.parametrize("gone", [None, 1200.0])
def test_a_shade_gone_at_the_moment_of_the_slam_leaves_no_wave(poses, gone):
    """The pose's time was over, but he saw no slam: hard rule 5 (Antigravity)."""
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 450}
    policy = HeuristicPolicy()
    for enemies in (*([shade(age, x=600)] for age in poses), [shade(None, x=gone)] if gone else []):
        policy.act({"room": {"name": "C_Combat08", "depth": 28, "combat": True}, "hud": {}, "enemies": enemies,
                    "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 2, "view": view})
    assert not policy._lout_lunges


def slam_zone(left, x=900.0):
    policy = HeuristicPolicy()
    act(policy, shade(0.0, x=x))
    return replace(policy._lout_lunges[1, "ShadeShieldUnit"].zone, left=left)


def test_a_walk_leads_off_the_line_only_if_the_wave_leaves_it_the_time():
    zone = slam_zone(0.26)
    assert not zone.leaving((400, -83), (400, 174))  # right across the line, 0.48 s
    assert not zone.leaving((400, -106), (400, 174))  # from outside
    assert zone.leaving((400, -83), (400, -120))
    assert slam_zone(0.6).leaving((400, 0), (400, 54)) and not slam_zone(0.2).leaving((400, 0), (400, 54))


def test_a_step_towards_the_shade_does_not_count_as_leaving():
    zone = slam_zone(0.26, x=700.0)
    assert not zone.leaving((400, 0), (488.5, 44.3))
    assert not slam_zone(0.9, x=700.0).leaving((400, -1), (499, -1.5))  # along the line


def test_a_new_slam_does_not_move_the_old_wave_back():
    policy = HeuristicPolicy()
    for age in (0.0, 0.1, 0.2, 0.3, None, None, None):
        act(policy, shade(age), at=(0, 300))
    lane = policy._lout_lunges[1, "ShadeShieldUnit"]
    assert lane.released
    act(policy, shade(0.0, x=500), at=(0, 300))
    fresh = policy._lout_lunges[1, "ShadeShieldUnit"]
    assert fresh is not lane and not fresh.released and lane.zone.origin == (400, 0)
