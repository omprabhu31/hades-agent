"""Asterius' pairs of swings (handoff 227)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy, bull_sweep, heuristic

# As measured (handoff 227), apart from the policy's own numbers.
_BULL_PAIR, _BULL_LATE_PAIR, _BULL_CLEAR = (0.81, 1.32), (0.36, 0.76), 560.0
SWING, LEAP = "MinotaurAttackSwings_PreAttack", "MinotaurAttackSwings_PreAttackLeap"
CRESCENT = "Minotaur_PreCrescentStrike"
ROOMS = ["C_Boss01", "C_MiniBoss01"]
STRIKE, CALL = ("DemeterWeaponTrait",), ("DemeterShoutTrait",)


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


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=None, frames=2, traits=()):
    obs = {"room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
           "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": frames}
    if traits:
        obs["hero"]["traits"] = [{"name": name} for name in traits]
    if view is not None:
        obs["view"] = {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}
    return tuple(map(int, policy.act(obs)))


def struck(policy, distance=150.0, room="C_Boss01", traits=STRIKE):
    """The hero's last order was a blow of the sword, with Asterius so far away."""
    policy._previous_button = ATTACK
    act(policy, bull(x=distance), room=room, view=0, traits=traits)


def leapt(policy, slow, traits=STRIKE, room="C_Boss01", **place):
    """A blow at him, then one leap seen whole, `slow` times as long as usual, and 1.5 s after it."""
    struck(policy, room=room, traits=traits)
    for ago in (0.1, 0.2, 0.3, 0.4):
        act(policy, bull(pose=LEAP, ago=ago, **place), room=room, view=0, traits=traits)
    for tick in range(17):
        act(policy, bull(fired=0.5 - 0.405 * slow + tick / 10, **place), room=room, view=0, traits=traits)


def fought(room, dx, dy, angle, before, second=0.51, late=False, slow=1.0, policy=None, traits=()):
    """A whole pair against the policy: the swings that hit, as (swing, seconds after its launch), and when he dashed.

    He stands (dx, dy) from the hero, turned by `angle`, and one decision falls `before` seconds before the
    first launch; until his dash the hero stays. The axe is a wedge 350 long, 150 to each side at its end, that
    turns 210 degrees in 0.21 s (game data), reckoned here apart from the policy's own code. With Chill on him
    the wind-up, the swings and their lunges take `slow` times as long (handoff 355)."""
    policy, strikes = policy or HeuristicPolicy(infer_stalls=False), _BULL_LATE_PAIR if late else _BULL_PAIR
    if late:  # the pair after one leap has the short wind-up
        for tick in range(16):
            act(policy, pair(tick / 10, x=700.0), room=room, view=0)
        for ago in (0.1, 0.3):
            act(policy, bull(x=700.0, pose=LEAP, ago=ago), room=room, view=0)
        for _ in range(26):
            act(policy, bull(x=700.0), room=room, view=0)
    strikes, step, line = (strikes[0] * slow, strikes[0] * slow + second), 0.005, math.radians(angle)
    x, y, bx, by, move, ordered, hits, dashes = 0.0, 0.0, float(dx), float(dy), 0, -9.0, {}, []
    first = round((strikes[0] - before) / step) % 20
    for tick in range(round((strikes[1] + 0.22 * slow) / step)):
        clock = tick * step
        if tick % 20 == first:
            move, button, _ = act(policy, pair(clock, strikes, x=bx, y=by, angle=angle), at=(x, y), room=room, view=0,
                                  traits=traits)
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
            if 0 < after < 0.21 * slow:  # he lunges
                bx, by = bx + 860 / slow * step * math.cos(line), by - 860 / slow * step * math.sin(line)
            if 0 <= after <= 0.21 * slow and not 0.05 <= since <= 0.29 and number + 1 not in hits:
                side = -1 if number else 1
                turn = math.atan2(by - y, x - bx) - line - side * math.radians(80 - 1000 * after / slow)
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
    ("C_Boss01", 9, False), ("C_MiniBoss01", 7, True), ("C_MiniBoss01", 6, False)])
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


def test_a_dash_ordered_before_the_second_swing_covers_him_from_it():
    """The first is long over. Straight in front of him no walk alone gets out."""
    swings = bull_sweep.Swings((0.0, 0.0), 0.0, (-0.41, 0.1))
    assert bull_sweep.dash((150.0, 0.0), swings)[1]


class Floor:
    """A known floor between a north and a south wall."""
    geometry = {"gap_polygons": []}

    def __init__(self, north=-9000.0, south=9000.0):
        self.north, self.south = north, south

    def terrain_step_clear(self, start, end, **options):
        return self.north < end[1] < self.south

    def _intersecting_polygons(self, start, end, *, kind=None):
        return [] if kind == "gap" or self.terrain_step_clear(start, end) else [object()]


def answered(monkeypatch, clock, busy=(), walls=(), prepare=None, dashed=None, place=(60.0, 0.0, 180.0)):
    """What the policy asks of `bull_sweep` at `clock` of a pair, and its answer. Asterius stands 60 units to the
    right of the hero and faces him, if `place` does not say otherwise; `busy`: zones of other attacks; `dashed`: when he ordered a dash upwards."""
    policy, here, asked = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), []
    act(policy)
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda _: (None, Floor(*walls), (True, None)))
    policy._frame_room = "C_Boss01", 36
    for name in ("dash", "walk"):
        def noted(*args, plain=getattr(bull_sweep, name), name=name, **options):
            found = plain(*args, **options)
            if "allowed" in options:  # not the walk that the dash itself looks for
                asked.append((name, args, options, found))
            return found
        monkeypatch.setattr(bull_sweep, name, noted)
    for tick in range(100):
        policy._game_now = now = min(clock, tick / 10)
        if dashed is not None and now >= dashed:
            policy._dash_at, policy._dash_from, policy._dash_move = dashed, here, 3
        him = pair(now, x=place[0], y=place[1], angle=place[2])
        row = math.hypot(*place[:2]), place[0], place[1], him
        zones, due, _ = policy._stadium_threats({}, here, [row])
        if now == clock:
            break
    if prepare:
        prepare(policy)
    chosen = policy._evade_ranged([*zones, *busy], {"room": {"name": "C_Boss01", "depth": 36}}, here, 0.0,
                                  [row], [], [], due, reserve_dash=not due)
    return chosen, asked


def beyond(move, way, size=60.0):
    """Another attack, so far along a heading."""
    dx, dy = combat_direction(move - 1)
    return heuristic._RangedZone((way * dx, way * dy), size)


# To walk: he landed behind Asterius on the left, where the second swing ends.
DASHES, WALKS = dict(clock=0.71), dict(clock=1.05, dashed=0.71, place=(115.0, 96.0, 0.0))


@pytest.mark.parametrize("when", [DASHES, WALKS], ids=["dash", "walk"])
def test_the_plan_for_the_pair_steps_back_for_any_other_attack_on_him(monkeypatch, when):
    chosen, asked = answered(monkeypatch, **when)
    (_, _, _, (free, move)), = asked
    assert free > 0 and chosen[0] == move and chosen[1] == (DASH if when is DASHES else IDLE)
    on_him = heuristic._RangedZone((0.0, 0.0), 60.0)
    for options in ({"busy": (on_him,)}, {"prepare": lambda policy: setattr(policy, "_shot_zones", [on_him])},
                    {"prepare": lambda policy: setattr(policy, "_lightning_drawn", True)}):
        assert not answered(monkeypatch, **when, **options)[1]


@pytest.mark.parametrize("when, way", [(DASHES, 297.0), (WALKS, 130.0)], ids=["dash", "walk"])
def test_the_plan_for_the_pair_leads_into_no_other_attack(monkeypatch, when, way):
    (_, _, _, (_, move)), = answered(monkeypatch, **when)[1]
    chosen, asked = answered(monkeypatch, busy=(beyond(move, way),), **when)
    (_, _, options, (_, other)), = asked
    assert not options["allowed"](move) and other != move and chosen[0] != move


def test_the_plan_for_the_pair_knows_the_walls(monkeypatch):
    (_, _, _, (_, move)), = answered(monkeypatch, **WALKS)[1]
    dy = combat_direction(move - 1)[1]
    assert move and abs(dy) > 0.3
    walls = (-9000.0, 60.0) if dy > 0 else (-60.0, 9000.0)
    (_, args, _, _), = answered(monkeypatch, walls=walls, **WALKS)[1]
    assert args[2] is not None and not args[2]((0.0, 0.0), (0.0, math.copysign(100.0, dy)))


def test_in_the_middle_of_a_dash_he_plans_from_where_it_ends(monkeypatch):
    (name, (place, *_), options, _), = answered(monkeypatch, clock=0.81, dashed=0.71)[1]
    assert name == "walk" and options["wait"] == pytest.approx(0.105)
    assert options["cover"] == pytest.approx((-0.05, 0.19))
    assert place(0.0) == (0.0, 0.0) and math.dist((0.0, 0.0), place(0.2)) == pytest.approx(297 * 0.105 / 0.165)
    (_, (place, *_), options, _), = answered(monkeypatch, **WALKS)[1]
    assert options["wait"] == 0 and options["cover"] is None and place(0.2) == (0.0, 0.0)


def test_he_does_not_run_close_past_him_nor_count_on_a_walk_at_once():
    assert bull_sweep.BODY == 80.0 and bull_sweep._WAIT == 0.05  # as measured (runtime/analysis/353)
    swings = bull_sweep.Swings((0.0, 0.0), 0.0, (9.0, 9.0))
    assert swings.past_body(lambda at: (-200.0 + 540 * at, 60.0), 0.0, 0.6)
    assert not swings.past_body(lambda at: (-200.0 + 540 * at, 100.0), 0.0, 0.6)
    assert not swings.past_body(lambda at: (30.0 + 540 * at, 0.0), 0.0, 0.6)  # out from beside him


def test_he_lunges_as_recorded():
    swings = bull_sweep.Swings((0.0, 0.0), 0.0, (0.0, 0.51))
    assert [round(swings.place(at)[0]) for at in (0.0, 0.1, 0.3, 0.61, 1.0)] == [0, 100, 196, 296, 392]


def test_of_two_landings_as_good_he_takes_the_nearer_one():
    him = bull_sweep.Swings((0.0, 0.0), 0.0, (0.1, 0.61))
    free, heading = bull_sweep.dash((60.0, 0.0), him)
    dx, dy = combat_direction(heading - 1)
    near = math.dist((60 + 297 * dx, 297 * dy), him.place(0.61))
    for move in range(1, 9):
        other = bull_sweep.dash((60.0, 0.0), him, allowed=lambda one: one == move)[0]
        ox, oy = combat_direction(move - 1)
        assert other < free or math.dist((60 + 297 * ox, 297 * oy), him.place(0.61)) >= near - 1


# Recorded pairs of live133 with Demeter's Chill on him, as in SWEPT, with the wind-up 1.13 times as long.
CHILLED = [
    ("C_MiniBoss01", -1, -53, 271, 0.19, 0.57),
    ("C_MiniBoss01", -70, -53, 326, 0.21, 0.57),
    ("C_MiniBoss01", 40, 164, 104, 0.21, 0.58),
    ("C_MiniBoss01", 38, 32, 140, 0.2, 0.57),
    ("C_MiniBoss01", -13, 185, 86, 0.21, 0.57),
    ("C_Boss01", 170, -58, 199, 0.19, 0.58),
    ("C_Boss01", 110, 166, 124, 0.24, 0.58),
    ("C_Boss01", -55, 171, 72, 0.24, 0.58),
]


@pytest.mark.parametrize("room, dx, dy, angle, before, second", CHILLED)
def test_the_dash_waits_for_a_chilled_swing(room, dx, dy, angle, before, second):
    policy = HeuristicPolicy(infer_stalls=False)
    leapt(policy, 1.13, room=room, x=700.0)
    hits, dashes = fought(room, dx, dy, angle, before, second, slow=1.13, policy=policy, traits=STRIKE)
    assert hits == {} and dashes[0] <= 0.15


@pytest.mark.parametrize("slow, traits, wait, timed", [
    (1.13, STRIKE, 0, 1.13), (1.09, STRIKE, 0, 1.13), (1.04, STRIKE, 0, 1.0),  # one reading is good to 0.04
    (1.13, CALL, 0, 1.0), (1.13, (), 0, 1.0),  # a Call's Chill wears off, and without her there is none
    (1.13, STRIKE, 70, 1.0),  # so long ago
])
def test_what_the_last_wind_up_tells_of_the_next(slow, traits, wait, timed):
    policy = HeuristicPolicy(infer_stalls=False)
    leapt(policy, slow, traits, x=700.0)
    for _ in range(wait):
        act(policy, bull(x=700.0), view=0, traits=traits)
    act(policy, pair(0.1), view=0, traits=traits)
    assert policy._bull_pair.slow == timed


@pytest.mark.parametrize("traits, slow", [(CALL, 1.13), ((), 1.0)])
def test_a_first_swing_that_came_late_tells_when_the_second_comes(traits, slow):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(9):
        act(policy, bull(pose=SWING, ago=tick / 10), view=0, traits=traits)
    assert policy._bull_pair.slow == 1.0
    act(policy, bull(pose=SWING, ago=0.88), view=0, traits=traits)
    assert policy._bull_pair.slow == slow  # overdue
    act(policy, bull(fired=0.05), view=0, traits=traits)
    assert policy._bull_pair.slow == slow
    assert policy._bull_pair.left == pytest.approx(0.51 * slow - 0.05, abs=0.011)
    assert policy._bull_sweep.swings.slow == slow


def test_a_wind_up_in_the_usual_time_ends_the_chill():
    policy = HeuristicPolicy(infer_stalls=False)
    leapt(policy, 1.13, x=700.0)
    leapt(policy, 1.0, x=700.0)
    act(policy, pair(0.1), view=0, traits=STRIKE)
    assert policy._bull_pair.slow == 1.0


def test_no_chill_is_taken_from_what_was_not_seen():
    policy = HeuristicPolicy(infer_stalls=False)
    row = bull(x=700.0, pose=LEAP, ago=0.3)
    row["windup"]["late"] = True  # it ran already when he came into view
    act(policy, row, view=0, traits=STRIKE)
    act(policy, bull(x=700.0, fired=0.0), view=0, traits=STRIKE)
    assert policy._bull_pace == (1.0, -math.inf)


def test_a_chilled_swing_turns_and_lunges_slower():
    usual, chilled = (bull_sweep.Swings((0.0, 0.0), 0.0, (0.0, 0.6), slow=slow) for slow in (1.0, 1.13))
    assert chilled.place(0.113)[0] == pytest.approx(usual.place(0.1)[0])
    behind = 82.0, 123.0  # where the first sweep ends, once he has lunged
    assert usual.miss(lambda at: behind, (0.0, 0.215), second=False) > 0
    assert chilled.miss(lambda at: behind, (0.0, 0.215), second=False) == 0
    further = -90.0, 150.0  # there it comes last of all
    assert usual.miss(lambda at: further, (0.212, 0.5), second=False) == 0
    assert chilled.miss(lambda at: further, (0.212, 0.5), second=False) > 0


@pytest.mark.parametrize("then, slow", [
    ([40, 150.0, 20], 1.13),  # a blow 6 s after the first, and the wind-up 8.3 s after it
    ([61], 1.0),  # no other blow: the reading, 0.5 s younger than the first, is not too old yet
    ([60, 150.0, 0], 1.0),  # the next one after 8.2 s: the Chill was gone by then
    ([40, 500.0, 20], 1.0),  # out of his reach it does not count
    ([40, 150.0, 24], 1.0),  # now the reading is too old
])
def test_the_chill_is_gone_after_a_long_pause_between_two_blows(then, slow):
    policy = HeuristicPolicy(infer_stalls=False)
    leapt(policy, 1.13, x=700.0)  # until 2.1 s after a blow
    for step in then:
        if isinstance(step, float):
            struck(policy, step)
            continue
        for _ in range(step):
            policy._previous_button = IDLE
            act(policy, bull(x=700.0), view=0, traits=STRIKE)
    policy._previous_button = IDLE
    act(policy, pair(0.1, x=700.0), view=0, traits=STRIKE)
    assert policy._bull_pair.slow == slow


def test_a_new_room_forgets_how_slow_he_was():
    policy = HeuristicPolicy(infer_stalls=False)
    leapt(policy, 1.13, x=700.0)
    assert policy._bull_pace[0] == 1.13
    act(policy, bull(x=700.0), room="C_MiniBoss01", view=0, traits=STRIKE)
    assert policy._bull_pace == (1.0, -math.inf) and policy._bull_struck == -math.inf


def unseen(launch, slow=1.13, traits=STRIKE):
    """One slow decision, from 0.3 s of a wind-up to just after a launch; the wind-up before was `slow`.
    (A launch that came while he was out of the picture is never told, see CueView.)"""
    policy = HeuristicPolicy(infer_stalls=False)
    leapt(policy, slow, traits, x=700.0)
    for ago in (0.1, 0.2, 0.3):
        act(policy, bull(x=300.0, pose=SWING, ago=ago), view=0, traits=traits)
    steps = math.ceil(launch * 10 - 3)
    act(policy, bull(x=300.0, fired=0.3 + steps / 10 - launch), view=0, traits=traits, frames=2 * steps)
    return policy._bull_pair, policy._bull_pace[0]


def test_a_launch_is_matched_at_either_speed_whatever_was_guessed():
    first, pace = unseen(0.81)
    assert (first.strikes, first.slow, pace) == (_BULL_PAIR, 1.0, 1.0) and first.left > 0.4
    first, pace = unseen(0.915, slow=1.0)
    assert (first.strikes, first.slow, pace) == (_BULL_PAIR, 1.13, 1.13) and first.left > 0.4
    second, pace = unseen(0.86)
    assert (second.strikes, second.slow, pace) == (_BULL_LATE_PAIR, 1.13, 1.13) and second.left < 0


@pytest.mark.parametrize("launch", [0.6, 1.05])
def test_a_launch_that_fits_no_wind_up_tells_nothing(launch):
    odd, pace = unseen(launch, traits=CALL)
    assert odd.slow == 1.0 and pace == 1.13  # the pair at the usual speed, the reading before it stands


@pytest.mark.parametrize("traits, slow", [(CALL, 1.0), (STRIKE, 1.13)])
def test_a_wind_up_drawn_too_long_for_the_short_pair_is_the_long_one(traits, slow):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0, traits=traits)
    leapt(policy, 1.13, traits, x=700.0)
    for tick in range(5):
        act(policy, bull(x=700.0, pose=SWING, ago=tick / 10), view=0, traits=traits)
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR and policy._bull_pair.slow == 1.13
    act(policy, bull(x=700.0, pose=SWING, ago=0.5), view=0, traits=traits)
    assert policy._bull_pair.strikes == _BULL_PAIR and policy._bull_pair.slow == slow
    assert policy._bull_pair.left == pytest.approx(0.81 * slow - 0.5, abs=0.011)


def test_a_late_pose_does_not_turn_a_pair_that_has_swung():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, pair(tick / 10, x=700.0), view=0, traits=STRIKE)
    leapt(policy, 1.13, x=700.0)
    for tick in range(5):
        act(policy, bull(x=700.0, pose=SWING, ago=tick / 10), view=0, traits=STRIKE)
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR
    policy._bull_pair.axis = 0.0  # its first swing has come
    act(policy, bull(x=700.0, pose=SWING, ago=0.5), view=0, traits=STRIKE)
    assert policy._bull_pair.strikes == _BULL_LATE_PAIR
