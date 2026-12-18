"""Leave the elite Witch volley's lane and stay out until its last bolt has passed (handoff 145).

All three bolts fly down one lane, from the Witch through where the hero
stood when the charge began (measured on live084-088, runtime/analysis/145)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

CHARGE = "EnemyWretchCasterAttackCharge"
RIGHT, UP_RIGHT, UP, LEFT, DOWN, DOWN_RIGHT = 1, 2, 3, 5, 7, 8
HIT = 24 + 20  # bolt half-width plus hero radius


def witch(x=400, y=0, name="LightRangedElite", pose_age=0.05):
    enemy = {"id": 7, "name": name, "x": x, "y": y, "angle": 180, "health": 1.0, "los": True}
    if pose_age is not None:
        enemy["windup"] = {"name": CHARGE, "ago": pose_age}
    return enemy


def obs(*enemies, room="A_Combat13", hero=(0, 0)):
    return {"room": {"name": room, "depth": 9, "combat": True},
            "hero": {"x": hero[0], "y": hero[1], "angle": 0, "health": 100},
            "hud": {"ammo": 0}, "enemies": list(enemies), "traps": [], "breakables": [], "projectiles": []}


def targets(view):
    hero = view["hero"]["x"], view["hero"]["y"]
    rows = [(math.dist(hero, (enemy["x"], enemy["y"])), 0.0, 0.0, enemy) for enemy in view["enemies"]]
    return sorted(rows, key=lambda row: row[0])


def fresh():
    """A policy that has taken one decision in the room, as it would have live."""
    policy = HeuristicPolicy()
    policy.act(obs())
    return policy


def step(policy, view, action, *, now=10.0, aim=None):
    """Note the drawn charge as _ranged_threats does (the hero stood at `aim`), then post-process."""
    policy._game_now = now
    hero = (float(view["hero"]["x"]), float(view["hero"]["y"]))
    # The lane's aim point comes from the hero's recorded path; give it the
    # position the hero had at the charge.
    policy._hero_trail.clear()
    policy._hero_trail.append((now - 1.0, aim or hero))
    for _, _, _, enemy in targets(view):
        pose = enemy.get("windup") or {}
        if enemy["name"] == "LightRangedElite" and pose.get("name") == CHARGE:
            policy._note_witch_volley((enemy["id"], enemy["name"]), (enemy["x"], enemy["y"]),
                                      aim or hero, pose["ago"], None)
    return tuple(policy._witch_volley_step(action, view, hero, targets(view), []))


def end_of(move, start=(0.0, 0.0), reach=105.0):
    dx, dy = combat_direction(move - 1)
    return start[0] + dx * reach, start[1] + dy * reach


def test_a_hold_in_the_lane_steps_out_of_it():
    move, button, _ = step(fresh(), obs(witch()), (0, IDLE, 0))
    assert move and button == IDLE
    assert abs(end_of(move)[1]) > HIT  # the lane is y = 0


def test_a_walk_down_the_lane_turns_out_of_it_and_still_closes():
    move, _, _ = step(fresh(), obs(witch()), (RIGHT, IDLE, 0))
    dx, dy = combat_direction(move - 1)
    assert dx > 0 and abs(end_of(move, reach=54)[1]) >= 0.3 * 54  # the real step leaves by 16 or more


def test_beside_the_lane_a_walk_straight_in_turns_across_her_line():
    """Bolts may be aimed at the hero at release (handoff 145 round 3), so a
    walk straight at her is turned even beside the lane, to a diagonal out of
    swing range, and a hold becomes a step."""
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), aim=(0.0, 0.0))  # the lane runs through the origin
    view = obs(witch(pose_age=0.1), hero=(0, 120))
    move, _, _ = step(policy, view, (RIGHT, IDLE, 0), now=10.05)
    dx, dy = combat_direction(move - 1)
    assert move != RIGHT and dx > 0 and dy > 0  # closing, and away from the lane
    assert step(policy, view, (0, IDLE, 0), now=10.1)[0] != 0


def test_in_swing_range_the_step_goes_straight_across():
    policy = fresh()
    view = obs(witch(x=200), hero=(0, 0))
    move, _, _ = step(policy, view, (0, IDLE, 0))
    assert move in (UP, DOWN)


def test_a_walk_into_the_lane_is_turned_away():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), aim=(0.0, 0.0))
    view = obs(witch(pose_age=0.1), hero=(0, 100))
    move, _, _ = step(policy, view, (UP, IDLE, 0), now=10.05)  # UP is -y, towards the lane
    assert move != UP and end_of(move, (0, 100))[1] > HIT


def test_the_step_keeps_the_side_the_hero_is_on():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), aim=(0.0, 0.0))
    view = obs(witch(pose_age=0.1), hero=(0, 10))
    move, _, _ = step(policy, view, (0, IDLE, 0), now=10.05)
    assert end_of(move, (0, 10))[1] > HIT


def test_a_blocked_side_crosses_to_the_other(monkeypatch):
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), aim=(0.0, 0.0))
    down = {move for move in range(1, 9) if combat_direction(move - 1)[1] > 0}  # the hero's own side, +y
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda obs, position, move, reach: move not in down)
    view = obs(witch(pose_age=0.1), hero=(0, 10))
    move, _, _ = step(policy, view, (0, IDLE, 0), now=10.05)
    assert end_of(move, (0, 10))[1] < -HIT


def test_a_blocked_side_far_off_centre_is_not_crossed_deeper_in(monkeypatch):
    """Judged by the real 54-unit step (Codex, round 3): from 30 off-centre, a
    step across ends 24 the other side, deeper in, so it is not taken."""
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), aim=(0.0, 0.0))
    down = {move for move in range(1, 9) if combat_direction(move - 1)[1] > 0}
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda obs, position, move, reach: move not in down)
    view = obs(witch(pose_age=0.1), hero=(0, 30))
    move, _, _ = step(policy, view, (0, IDLE, 0), now=10.05)
    assert move == 0 or combat_direction(move - 1)[1] >= 0


def test_an_open_own_side_comes_before_crossing_the_lane(monkeypatch):
    """Codex, round 4: a Witch 80 east, the lane through (0, 17), so the hero
    stands on its -y side; only up-left (own side, not straight across her
    line) and down (across the lane's centre) are clear. Up-left it is."""
    policy = fresh()
    view = obs(witch(x=80))
    step(policy, view, (0, IDLE, 0), aim=(0.0, 17.0))
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda obs, position, move, reach: move in (4, DOWN))
    assert step(policy, obs(witch(x=80, pose_age=0.1)), (0, IDLE, 0), now=10.05)[0] == 4


def test_a_hold_clear_of_the_lanes_with_no_witch_in_reach_is_kept():
    """Codex, round 4: a volley 1,500 units away has no tracking line to cross."""
    assert step(fresh(), obs(witch(x=1500)), (0, IDLE, 0)) == (0, IDLE, 0)


def test_every_exit_blocked_keeps_the_action(monkeypatch):
    policy = fresh()
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda *args: False)
    assert step(policy, obs(witch()), (RIGHT, IDLE, 0)) == (RIGHT, IDLE, 0)


@pytest.mark.parametrize("button", [ATTACK, CAST, DASH])
def test_swings_casts_and_dashes_are_kept(button):
    assert step(fresh(), obs(witch(x=120)), (0, button, 0)) == (0, button, 0)


def test_the_lane_lasts_past_the_pose_until_the_last_bolt_has_passed():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), now=10.0)  # charge drawn since 9.95
    gone = obs(witch(pose_age=None))
    # Third shot at 9.95 + 0.55, then (400 - 55) / 570 = 0.61 s of flight.
    assert step(policy, gone, (RIGHT, IDLE, 0), now=10.9)[0] != RIGHT
    assert step(policy, gone, (RIGHT, IDLE, 0), now=11.25) == (RIGHT, IDLE, 0)


def test_a_witch_that_leaves_view_mid_volley_keeps_her_lane():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), now=10.0)
    assert step(policy, obs(), (RIGHT, IDLE, 0), now=10.5)[0] != RIGHT


def test_a_release_with_no_charge_seen_is_left_to_the_bolt_lane_guard():
    policy = fresh()
    policy._game_now = 10.0
    policy._note_witch_volley((7, "LightRangedElite"), (400.0, 0.0), (0.0, 0.0), None, 0.05)
    view = obs(witch(pose_age=None))
    assert policy._witch_volley_step((0, IDLE, 0), view, (0.0, 0.0), targets(view), []) == (0, IDLE, 0)


def test_a_late_release_in_the_volley_extends_it():
    policy = fresh()
    step(policy, obs(witch()), (0, IDLE, 0), now=10.0)  # charge drawn since 9.95
    gone = obs(witch(pose_age=None))
    policy._game_now = 10.58
    policy._note_witch_volley((7, "LightRangedElite"), (400.0, 0.0), (0.0, 0.0), None, 0.0)
    # (400 - 55) / 570 = 0.61 s of flight from 10.58: the volley ends at 11.29, not 11.21.
    assert step(policy, gone, (RIGHT, IDLE, 0), now=11.25)[0] != RIGHT
    assert step(policy, gone, (RIGHT, IDLE, 0), now=11.32) == (RIGHT, IDLE, 0)


def test_beyond_bolt_reach_nothing_changes():
    assert step(fresh(), obs(witch(x=1400)), (RIGHT, IDLE, 0)) == (RIGHT, IDLE, 0)


def test_the_regular_witch_is_unaffected():
    view = obs(witch(name="LightRanged"))
    assert step(fresh(), view, (0, IDLE, 0)) == (0, IDLE, 0)
    assert step(fresh(), view, (RIGHT, IDLE, 0)) == (RIGHT, IDLE, 0)


def test_the_switch_turns_it_off():
    policy = fresh()
    policy.witch_volley_steps = False
    assert step(policy, obs(witch()), (0, IDLE, 0)) == (0, IDLE, 0)


def test_a_new_room_forgets_the_volley():
    policy = HeuristicPolicy()
    policy.act(obs(witch()))
    assert policy._witch_volleys
    policy.act(obs(room="A_Combat14"))
    assert not policy._witch_volleys


def test_an_earlier_dodge_in_the_same_decision_still_wins(monkeypatch):
    policy = HeuristicPolicy()
    policy.act(obs(witch()))
    reflex = (DOWN_RIGHT, DASH, 0)
    monkeypatch.setattr(policy, "_evade_ranged", lambda *args, **kwargs: reflex)
    monkeypatch.setattr(policy, "_alecto_saw_walk", lambda action, *args, **kwargs: action)
    assert tuple(int(value) for value in policy.act(obs(witch(pose_age=0.1)))) == reflex


def bolts_hit(policy, decisions, action, *, tracking=False, spread=0.0):
    """Fly the three bolts at 570 from a 55 barrel while the hero walks the
    policy's steps (54 units a decision of 0.1 s). The lane path runs from the
    Witch through where the hero stood at the charge (y = 0); the tracking path
    aims each bolt at the hero at its release, turned by `spread` degrees. True
    if one comes within HIT of the hero."""
    witch_at = (500.0, 0.0)
    view = obs(witch(x=500))
    step(policy, view, action, now=10.0)  # charge drawn since 9.95
    hero = [0.0, 0.0]
    paths = {}
    for decision in range(decisions):
        now = 10.0 + 0.1 * decision
        view = obs(witch(x=500, pose_age=None), hero=hero)
        move = step(policy, view, action, now=now)[0]
        for tick in range(10):
            t = now + tick * 0.01
            for shot in (0.25, 0.40, 0.55):
                launch = 9.95 + shot
                if t < launch:
                    continue
                if shot not in paths:
                    if tracking:
                        angle = math.atan2(hero[1] - witch_at[1], hero[0] - witch_at[0]) + math.radians(spread)
                    else:
                        angle = math.pi
                    paths[shot] = (math.cos(angle), math.sin(angle))
                ux, uy = paths[shot]
                flown = 55 + (t - launch) * 570
                if math.dist((witch_at[0] + ux * flown, witch_at[1] + uy * flown), hero) <= HIT:
                    return True
            if move:
                dx, dy = combat_direction(move - 1)
                hero[0] += dx * 5.4
                hero[1] += dy * 5.4
    return False


def test_the_chosen_steps_miss_all_three_bolts():
    off = fresh()
    off.witch_volley_steps = False
    assert bolts_hit(off, 14, (0, IDLE, 0))  # a hold is hit
    assert bolts_hit(off, 14, (RIGHT, IDLE, 0))  # so is a walk down the lane
    assert not bolts_hit(fresh(), 14, (0, IDLE, 0))
    assert not bolts_hit(fresh(), 14, (RIGHT, IDLE, 0))


@pytest.mark.parametrize("spread", [-5.0, 0.0, 5.0, 10.0])
@pytest.mark.parametrize("action", [(0, IDLE, 0), (RIGHT, IDLE, 0)])
def test_the_chosen_steps_miss_bolts_aimed_at_the_hero_at_release(action, spread):
    """Up to 5 degrees either way. At -7.5 to -10 (towards the hero's path) the
    third bolt catches the diagonal approach about 350 units out: the residual
    risk the handoff reports, taken so that the hero still closes in."""
    off = fresh()
    off.witch_volley_steps = False
    if spread == 0.0:
        assert bolts_hit(off, 14, action, tracking=True)
    assert not bolts_hit(fresh(), 14, action, tracking=True, spread=spread)


def run(policy, view, decisions, charging):
    moves = []
    for decision in range(decisions):
        for enemy in view["enemies"]:
            if charging and decision < 3:
                enemy["windup"] = {"name": CHARGE, "ago": round(0.1 * decision, 2)}
            else:
                enemy.pop("windup", None)
        move, button, _ = map(int, policy.act(view))
        moves.append((move, (view["hero"]["x"], view["hero"]["y"])))
        if move and button == IDLE:
            dx, dy = combat_direction(move - 1)
            view["hero"]["x"] += 50 * dx
            view["hero"]["y"] += 50 * dy
    return moves


@pytest.mark.parametrize("on", [True, False])
def test_a_full_decision_leaves_the_lane_during_the_press(on):
    """Through act(), during the press (live088 A_Combat13): the press used to walk the lane in."""
    policy = HeuristicPolicy()
    policy.witch_volley_steps = on
    view = obs(witch(x=1100, pose_age=None))
    run(policy, view, 16, charging=False)  # walks in along y = 0; no swing, so the press starts
    assert policy._witch_pressing
    moves = run(policy, view, 8, charging=True)
    in_lane = [position for move, position in moves if abs(position[1]) < HIT]
    if on:
        assert len(in_lane) <= 3  # out within three decisions of the pose, diagonally
        assert math.dist((view["hero"]["x"], view["hero"]["y"]), (1100, 0)) <= 240  # and in swing range
    else:
        assert len(in_lane) == len(moves)
