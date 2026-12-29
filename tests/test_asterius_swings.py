"""Asterius' pairs of swings (handoff 227)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

# As measured (handoff 227), apart from the policy's own numbers.
_BULL_PAIR, _BULL_LATE_PAIR, _BULL_CLEAR = (0.81, 1.32), (0.36, 0.76), 560.0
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


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=None, frames=2):
    obs = {"room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
           "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": frames}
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


@pytest.mark.parametrize("room", ROOMS)
def test_from_further_away_he_walks_out_of_reach_and_keeps_his_dash(room):
    policy, x, y = HeuristicPolicy(infer_stalls=False), 0.0, 0.0
    for tick in range(9):
        move, button, _ = act(policy, pair(tick / 10, x=300.0), at=(x, y), room=room)
        assert button == IDLE and (move or math.hypot(300 - x, y) >= _BULL_CLEAR or tick < 1)
        ux, uy = combat_direction(move - 1) if move else (0.0, 0.0)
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
    for tick in range(10):
        act(policy, pair(tick / 10, x=400.0))
    after = (400.0, 300.0)  # he is beside Asterius now, who still faces to the left
    zone, _ = policy._bull_swings(after, [(300, 0, 0, pair(1.0, x=400.0))])
    assert zone.normals[0] == pytest.approx((0.0, -1.0), abs=1e-6)
    assert zone.clearance((0.0, 0.0), (0.0, 0.0)) < 1 <= zone.clearance((420.0, 0.0), (420.0, 0.0))


def test_a_spin_of_theseus_does_not_keep_him_from_the_dash():
    policy = HeuristicPolicy(infer_stalls=False)
    spin = {"id": 6, "name": "Theseus", "boss": True, "x": 0.0, "y": 415.0, "angle": 90.0, "hpFrac": 1.0, "los": True}
    for tick in range(7):
        act(policy, pair(tick / 10), spin)
    spin["windup"] = {"name": "TheseusSpearSpin_PreAttack", "ago": 0.1}
    move, button, _ = act(policy, pair(0.7), spin)
    assert button == DASH and combat_direction(move - 1)[1] <= 0.5  # nor does he dash into it


def test_the_second_swing_seen_first_starts_no_new_pair():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, bull(x=700.0, pose=SWING, ago=0.2))
    for _ in range(5):
        act(policy, bull(x=700.0))
    act(policy, bull(x=700.0, fired=0.02))  # 0.75 s after the start: the short pair's second swing
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR and policy._bull_pair.left < 0
    for _ in range(3):
        act(policy, bull(x=700.0))
    assert policy._bull_pair is None and policy._bull_leaps is None


def test_a_wind_up_first_seen_half_way_may_end_at_any_moment():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, bull(x=900.0), view=-1000)
    act(policy, bull(x=900.0, pose=SWING, ago=0.5), view=-1000)
    act(policy, bull(x=900.0, pose=SWING, ago=0.6), view=0)
    assert policy._bull_pair.late
    act(policy, bull(x=900.0, fired=0.03), view=0)  # 0.08 s after he came into view
    assert not policy._bull_pair.late and policy._bull_pair.axis is not None
    act(policy, bull(x=900.0, fired=0.14), view=0)
    assert 0.25 < policy._bull_pair.left < 0.4  # the second swing of either pair, 0.40 or 0.51 s after the first


def test_after_a_gap_in_view_he_does_not_dash_before_he_knows_which_pair_it_is():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0)
    act(policy, bull(x=700.0, pose=LEAP, ago=0.1), view=0)
    for _ in range(6):
        act(policy, bull(x=700.0), view=-1000)  # a second leap would go unseen here
    act(policy, bull(x=300.0), view=0)
    buttons = [act(policy, bull(x=300.0, pose=SWING, ago=ago), view=0)[1] for ago in (0.05, 0.15, 0.25, 0.35, 0.45)]
    assert policy._bull_pair.unsure and policy._bull_pair.strikes == _BULL_PAIR and DASH not in buttons
    act(policy, bull(x=300.0, fired=0.04), view=0)
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR and not policy._bull_pair.unsure


@pytest.mark.parametrize("out", [False, True])
def test_a_gap_too_short_for_a_leap_leaves_him_sure_of_the_pair(out):
    """A slow decision, or Asterius at the picture's edge for a moment (handoff 341)."""
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0)
    act(policy, bull(x=700.0, pose=LEAP, ago=0.1), view=0)
    if out:
        for _ in range(3):
            act(policy, bull(x=700.0), view=-1000)
        act(policy, bull(x=300.0), view=0)
    else:
        act(policy, bull(x=700.0), view=0, frames=7)  # nothing came from the game for so long
    buttons = [act(policy, bull(x=150.0, pose=SWING, ago=ago), view=0)[1] for ago in (0.05, 0.15, 0.25, 0.33)]
    assert not policy._bull_pair.unsure and policy._bull_pair.strikes == _BULL_LATE_PAIR and DASH in buttons


def test_a_leap_seen_only_in_the_air_counts():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0)
    act(policy, bull(x=600.0) | {"leaping": True}, view=0, frames=9)  # the wind-up fell into a gap
    act(policy, bull(x=400.0) | {"leaping": True}, view=0)
    act(policy, bull(x=150.0), view=0)
    act(policy, bull(x=150.0, pose=SWING, ago=0.05), view=0)
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR


def test_one_long_flight_is_one_leap():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0)
    act(policy, bull(x=700.0, pose=LEAP, ago=0.1), view=0)
    for _ in range(12):
        act(policy, bull(x=600.0) | {"leaping": True}, view=0)
    act(policy, bull(x=150.0, pose=SWING, ago=0.05), view=0)
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR


def test_a_short_pair_known_only_by_its_launch_ends_the_combo():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0)
    act(policy, bull(x=700.0, pose=LEAP, ago=0.1), view=0)
    for _ in range(14):
        act(policy, bull(x=700.0), view=0)
    act(policy, bull(x=700.0, fired=0.05), view=0, frames=9)  # the wind-up fell into a gap
    for _ in range(9):
        act(policy, bull(x=700.0), view=0)
    act(policy, bull(x=150.0, pose=SWING, ago=0.05), view=0)
    assert policy._bull_pair.strikes == _BULL_PAIR


@pytest.mark.parametrize("room, unsure", [("C_Boss01", False), ("C_MiniBoss01", True)])
def test_where_no_flight_is_told_a_short_gap_still_counts(room, unsure):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0, room=room)
    act(policy, bull(x=700.0), view=0, room=room, frames=8)
    act(policy, bull(x=150.0, pose=SWING, ago=0.05), view=0, room=room)
    assert policy._bull_pair.unsure is unsure


def test_a_leap_long_ago_does_not_make_the_next_pair_a_short_one():
    """The pair that belonged to it fell into a gap."""
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0)
    act(policy, bull(x=700.0, pose=LEAP, ago=0.1), view=0)
    for _ in range(55):
        act(policy, bull(x=700.0), view=0)
    act(policy, bull(x=150.0, pose=SWING, ago=0.05), view=0)
    assert policy._bull_pair.strikes == _BULL_PAIR


def test_a_lunge_out_of_the_picture_is_no_fall():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(9):
        act(policy, pair(tick / 10, x=790.0), view=0)
    act(policy, pair(0.95, x=990.0), view=0)
    assert policy._bull_pair is not None


def test_nothing_is_left_of_him_once_he_falls():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(4):
        act(policy, pair(tick / 10, x=200.0), view=0)
    act(policy, view=0)
    assert policy._bull_pair is None


@pytest.mark.parametrize("room", ROOMS)
def test_no_swing_holds_him_just_before_the_dash(room):
    policy = HeuristicPolicy(infer_stalls=False)
    buttons = [act(policy, pair(tick / 20), room=room)[1] for tick in range(9)]
    policy._attack_cooldown = 0
    assert ATTACK in buttons and act(policy, pair(0.47), room=room)[1] == IDLE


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
