"""Asterius' pairs of swings (handoff 227)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy, bull_sweep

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


def fought(room, dx, dy, angle, before, second=0.51, late=False):
    """A whole pair against the policy: the swings that hit, as (swing, seconds after its launch), and when he dashed.

    He stands (dx, dy) from the hero, turned by `angle`, and one decision falls `before` seconds before the
    first launch; until his dash the hero stays. The axe is a wedge 350 long, 150 to each side at its end, that
    turns 210 degrees in 0.21 s (game data), reckoned here apart from the policy's own code."""
    policy, strikes = HeuristicPolicy(infer_stalls=False), _BULL_LATE_PAIR if late else _BULL_PAIR
    if late:  # the pair after one leap has the short wind-up
        for tick in range(16):
            act(policy, pair(tick / 10, x=700.0), room=room, view=0)
        for ago in (0.1, 0.3):
            act(policy, bull(x=700.0, pose=LEAP, ago=ago), room=room, view=0)
        for _ in range(26):
            act(policy, bull(x=700.0), room=room, view=0)
    strikes, step, line = (strikes[0], strikes[0] + second), 0.005, math.radians(angle)
    x, y, bx, by, move, ordered, hits, dashes = 0.0, 0.0, float(dx), float(dy), 0, -9.0, {}, []
    first = round((strikes[0] - before) / step) % 20
    for tick in range(round((strikes[1] + 0.22) / step)):
        clock = tick * step
        if tick % 20 == first:
            move, button, _ = act(policy, pair(clock, strikes, x=bx, y=by, angle=angle), at=(x, y), room=room, view=0)
            policy._game_place = (x, y)
            if button == DASH:
                ordered, heading = clock, move
                dashes.append(round(strikes[0] - clock, 2))
        since = clock - ordered
        if 0.04 <= since < 0.205:
            ux, uy, way = *combat_direction(heading - 1), 297 / 0.165 * step
        else:
            ux, uy, way = *(combat_direction(move - 1) if move and dashes and since > 0.1 else (0.0, 0.0)), 540 * step
        x, y = x + way * ux, y + way * uy
        for number, launch in enumerate(strikes):
            after = clock - launch
            if 0 < after < 0.21:  # he lunges
                bx, by = bx + 860 * step * math.cos(line), by - 860 * step * math.sin(line)
            if 0 <= after <= 0.21 and not 0.05 <= since <= 0.29 and number + 1 not in hits:
                side = -1 if number else 1
                turn = math.atan2(by - y, x - bx) - line - side * math.radians(80 - 1000 * after)
                gap = math.hypot(x - bx, y - by)
                along, across = gap * math.cos(turn), abs(gap * math.sin(turn))
                if 0 <= along <= 360 and across <= 150 / 350 * along + 15:
                    hits[number + 1] = round(after, 2)
    return hits, dashes


# Where Asterius stood, his facing, how long before the first launch the hero's dash was ordered and the time to
# the second launch, at recorded pairs whose sweep hit the hero behind him, 0.16 to 0.21 s after a launch.
SWEPT = [
    ("C_Boss01", 43, 30, 163, 0.04, 0.51, False),  # live121
    ("C_Boss01", -116, -112, 316, 0.1, 0.51, False),  # live121
    ("C_Boss01", -56, -24, 342, 0.09, 0.5, False),  # live123
    ("C_Boss01", 52, 25, 155, 0.08, 0.53, False),  # live130
    ("C_Boss01", 103, 51, 154, 0.09, 0.51, False),  # live130
    ("C_Boss01", -48, -27, 331, 0.09, 0.51, False),  # live132
    ("C_MiniBoss01", -7, -47, 279, 0.13, 0.51, False),  # live121
    ("C_MiniBoss01", -54, -24, 336, 0.11, 0.51, False),  # live121
    ("C_MiniBoss01", 73, -82, 228, 0.15, 0.51, False),  # live121
    ("C_MiniBoss01", -27, -42, 302, 0.14, 0.5, False),  # live123
    ("C_MiniBoss01", -121, 90, 92, 0.07, 0.4, True),  # live125
    ("C_MiniBoss01", 51, 26, 22, 0.06, 0.5, False),  # live125
    ("C_MiniBoss01", 50, 26, 152, 0.05, 0.51, False),  # live125
    ("C_MiniBoss01", -26, -56, 295, 0.08, 0.51, False),  # live127
    ("C_MiniBoss01", 29, 36, 129, 0.09, 0.52, False),  # live127
    ("C_MiniBoss01", 10, -50, 258, 0.13, 0.51, False),  # live132
    ("C_MiniBoss01", -128, -108, 320, 0.14, 0.51, False),  # live132
    ("C_MiniBoss01", -59, 84, 83, 0.07, 0.5, False),  # live132
    ("C_MiniBoss01", -130, 171, 53, 0.12, 0.4, True),  # live132
    ("C_MiniBoss01", -87, -81, 317, 0.08, 0.52, False),  # live133
]


@pytest.mark.parametrize("room, dx, dy, angle, before, second, late", SWEPT)
def test_the_end_of_the_sweep_misses_him(room, dx, dy, angle, before, second, late):
    hits, dashes = fought(room, dx, dy, angle, before, second, late)
    assert hits == {} and len(dashes) == 1


@pytest.mark.parametrize("room", ROOMS)
def test_beside_him_he_fights_on_and_then_dashes_through_the_swing(room):
    policy, actions = HeuristicPolicy(infer_stalls=False), []
    for tick in range(8):
        actions.append(act(policy, pair(tick / 10), room=room))
    buttons = [button for _, button, _ in actions]
    assert ATTACK in buttons[:4] and DASH not in buttons[:7] and buttons[7] == DASH  # 0.11 s before it fires
    assert fought(room, 150.0, 0.0, 180.0, 0.11)[0] == {}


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
    policy._dash_at = None  # no dash carries him just now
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


@pytest.mark.parametrize("room, frames, unsure", [
    ("C_Boss01", 9, False), ("C_MiniBoss01", 9, True), ("C_MiniBoss01", 7, False)])
def test_where_no_flight_is_told_only_a_gap_too_short_for_the_wind_up_hides_no_leap(room, frames, unsure):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0, room=room)
    act(policy, bull(x=700.0), view=0, room=room, frames=frames)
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


@pytest.mark.parametrize("room", ROOMS)
def test_after_the_first_swing_nothing_is_read_from_him_out_of_view(room):
    """He walks out of the second sweep as reckoned from where he was last seen (hard rule 5)."""
    def ways(row):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        for tick in range(14):
            gone = tick >= 10
            there = [] if gone and not row else [pair(tick / 10, x=900.0 if gone else 150.0, y=-300.0 if gone else 0.0)]
            out.append(act(policy, *there, room=room, view=-1000 if gone else 0))
        return out
    assert ways(True) == ways(False)


def beside(clock=None):
    """Asterius at the origin, facing right, 0.1 s before the first of two swings."""
    return bull_sweep.Swings((0.0, 0.0), 0.0, (0.1, 0.61), clock)


def test_the_two_swings_are_out_of_reach_only_straight_behind_him():
    def miss(degrees, second):
        place = 250 * math.cos(math.radians(degrees)), -250 * math.sin(math.radians(degrees))
        return bull_sweep.Swings((0.0, 0.0), 0.0, (0.0, 9.0)[::-1] if second else (0.0, 9.0)).miss(
            lambda at: place, second=second)
    assert miss(-130, False) == 0 < miss(130, False)  # as recorded: the first ends on his right, the second on his left
    assert miss(130, True) == 0 < miss(-130, True)
    assert miss(180, False) > 0 < miss(180, True)


def test_a_wall_or_a_refused_heading_gives_another_dash():
    free, heading = bull_sweep.dash((60.0, 0.0), beside())
    assert free == bull_sweep.ENOUGH
    second = bull_sweep.dash((60.0, 0.0), beside(), allowed=lambda move: move != heading)
    assert second[1] not in (0, heading) and second[0] > 0
    ux, uy = combat_direction(heading - 1)

    def clear(begin, end):  # nothing along that heading from where he stands
        return not (begin == (60.0, 0.0) and ux * (end[0] - 60.0) + uy * end[1] > 0.99 * math.dist(begin, end))
    walled = bull_sweep.dash((60.0, 0.0), beside(), clear)
    assert walled[0] > 0 and walled[1] != heading


def test_no_walk_leads_through_him():
    swings = bull_sweep.Swings((0.0, 0.0), 0.0, (-0.25, 0.26))
    for degrees in range(0, 360, 15):
        place = 120 * math.cos(math.radians(degrees)), 120 * math.sin(math.radians(degrees))
        _, move = bull_sweep.walk(lambda at: place, swings)
        if move:
            ux, uy = combat_direction(move - 1)
            ways = [math.dist((place[0] + 540 * at * ux, place[1] + 540 * at * uy), swings.place(at + 0.1))
                    for at in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3)]
            assert min(ways) >= bull_sweep.BODY - 1
