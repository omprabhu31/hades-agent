"""Visible Flame Wheel chase, collision timing and shared dash priority."""
import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _flame_wheel_contains


def wheel(x, y=0, *, age=0.8, ident=1, elite=False, angle=180):
    row = {"id": ident, "name": "ChariotSuicideElite" if elite else "ChariotSuicide",
           "x": x, "y": y, "angle": angle, "hpFrac": 1, "los": True}
    if age is not None:
        row["windup"] = {"kind": "pose", "name": "SuicideChariotAttackCharge", "ago": age}
    return row


def scene(*enemies, room="C_Combat99", **extra):
    return {"hero": {"x": 0, "y": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0},
            "room": {"name": room, "depth": 30, "combat": True}, "elapsed_frames": 2,
            "enemies": list(enemies), **extra}


@pytest.fixture
def policy(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _name: None)
    return HeuristicPolicy(infer_stalls=False)


@pytest.mark.parametrize("elite", [False, True])
def test_dash_toward_a_running_wheel_as_it_arrives(policy, elite):
    move, button, _ = policy.act(scene(wheel(250, elite=elite)))
    assert (move, button) == (1, DASH)
    assert policy.escape_reason[:2] == ("wheel dash", 1)


def test_windup_allows_a_swing_outside_the_blast(policy):
    _, button, _ = policy.act(scene(wheel(220, age=0.0)))
    assert button == ATTACK


def test_cast_cannot_root_him_through_the_arrival(policy):
    obs = scene(wheel(460))
    policy.act(obs)
    action = (0, CAST, 0)
    assert policy._flame_wheel_guard(obs, (0, 0), action) == (0, IDLE, 0)


def test_wheel_can_still_be_seen_rushing_after_the_pose_ends(policy):
    policy.act(scene(wheel(310, age=None)))
    move, button, _ = policy.act(scene(wheel(250, age=None)))
    assert (move, button) == (1, DASH)
    assert policy.escape_reason[:2] == ("wheel dash", 1)


def test_wheel_samples_are_dropped_when_it_leaves_the_picture(policy):
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 400}
    policy.act(scene(wheel(310, age=None), view=view))
    policy.act(scene(wheel(1100, age=None), view=view))
    assert not policy._flame_wheel_samples
    policy.act(scene(wheel(250, age=None), view=view))
    assert not policy.escape_reason


def test_last_seen_and_search_places_do_not_count_as_wheels(policy):
    remembered = {**wheel(245), "lastSeen": True}
    search = {**wheel(235, ident=-234), "name": "SearchPlace"}
    action = (0, IDLE, 0)
    assert policy._flame_wheel_guard(scene(remembered, search), (0, 0), action) == action
    assert not policy._flame_wheel_samples


def test_dash_lands_clear_of_a_second_wheel(policy):
    other = wheel(385, age=0.0, ident=2)
    move, button, _ = policy.act(scene(wheel(250), other))
    assert button == DASH and move != 1
    ux, uy = combat_direction(move - 1)
    for part in (0.75, 1.0, 1.3):
        reach = policy.config.dash_distance * part
        assert not _flame_wheel_contains(ux * reach - other["x"], uy * reach - other["y"])


def test_earlier_chariot_ram_takes_the_dash(policy):
    chariot = {"id": 2, "name": "Chariot", "x": -260, "y": 0, "angle": 0,
               "hpFrac": 1, "los": True,
               "windup": {"kind": "pose", "name": "ChariotAttackCharge", "ago": 0.7}}
    move, button, _ = policy.act(scene(wheel(250), chariot))
    assert button == DASH and combat_direction(move - 1)[0] < -0.7
    assert policy._chariot_move == move


def test_arrow_crossing_keeps_its_heading(policy):
    policy.act(scene())
    policy._arrow_lines = [(1.0, 0.0)]
    action = (3, IDLE, 0)
    assert policy._flame_wheel_guard(scene(wheel(250)), (0, 0), action) == action


def test_dash_recharging_leaves_the_blast_on_foot(policy):
    policy._dash_wait = 2
    policy._dash_at = 0.0
    move, button, _ = policy.act(scene(wheel(110)))
    assert button == IDLE and combat_direction(move - 1)[0] < -0.7
    assert policy.escape_reason[:2] == ("wheel walk", 1)


def test_visible_splitter_orb_reserves_the_dash(policy):
    # A westbound orb approaching along the east-west line.
    obs = scene(wheel(250), splitShotEvents=[
        {"kind": "launch", "age": 0.1, "x": 175, "y": 0, "bearing": 180},
    ])
    _, button, _ = policy.act(obs)
    assert policy._splitter_orbs[1]
    assert button != DASH
