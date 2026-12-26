"""Asterius' pairs of swings (handoff 227)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _BULL_CLEAR, _BULL_LATE_PAIR, _BULL_PAIR

SWING, LEAP = "MinotaurAttackSwings_PreAttack", "MinotaurAttackSwings_PreAttackLeap"
CRESCENT = "Minotaur_PreCrescentStrike"
ROOMS = ["C_Boss01", "C_MiniBoss01"]


def bull(x=150.0, y=0.0, angle=180.0, pose=None, ago=0.0, fired=None):
    row = {"id": 7, "name": "Minotaur", "boss": True, "x": x, "y": y, "angle": angle, "hpFrac": 0.8, "los": True}
    if pose:
        row["windup"] = {"name": pose, "ago": ago}
    return row | ({} if fired is None else {"firedAgo": fired})


def pair(clock, strikes=_BULL_PAIR, **place):
    """Asterius `clock` seconds after the wind-up began, as the bridge reports him."""
    if clock < strikes[0] - 0.02:
        return bull(pose=SWING, ago=clock, **place)
    fired = [clock - at for at in strikes if at <= clock]
    return bull(fired=fired[-1] if fired else None, **place)


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=None):
    obs = {"room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
           "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2}
    if view is not None:
        obs["view"] = {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}
    return tuple(map(int, policy.act(obs)))


@pytest.mark.parametrize("room", ROOMS)
def test_beside_him_he_fights_on_and_then_dashes_through_the_swing(room):
    policy, actions = HeuristicPolicy(infer_stalls=False), []
    for tick in range(8):
        actions.append(act(policy, pair(tick / 10), room=room))
    buttons = [button for _, button, _ in actions]
    assert ATTACK in buttons[:4] and DASH not in buttons[:7] and buttons[7] == DASH  # 0.11 s before it fires
    ux, uy = combat_direction(actions[7][0] - 1)
    assert ux > 0.8  # through him: his lunge goes the other way


def test_from_further_away_he_walks_out_of_reach():
    policy, x, y = HeuristicPolicy(infer_stalls=False), 0.0, 0.0
    for tick in range(7):
        move, button, _ = act(policy, pair(tick / 10, x=300.0), at=(x, y))
        assert button == IDLE and (move or math.hypot(300 - x, y) >= _BULL_CLEAR)
        if not move:
            break
        ux, uy = combat_direction(move - 1)
        x, y = x + 54 * ux, y + 54 * uy
    assert math.hypot(300 - x, y) >= _BULL_CLEAR


def test_he_walks_out_when_the_dash_will_not_be_back():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, bull())
    policy.note_applied_button(DASH)
    policy._dash_wait = 12
    move, button, _ = act(policy, pair(0.1))
    assert move and button == IDLE and policy._bull_pair is not None


def test_the_second_swing_keeps_the_line_of_the_first():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(9):
        act(policy, pair(tick / 10, x=400.0), at=(0.0, 0.0))
    act(policy, pair(0.9, x=300.0))
    row = [(300, 0, 0, pair(1.0, x=300.0))]
    zone, _ = policy._bull_swings((0.0, 0.0), row)
    ahead, behind = (0.0, 0.0), (420.0, 0.0)
    assert zone.clearance(ahead, ahead) < 1 <= zone.clearance(behind, behind)


def test_the_later_pair_of_a_combo_is_quick():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0))
    for ago in (0.1, 0.3):
        act(policy, bull(x=700.0, pose=LEAP, ago=ago))
    for _ in range(26):
        act(policy, bull(x=700.0))
    act(policy, bull(pose=SWING, ago=0.05))
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR
    buttons = [act(policy, bull(pose=SWING, ago=ago))[1] for ago in (0.16, 0.27)]
    assert buttons == [IDLE, DASH]


@pytest.mark.parametrize("after", [(), (LEAP, None, LEAP), (CRESCENT, None, LEAP)])
def test_any_other_pair_has_the_long_wind_up(after):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0))
    for pose in after:
        for tick in range(3):
            act(policy, bull(x=700.0, pose=pose, ago=tick / 10))
    act(policy, bull(x=700.0, pose=SWING, ago=0.05))
    assert policy._bull_pair.strikes == _BULL_PAIR


def test_the_first_swing_tells_which_pair_it_was():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, bull(x=700.0, pose=SWING, ago=0.3))
    assert policy._bull_pair.strikes == _BULL_PAIR
    act(policy, bull(x=700.0, fired=0.04))
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR


def test_the_pair_is_over_once_the_second_has_hit():
    policy, seen = HeuristicPolicy(infer_stalls=False), []
    for tick in range(18):
        act(policy, pair(tick / 10, x=700.0))
        seen.append(policy._bull_pair is not None)
    assert seen == [True] * 16 + [False] * 2


def test_out_of_the_picture_he_stays_where_he_was_last_seen():
    def kept(gone):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        for tick in range(14):
            there = [] if tick >= gone else [pair(tick / 10, x=500.0 if tick < 3 else 900.0)]
            act(policy, *there, view=0 if tick < 3 else -1000)
            out.append((policy._bull_pair.origin, policy._bull_pair.strikes, policy._bull_pair.axis))
        return out
    assert kept(3) == kept(99)  # whether he still has a row changes nothing (hard rule 5)
    assert kept(3)[-1] == ((500.0, 0.0), _BULL_PAIR, None)


@pytest.mark.parametrize("room", ROOMS)
def test_his_leap_is_dodged_in_both_rooms(room):
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = act(policy, bull(x=350.0, pose=LEAP, ago=0.38), room=room)
    assert move and button == DASH
