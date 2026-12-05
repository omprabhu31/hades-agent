"""Offline decisions from trimmed, visible Alecto bridge frames."""

from copy import deepcopy

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.macro import planner


def frame(hero, boss, cue=None):
    x, y, angle = hero
    bx, by, facing = boss
    enemy = {"id": 510595, "name": "Harpy2", "x": bx, "y": by,
             "angle": facing, "boss": True, "los": True, "hpFrac": 0.7}
    if cue:
        enemy["windup"] = {"kind": "pose", "name": cue[0], "ago": cue[1]}
    return {
        "hero": {"x": x, "y": y, "angle": angle, "weapon": "SwordWeapon"},
        "room": {"name": "A_Boss02", "depth": 14, "combat": True},
        "enemies": [enemy],
    }


def offset(action):
    assert action[0]
    return combat_direction(action[0] - 1)


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    # Evaluate the reaction itself independently of optional local room maps.
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


def test_rage_spacing_and_short_pose_handoff():
    # live052c 128010, then the same positions after the pose disappears.
    obs = frame((5256, 4579.2, 0.1), (5307.2, 4575.7, 184), ("AlectoRageBuild_Start", 0.01))
    quiet = deepcopy(obs)
    del quiet["enemies"][0]["windup"]
    spacing = HeuristicPolicy(infer_stalls=False)
    assert offset(spacing.act(quiet))[0] < 0

    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert action[1] == DASH
    assert offset(action)[0] < 0

    # Reposition outside the close-range spacing, inside the wider rage reflex.
    quiet["hero"]["x"] -= 100
    assert offset(policy.act(quiet))[0] < 0


@pytest.mark.parametrize("hero,boss,cue", [
    # live052c 128205, 128645 and session055 2467, immediately before release.
    ((5258.9, 4464.7, 315), (5287.4, 4516.2, 166.3), ("Fury2BeamCharge", 0.48)),
    ((5362.4, 4645.1, 24.7), (5551, 4558.4, 204.8), ("AlectoWhipShotCharge", 1.0)),
    ((6053.5, 4847.6, 173.8), (5875.5, 4849.2, 359.6), ("Fury2LungeCharge", 0.69)),
])
def test_whips_and_lunge_guard_release(hero, boss, cue):
    obs = frame(hero, boss, cue)
    policy = HeuristicPolicy(infer_stalls=False)
    first = policy.act(obs)
    dx, dy = offset(first)
    zone, _, _ = policy._alecto_release
    point = hero[:2]
    end = point[0] + dx * 300, point[1] + dy * 300
    assert first[1] == DASH
    assert zone.clearance(end, end) > zone.clearance(point, point)

    del obs["enemies"][0]["windup"]
    second = policy.act(obs)
    assert policy.reflex_movement
    assert second[1] != DASH


def test_alecto_lightning_warning_moves_hero_and_leaves_on_expiry():
    # live052c 128568 and 128577, the circle is under stationary Zagreus.
    obs = frame((5362.4, 4645.1, 24.8), (5555.1, 4556.3, 219.7))
    warning = {"kind": "HarpyLightningAlecto", "x": 5362.4, "y": 4645.1, "age": 0.21}
    obs["groundWarnings"] = [warning]
    policy = HeuristicPolicy(infer_stalls=False)
    walking = policy.act(obs)
    dx, dy = offset(walking)
    assert abs(dy) > abs(dx)  # short axis of the floor ellipse
    assert walking[1] != ATTACK
    warning["age"] = 0.70
    assert policy.act(obs)[1] == DASH
    del obs["groundWarnings"]
    assert HeuristicPolicy().act(obs)[1] == ATTACK


@pytest.mark.parametrize("name,room", [("Harpy", "A_Boss01"), ("HeavyMelee", "A_Combat01")])
def test_alecto_warnings_and_state_do_not_change_other_rooms(name, room):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = frame((5362.4, 4645.1, 24.8), (5555.1, 4556.3, 219.7),
                ("AlectoWhipShotCharge", 1.0))
    policy.act(obs)
    obs["room"]["name"] = room
    obs["enemies"][0]["name"] = name
    del obs["enemies"][0]["windup"]
    obs["groundWarnings"] = [{"kind": "HarpyLightningAlecto", "x": 5362.4, "y": 4645.1, "age": 0.7}]
    baseline = deepcopy(obs)
    del baseline["groundWarnings"]
    assert tuple(HeuristicPolicy().act(obs)) == tuple(HeuristicPolicy().act(baseline))
    policy.act(obs)
    assert policy._alecto_release is None


@pytest.mark.parametrize("hero,boss,turn", [
    # live052c 128013, 128067 and 128133, with no active rage hold.
    ((5168.3, 4579.2, 180), (5307.2, 4575.7, 184), 1),
    ((5169.2, 4545.7, 180), (5302.7, 4573.4, 155.3), 1),
    ((4691.5, 4143.5, 333.4), (4570.2, 4082.9, 330), -1),
])
def test_alecto_spacing_allows_turning_into_sword_range(hero, boss, turn):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = frame(hero, boss)
    assert offset(policy.act(obs))[0] * turn > 0
    assert not policy.reflex_movement

    # The turn exposes the next sword swing.
    obs["hero"]["angle"] = 0 if turn > 0 else 135
    assert policy.act(obs)[1] == ATTACK


def test_alecto_spacing_allows_skirt_around_spike_trap():
    # live052c 128175, with the spike plate that blocks the eastward approach.
    obs = frame((4695.1, 4392.3, 0), (5333.5, 4523.9, 330))
    obs["traps"] = [{"id": 510490, "name": "SpikeTrap", "x": 4848.9, "y": 4299.3}]
    policy = HeuristicPolicy(infer_stalls=False)
    dx, dy = offset(policy.act(obs))
    assert dx == pytest.approx(0)
    assert dy > 0
    assert not policy.reflex_movement


def test_alecto_lunge_dash_before_short_release():
    # session056b 35223, one bridge sample before the lunge and rage beam hit.
    obs = frame((6040.9, 5060.2, 0), (5974.6, 5023.6, 340.2), ("Fury2LungeCharge", 0.43))
    obs["enemies"].append({"id": 1000001, "name": "PunchingBagUnit", "x": 5925.5,
                           "y": 5060.5, "angle": 357.8, "los": True, "hpFrac": 0.36})
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(obs)[1] == DASH


@pytest.mark.parametrize("age,replacement", [
    (0.05, None),
    (0.05, "AlectoRageBuild_Start"),
    (0.43, "AlectoRageBuild_Start"),
])
def test_alecto_clears_lane_when_charge_is_interrupted(age, replacement):
    # Model an interruption of the charge seen in session056b 35223.
    obs = frame((6040.9, 5060.2, 0), (5974.6, 5023.6, 340.2), ("Fury2LungeCharge", age))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    assert policy._alecto_release is not None
    if replacement is None:
        del obs["enemies"][0]["windup"]
    else:
        obs["enemies"][0]["windup"] = {"kind": "pose", "name": replacement, "ago": 0.01}
    policy.act(obs)
    assert policy._alecto_release is None


def test_rage_spacing_covers_later_volleys_and_expires():
    # session058 109299 and 109327, with two rage hits at 109329.
    policy = HeuristicPolicy(infer_stalls=False)
    start = frame((5050.8, 5002.6, 206.6), (5211.9, 4604.9, 255.1),
                  ("AlectoRageBuild_Start", 0.01))
    policy.act(start)
    later = frame((5094.1, 4664.4, 153.4), (5211.9, 4604.9, 255.1))
    later["elapsed_frames"] = 28
    escape = policy.act(later)
    assert policy.reflex_movement
    assert escape[1] == DASH
    dx, dy = offset(escape)
    assert dx < 0 or dy > 0

    # Once the last volley has left the boss, ordinary 058 spacing resumes.
    later["elapsed_frames"] = 45
    later["hero"]["angle"] = 27
    assert policy.act(later)[1] == ATTACK


def test_point_blank_escape_releases_sword_without_a_sampled_rage_pose():
    # session059 80308, two frames before seven overlapping rage bolts hit.
    obs = frame((5710, 4554.7, 0), (5799.8, 4537.5, 177.6))
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert offset(action)[0] < 0
    assert action[1] != ATTACK
    assert policy.reflex_movement
