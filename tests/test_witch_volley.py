"""Stay across the elite Witch volley's lines for the whole volley (handoff 145)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

CHARGE = "EnemyWretchCasterAttackCharge"
RIGHT, UP_RIGHT, UP, DOWN, DOWN_RIGHT, LEFT = 1, 2, 3, 7, 8, 5


def witch(x=400, y=0, name="LightRangedElite", pose_age=0.05):
    enemy = {"id": 7, "name": name, "x": x, "y": y, "angle": 180, "health": 1.0, "los": True}
    if pose_age is not None:
        enemy["windup"] = {"name": CHARGE, "ago": pose_age}
    return enemy


def obs(*enemies, room="A_Combat13"):
    return {"room": {"name": room, "depth": 9, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0, "health": 100},
            "hud": {"ammo": 0}, "enemies": list(enemies), "traps": [], "breakables": [], "projectiles": []}


def targets(view):
    rows = []
    for enemy in view["enemies"]:
        distance = math.dist((0, 0), (enemy["x"], enemy["y"]))
        rows.append((distance, 0.0, 0.0, enemy))
    return sorted(rows, key=lambda row: row[0])


def fresh():
    """A policy that has taken one decision in the room, as it would have live."""
    policy = HeuristicPolicy()
    policy.act(obs())
    return policy


def step(policy, view, action, *, now=10.0):
    """Note the volley from the drawn pose as _ranged_threats does, then post-process an action."""
    policy._game_now = now
    for _, _, _, enemy in targets(view):
        pose = enemy.get("windup") or {}
        if enemy["name"] == "LightRangedElite" and pose.get("name") == CHARGE:
            policy._note_witch_volley((enemy["id"], enemy["name"]), pose["ago"], None)
    return tuple(policy._witch_volley_step(action, view, (0.0, 0.0), targets(view), []))


def sideways(move, line=(1.0, 0.0)):
    dx, dy = combat_direction(move - 1)
    norm = math.hypot(dx, dy)
    return abs(dx * line[1] - dy * line[0]) / norm, (dx * line[0] + dy * line[1]) / norm


def test_a_hold_during_the_charge_steps_across_the_line():
    move, button, _ = step(fresh(), obs(witch()), (0, IDLE, 0))
    assert move and button == IDLE
    across, closing = sideways(move)
    # 400 units out needs 47.5 * 1110 / (540 * 345) = 0.28 of the step sideways:
    # a diagonal towards her (0.45) is enough.
    assert across >= 0.28 and closing > 0


def test_close_in_only_a_step_straight_across_is_enough():
    move, _, _ = step(fresh(), obs(witch(x=150)), (0, IDLE, 0))
    assert move in (UP, DOWN)


def test_a_walk_straight_at_the_witch_turns_off_the_line_and_still_closes():
    move, button, _ = step(fresh(), obs(witch()), (RIGHT, IDLE, 0))
    across, closing = sideways(move)
    assert move in (UP_RIGHT, DOWN_RIGHT) and button == IDLE
    assert across > 0.4 and closing > 0.8


def test_a_walk_away_along_the_line_is_turned_but_never_backwards():
    move, _, _ = step(fresh(), obs(witch()), (LEFT, IDLE, 0))
    dx, _ = combat_direction(move - 1)
    assert move != LEFT and dx < 0


def test_a_walk_already_across_the_line_is_kept():
    assert step(fresh(), obs(witch()), (UP, IDLE, 0)) == (UP, IDLE, 0)


@pytest.mark.parametrize("button", [ATTACK, CAST, DASH])
def test_swings_casts_and_dashes_are_kept(button):
    assert step(fresh(), obs(witch(x=120)), (0, button, 0)) == (0, button, 0)


def test_the_step_lasts_past_the_pose_until_the_last_bolt_has_passed():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), now=10.0)  # charge drawn since 9.95
    gone = obs(witch(pose_age=None))
    # Third shot at 9.95 + 0.55, then (400 - 55) / 570 = 0.61 s of flight.
    assert step(policy, gone, (RIGHT, IDLE, 0), now=10.9)[0] != RIGHT
    assert step(policy, gone, (RIGHT, IDLE, 0), now=11.25) == (RIGHT, IDLE, 0)


def test_a_release_with_no_charge_seen_is_left_to_the_bolt_lane_guard():
    policy = fresh()
    policy._game_now = 10.0
    policy._note_witch_volley((7, "LightRangedElite"), None, 0.05)
    view = obs(witch(pose_age=None))
    assert policy._witch_volley_step((0, IDLE, 0), view, (0.0, 0.0), targets(view), []) == (0, IDLE, 0)


def test_a_late_release_in_the_volley_extends_it():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), now=10.0)  # charge drawn since 9.95
    gone = obs(witch(pose_age=None))
    policy._game_now = 10.58
    policy._note_witch_volley((7, "LightRangedElite"), None, 0.0)  # the third shot, a little late
    # (400 - 55) / 570 = 0.61 s of flight from 10.58, not from 9.95 + 0.55:
    # the volley ends at 11.29 instead of 11.21.
    assert step(policy, gone, (RIGHT, IDLE, 0), now=11.25)[0] != RIGHT
    assert step(policy, gone, (RIGHT, IDLE, 0), now=11.32) == (RIGHT, IDLE, 0)


def test_a_distant_witch_needs_less_of_the_step_sideways():
    # 1000 units out: 47.5 * 1110 / (540 * 945) = 0.10 of the step is enough,
    # so a diagonal approach (0.44) is kept.
    assert step(fresh(), obs(witch(x=1000)), (UP_RIGHT, IDLE, 0)) == (UP_RIGHT, IDLE, 0)
    assert step(fresh(), obs(witch(x=1000)), (RIGHT, IDLE, 0))[0] != RIGHT


def test_out_of_bolt_reach_nothing_changes():
    assert step(fresh(), obs(witch(x=1400)), (RIGHT, IDLE, 0)) == (RIGHT, IDLE, 0)


def test_the_regular_witch_is_unaffected():
    view = obs(witch(name="LightRanged"))
    assert step(fresh(), view, (0, IDLE, 0)) == (0, IDLE, 0)
    assert step(fresh(), view, (RIGHT, IDLE, 0)) == (RIGHT, IDLE, 0)


def test_the_switch_turns_it_off():
    policy = fresh()
    policy.witch_volley_steps = False
    assert step(policy, obs(witch()), (0, IDLE, 0)) == (0, IDLE, 0)


def test_the_side_is_kept_through_a_volley():
    policy = fresh()
    first = step(policy, obs(witch()), (0, IDLE, 0), now=10.0)[0]
    second = step(policy, obs(witch(pose_age=0.15)), (0, IDLE, 0), now=10.1)[0]
    assert first == second


def test_a_new_room_forgets_the_volley():
    policy = HeuristicPolicy()
    policy.act(obs(witch()))
    assert policy._witch_volleys
    policy.act(obs(room="A_Combat14"))
    assert not policy._witch_volleys


def run(policy, view, decisions, charging):
    moves = []
    for decision in range(decisions):
        for enemy in view["enemies"]:
            if charging:
                enemy["windup"] = {"name": CHARGE, "ago": round(0.05 * (decision % 5), 2)}
            else:
                enemy.pop("windup", None)
        move, button, _ = map(int, policy.act(view))
        moves.append(move)
        if move and button == IDLE:
            dx, dy = combat_direction(move - 1)
            view["hero"]["x"] += 50 * dx
            view["hero"]["y"] += 50 * dy
    return moves


@pytest.mark.parametrize("on", [True, False])
def test_a_full_decision_never_walks_straight_at_a_charging_elite_witch(on):
    """Through act(), during the press (live088 A_Combat13): the press used to walk the line in."""
    policy = HeuristicPolicy()
    policy.witch_volley_steps = on
    view = obs(witch(x=1100, pose_age=None))
    run(policy, view, 16, charging=False)  # walks in along y = 0; no swing, so the press starts
    assert policy._witch_pressing
    start = view["hero"]["x"]
    moves = run(policy, view, 6, charging=True)
    assert (RIGHT in moves) is not on
    if on:
        assert view["hero"]["x"] - start > 150  # still closing in: 300 units out at the start
