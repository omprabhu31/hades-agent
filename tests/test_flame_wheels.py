"""Visible Flame Wheel chase, collision timing and shared dash priority."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _Spear, _flame_wheel_contains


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
    move, button, _ = policy.act(scene(wheel(190, elite=elite)))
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
    policy.act(scene(wheel(250, age=None)))
    move, button, _ = policy.act(scene(wheel(190, age=None)))
    assert (move, button) == (1, DASH)
    assert policy.escape_reason[:2] == ("wheel dash", 1)


def test_wheel_samples_are_dropped_when_it_leaves_the_picture(policy):
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 400}
    policy.act(scene(wheel(250, age=None), view=view))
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
    move, button, _ = policy.act(scene(wheel(190), other))
    assert button == DASH and move != 1
    ux, uy = combat_direction(move - 1)
    for part in (0.75, 1.0, 1.3):
        reach = policy.config.dash_distance * part
        assert not _flame_wheel_contains(ux * reach - other["x"], uy * reach - other["y"])


def test_earlier_chariot_ram_takes_the_dash(policy):
    chariot = {"id": 2, "name": "Chariot", "x": -260, "y": 0, "angle": 0,
               "hpFrac": 1, "los": True,
               "windup": {"kind": "pose", "name": "ChariotAttackCharge", "ago": 0.7}}
    move, button, _ = policy.act(scene(wheel(190), chariot))
    assert button == DASH and combat_direction(move - 1)[0] < -0.7
    assert policy._chariot_move == move


def test_arrow_crossing_keeps_its_heading(policy):
    policy.act(scene())
    policy._arrow_lines = [(1.0, 0.0)]
    action = (3, IDLE, 0)
    assert policy._flame_wheel_guard(scene(wheel(190)), (0, 0), action) == action


def test_dash_recharging_leaves_the_blast_on_foot(policy):
    policy._dash_wait = 2
    policy._dash_at = 0.0
    move, button, _ = policy.act(scene(wheel(110)))
    assert button == IDLE and combat_direction(move - 1)[0] < -0.7
    assert policy.escape_reason[:2] == ("wheel walk", 1)


def test_visible_splitter_orb_reserves_the_dash(policy):
    # A westbound orb approaching along the east-west line.
    obs = scene(wheel(190), splitShotEvents=[
        {"kind": "launch", "age": 0.1, "x": 175, "y": 0, "bearing": 180},
    ])
    _, button, _ = policy.act(obs)
    assert policy._splitter_orbs[1]
    assert button != DASH


def test_first_sight_of_late_pose_respects_a_running_wheel(policy):
    enemy = wheel(210, age=0)
    enemy["windup"]["late"] = True
    assert tuple(policy.act(scene(enemy))[:2]) == (1, DASH)


def test_visible_sprinting_overrides_young_pose_age(policy):
    policy.act(scene(wheel(270, age=0)))
    assert tuple(policy.act(scene(wheel(210, age=0.1)))[:2]) == (1, DASH)


def test_stall_recovery_yields_to_the_wheel(policy, monkeypatch):
    def stalled(_obs, position):
        policy._stall_origin = position

    monkeypatch.setattr(policy, "_observe_motion", stalled)
    monkeypatch.setattr(policy, "_recover_movement", lambda *_: (3, IDLE))
    assert tuple(policy.act(scene(wheel(210)))[:2]) == (1, DASH)


def test_dash_prefers_a_landing_outside_the_next_spear_leap(policy):
    policy.act(scene())
    spear = _Spear(0, policy._game_now, policy._game_now + 0.4, policy._game_now,
                   (180, -200), 0, True, (180, -200))
    policy._spears[2] = spear
    move, button, _ = policy._flame_wheel_guard(scene(wheel(210)), (0, 0), (0, IDLE, 0))
    assert button == DASH and move != 1


def test_blocked_forward_dash_can_go_back_and_clear_the_wheel(policy, monkeypatch):
    monkeypatch.setattr(policy, "_heading_clear", lambda _o, _p, move, *_: move in (3, 5))
    move, button, _ = policy.act(scene(wheel(210)))
    assert (move, button) == (5, DASH)


@pytest.mark.parametrize("hazard", ["bolt", "hoplite"])
def test_short_dash_landings_also_clear_spear_traps(policy, monkeypatch, hazard):
    policy.act(scene())
    def short_landing(end):
        return 220 < end[0] < 230 and abs(end[1]) < 5

    obs = scene(wheel(210))
    if hazard == "bolt":
        monkeypatch.setattr(policy, "_on_bolt_line", short_landing)
    else:
        obs["traps"] = [{"name": "PhalanxTrap", "x": 225, "y": 0}]
        monkeypatch.setattr(policy, "_phalanx_hot", lambda _trap: True)
        monkeypatch.setattr(policy, "_phalanx_contains", lambda _trap, end: short_landing(end))
    move, button, _ = policy._flame_wheel_guard(obs, (0, 0), (0, IDLE, 0))
    assert button == DASH and move != 1


@pytest.mark.parametrize("button", [ATTACK, CAST, SPECIAL])
def test_no_safe_exit_suppresses_rooting_inside_the_blast(policy, monkeypatch, button):
    policy.act(scene())
    monkeypatch.setattr(policy, "_heading_clear", lambda *_: False)
    assert policy._flame_wheel_guard(scene(wheel(80)), (0, 0), (0, button, 0)) == (0, IDLE, 0)


def test_only_open_walk_does_not_go_deeper_into_the_blast(policy, monkeypatch):
    policy.act(scene())
    policy._dash_wait = 2
    policy._dash_at = policy._game_now
    monkeypatch.setattr(policy, "_heading_clear", lambda _o, _p, move, *_: move == 1)
    assert policy._flame_wheel_guard(scene(wheel(80)), (0, 0), (0, IDLE, 0)) == (0, IDLE, 0)


def test_running_pose_held_at_a_wall_leaves_time_to_swing(policy):
    policy.act(scene())
    policy._flame_wheel_samples[1] = ((213, 0), policy._game_now - policy._frame_delta_seconds)
    action = (0, ATTACK, 0)
    assert policy._flame_wheel_guard(scene(wheel(212, age=0.9)), (0, 0), action) == action


def test_the_leap_touches_as_few_landings_as_it_can(policy, monkeypatch):
    """Around a leap no forward heading is clear at every length of the dash."""
    policy.act(scene())
    policy._spears[2] = _Spear(0, policy._game_now, policy._game_now + 0.4, policy._game_now,
                               (180, -200), 0, True, (180, -200))
    # 1 is straight ahead: every landing under the leap; of the others only the nearest.
    monkeypatch.setattr(policy, "_under_spear",
                        lambda _spear, end: math.hypot(*end) < 230 or abs(end[1]) < 5)
    move, button, _ = policy._flame_wheel_guard(scene(wheel(210)), (0, 0), (0, IDLE, 0))
    assert button == DASH and move in (2, 8)


@pytest.mark.parametrize("gap", [180, 200, 215])
def test_a_wheel_that_his_blow_throws_back_is_no_sprint(policy, gap):
    policy.act(scene(wheel(gap - 60, age=0.05)))
    policy._dash_wait = 0
    assert policy.act(scene(wheel(gap, age=0.15)))[1] != DASH


def test_the_first_moment_of_a_run_is_not_held_up(policy):
    policy.act(scene())
    policy._flame_wheel_samples[1] = ((208, 0), policy._game_now - policy._frame_delta_seconds)
    _, button, _ = policy._flame_wheel_guard(scene(wheel(205, age=0.505)), (0, 0), (0, ATTACK, 0))
    assert button != ATTACK


def test_approach_cannot_turn_back_into_two_pursuers_after_dash(policy):
    policy.act(scene())
    policy._dash_at = policy._game_now - 0.24
    policy._dash_wait = 2
    policy._previous_move = 5
    obs = scene(wheel(270, 45), wheel(310, -45, ident=2, elite=True))

    move, button, _ = policy._flame_wheel_guard(obs, (0, 0), (1, IDLE, 0))

    assert (move, button) == (5, IDLE)
    assert policy.escape_reason[:2] == ("wheel walk", 1)


@pytest.mark.parametrize("checked_heading", [0, 6])
def test_ranged_hold_only_yields_to_a_checked_walk(policy, checked_heading):
    policy.act(scene())
    policy._dash_at = policy._game_now - 0.35
    policy._dash_wait = 2
    policy._ranged_walk = policy.reflex_movement = True
    policy._ranged_walk_check = lambda heading: heading == checked_heading

    move, button, _ = policy._flame_wheel_guard(scene(wheel(270)), (0, 0), (0, IDLE, 0))

    assert (move, button) == (checked_heading, IDLE)


def test_blocked_exits_do_not_send_an_approach_towards_a_running_wheel(policy, monkeypatch):
    policy.act(scene())
    monkeypatch.setattr(policy, "_heading_clear", lambda *_: False)

    move, button, _ = policy._flame_wheel_guard(scene(wheel(90)), (0, 0), (1, IDLE, 0))

    assert (move, button) == (0, IDLE)
    assert policy.escape_reason[:2] == ("wheel hold", 1)


def _recharging(policy):
    policy.act(scene())
    policy._dash_at = policy._game_now - 0.35
    policy._dash_wait = 2


def test_wheels_all_round_him_get_a_step_and_not_a_hold(policy):
    _recharging(policy)
    obs = scene(wheel(240), wheel(-125, 216.5, ident=2), wheel(-125, -216.5, ident=3))

    move, button, _ = policy._flame_wheel_guard(obs, (0, 0), (0, ATTACK, 0))

    assert move and button == IDLE
    assert policy.escape_reason[0] == "wheel walk"


@pytest.mark.parametrize("hazard", ["wall", "bolt", "pit"])
def test_a_run_already_under_way_is_checked_like_any_other(policy, monkeypatch, hazard):
    _recharging(policy)
    if hazard == "wall":
        real = policy._heading_clear
        monkeypatch.setattr(policy, "_heading_clear", lambda obs, at, heading, *rest: heading != 5 and real(
            obs, at, heading, *rest))
    elif hazard == "pit":
        monkeypatch.setattr(policy, "_dash_clears_pits", lambda obs, at, heading, **_: heading != 5)
    else:
        monkeypatch.setattr(policy, "_on_bolt_line", lambda end: end[0] < -1 and abs(end[1]) < 1)

    move, button, _ = policy._flame_wheel_guard(scene(wheel(250)), (0, 0), (5, IDLE, 0))

    assert button == IDLE and move not in (0, 5)


def test_wheel_run_steers_a_blocked_blade_dodge_along_clear_floor(policy, monkeypatch):
    policy.act(scene())
    policy._dash_at = policy._game_now - 0.35
    policy._dash_wait = 2
    policy.reflex_movement = True
    policy._dodge_cue = ((2, "ShadeSwordUnit", "ShadeSword_PreAttack"), 0.4, 2)
    shade = {"id": 2, "name": "ShadeSwordUnit", "x": 120, "y": 200, "angle": 0,
             "windup": {"name": "ShadeSword_PreAttack", "ago": 0.4}}
    monkeypatch.setattr(policy, "_heading_clear", lambda _o, _p, move, *_: move == 5)

    action = policy._flame_wheel_guard(scene(wheel(270), shade), (0, 0), (2, IDLE, 0))

    assert action[:2] == (5, IDLE)
